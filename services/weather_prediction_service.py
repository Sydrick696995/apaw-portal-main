from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from statistics import mean, stdev
from typing import Any, Dict, List, Optional
import warnings

from services.weather_cgan_lstm_model import ConditionalGANLSTMWeatherModel

warnings.filterwarnings('ignore')


@dataclass
class PredictionSnapshot:
    title: str
    horizon: str
    outlook: str
    confidence: int
    temperature: Optional[float]
    humidity: Optional[float]
    rainfall: Optional[float]
    source: str
    uncertainty: Optional[Dict[str, float]] = None

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        return data


class WeatherPredictionService:
    """Conditional GAN + LSTM Hybrid Model for Advanced Weather Prediction.

    This service uses a hybrid deep learning architecture combining:
    - Conditional GAN for realistic weather pattern generation
    - LSTM networks for temporal sequence learning
    - Ensemble predictions for probabilistic forecasts
    """

    def __init__(self) -> None:
        self.model_name = "Conditional GAN + LSTM Weather Predictor"
        self.model_ready = False
        self.model_version = "cgan-lstm-v1"
        
        # Initialize hybrid model
        self.weather_model = ConditionalGANLSTMWeatherModel(
            lookback_steps=24,
            forecast_steps=24,
            latent_dim=64
        )
        self.model_ready = True

    def get_prediction_overview(
        self,
        weather_data: List[Dict[str, Any]],
        sites: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        grouped = self._group_latest_station_history(weather_data, sites)
        stations = []

        for site in sites:
            station_id = str(site["id"])
            readings = grouped.get(self._normalize_station_id(station_id), [])
            stations.append(
                {
                    "id": station_id,
                    "name": site["name"],
                    "label": site.get("label", site["name"]),
                    "has_water_level": site.get("has_water_level", False),
                    "predictions": self._build_station_predictions(readings, site),
                }
            )

        return {
            "model": {
                "name": self.model_name,
                "version": self.model_version,
                "ready": self.model_ready,
                "status": "Advanced Hybrid Model (CGAN + LSTM)",
                "message": "Probabilistic weather forecasts using deep learning ensemble predictions with conditional GAN + LSTM architecture.",
            },
            "generated_at": datetime.now().isoformat(),
            "stations": stations,
        }

    def _normalize_station_id(self, station_id: Any) -> str:
        return str(station_id or "").strip().lower()

    def _group_latest_station_history(
        self,
        weather_data: List[Dict[str, Any]],
        sites: List[Dict[str, Any]],
    ) -> Dict[str, List[Dict[str, Any]]]:
        canonical_ids = {self._normalize_station_id(site["id"]) for site in sites}
        grouped: Dict[str, List[Dict[str, Any]]] = {station_id: [] for station_id in canonical_ids}

        alias_to_canonical: Dict[str, str] = {}
        for site in sites:
            canonical = self._normalize_station_id(site.get("id"))
            alias_to_canonical[canonical] = canonical
            for alias in site.get("station_ids", []):
                alias_to_canonical[self._normalize_station_id(alias)] = canonical

        for reading in weather_data:
            raw_station_id = (
                reading.get("StationID")
                or reading.get("station_id")
                or reading.get("SiteID")
            )
            station_id = self._normalize_station_id(raw_station_id)
            canonical = alias_to_canonical.get(station_id, station_id)
            if canonical in grouped:
                grouped[canonical].append(reading)

        for station_id, readings in grouped.items():
            readings.sort(
                key=lambda item: item.get("DateTime")
                or item.get("DateTimeStamp")
                or "",
                reverse=True,
            )
            grouped[station_id] = readings[:72]

        return grouped

    def _build_station_predictions(
        self,
        readings: List[Dict[str, Any]],
        site: Dict[str, Any] = None,
    ) -> Dict[str, Dict[str, Any]]:
        current_timestamp = datetime.now()
        station_id = str((site or {}).get("id", "unknown"))
        
        # Generate predictions using CGAN+LSTM hybrid model
        hourly_pred = self.weather_model.predict(
            readings, 
            current_timestamp,
            num_samples=7,
            horizon_key="hourly",
            station_id=station_id,
        )
        
        daily_pred = self.weather_model.predict(
            readings,
            current_timestamp + timedelta(hours=12),
            num_samples=7,
            horizon_key="daily",
            station_id=station_id,
        )
        
        weekly_pred = self.weather_model.predict(
            readings,
            current_timestamp + timedelta(days=3),
            num_samples=7,
            horizon_key="weekly",
            station_id=station_id,
        )
        
        return {
            "hourly": self._build_prediction_snapshot(
                title="Hourly Forecast",
                horizon="Next Hour",
                predictions=hourly_pred,
                confidence=self._calculate_confidence(readings, hourly_pred, "hourly"),
                source="CGAN+LSTM Hybrid Model - Hourly Timestep"
            ).to_dict(),
            "daily": self._build_prediction_snapshot(
                title="Daily Forecast",
                horizon="Next 24 Hours",
                predictions=daily_pred,
                confidence=self._calculate_confidence(readings, daily_pred, "daily"),
                source="CGAN+LSTM Hybrid Model - Daily Aggregation"
            ).to_dict(),
            "weekly": self._build_prediction_snapshot(
                title="Weekly Forecast",
                horizon="Next 7 Days",
                predictions=weekly_pred,
                confidence=self._calculate_confidence(readings, weekly_pred, "weekly"),
                source="CGAN+LSTM Hybrid Model - Weekly Trend"
            ).to_dict(),
        }

    def _calculate_confidence(
        self,
        readings: List[Dict[str, Any]],
        predictions: Dict[str, Any],
        horizon_key: str,
    ) -> int:
        """Estimate confidence using horizon-specific quality and volatility heuristics.

        For `hourly`, this is calibrated for *next-hour* confidence using a short, recent
        observation window and near-term stability checks.
        """
        profile = {
            "hourly": {
                "horizon_factor": 1.06,
                "history_cap": 12,
                "quality_window": 6,
                "baseline": 72.0,
                "min_conf": 45.0,
                "max_conf": 98.0,
                "variability_scale": 0.70,
            },
            "daily": {
                "horizon_factor": 0.92,
                "history_cap": 36,
                "quality_window": 18,
                "baseline": 70.0,
                "min_conf": 35.0,
                "max_conf": 96.0,
                "variability_scale": 1.00,
            },
            "weekly": {
                "horizon_factor": 0.82,
                "history_cap": 48,
                "quality_window": 24,
                "baseline": 67.0,
                "min_conf": 30.0,
                "max_conf": 92.0,
                "variability_scale": 1.15,
            },
        }.get(horizon_key, {
            "horizon_factor": 0.9,
            "history_cap": 24,
            "quality_window": 12,
            "baseline": 68.0,
            "min_conf": 35.0,
            "max_conf": 95.0,
            "variability_scale": 1.0,
        })

        capped_readings = readings[: int(profile["history_cap"])]
        reading_count = len(capped_readings)
        history_bonus = min(reading_count, int(profile["history_cap"])) / float(profile["history_cap"]) * 8.0

        quality_window = capped_readings[: int(profile["quality_window"])]
        if quality_window:
            completeness_ratios = []
            for key in ("Temperature", "Humidity", "HourlyRain"):
                present = sum(1 for row in quality_window if row.get(key) not in (None, ""))
                completeness_ratios.append(present / len(quality_window))
            completeness_bonus = (sum(completeness_ratios) / len(completeness_ratios)) * 18.0
        else:
            completeness_bonus = 0.0

        def _std(values: List[float]) -> float:
            return float(stdev(values)) if len(values) > 1 else 0.0

        pred_temp_std = _std(predictions.get("temperature", []))
        pred_humidity_std = _std(predictions.get("humidity", []))
        pred_rain_std = _std(predictions.get("rainfall", []))

        recent_temp = self._collect_numeric(quality_window, "Temperature")
        recent_humidity = self._collect_numeric(quality_window, "Humidity")
        recent_rain = self._collect_numeric(quality_window, "HourlyRain")
        observed_temp_std = _std(recent_temp)
        observed_humidity_std = _std(recent_humidity)
        observed_rain_std = _std(recent_rain)

        # Combine model spread + observed volatility so fallback predictions still vary by station.
        combined_temp_std = pred_temp_std + (observed_temp_std * 0.35)
        combined_humidity_std = pred_humidity_std + (observed_humidity_std * 0.25)
        combined_rain_std = pred_rain_std + (observed_rain_std * 0.20)

        variability_penalty = (
            min(combined_temp_std / 4.0, 1.0) * 12.0
            + min(combined_humidity_std / 10.0, 1.0) * 10.0
            + min(combined_rain_std / 6.0, 1.0) * 8.0
        ) * float(profile["variability_scale"])

        # Next-hour confidence should react to abrupt short-term swings.
        if horizon_key == "hourly":
            short_temp = self._collect_numeric(capped_readings[:3], "Temperature")
            short_humidity = self._collect_numeric(capped_readings[:3], "Humidity")
            short_rain = self._collect_numeric(capped_readings[:3], "HourlyRain")

            def _recent_jump(values: List[float]) -> float:
                if len(values) < 2:
                    return 0.0
                deltas = [abs(values[i] - values[i + 1]) for i in range(len(values) - 1)]
                return float(mean(deltas))

            jump_penalty = (
                min(_recent_jump(short_temp) / 2.0, 1.0) * 7.0
                + min(_recent_jump(short_humidity) / 8.0, 1.0) * 5.0
                + min(_recent_jump(short_rain) / 3.0, 1.0) * 4.0
            )
        else:
            jump_penalty = 0.0

        sample_count = len(predictions.get("temperature", []))
        if sample_count >= 5:
            sample_penalty = 0.0
        elif sample_count >= 3:
            sample_penalty = 4.0
        elif sample_count >= 2:
            sample_penalty = 7.0
        else:
            sample_penalty = 10.0

        raw_score = (
            float(profile["baseline"])
            + history_bonus
            + completeness_bonus
            - variability_penalty
            - jump_penalty
            - sample_penalty
        )
        adjusted_score = raw_score * float(profile["horizon_factor"])

        return int(round(max(float(profile["min_conf"]), min(float(profile["max_conf"]), adjusted_score))))

    def _build_prediction_snapshot(
        self,
        title: str,
        horizon: str,
        predictions: Dict[str, Any],
        confidence: int,
        source: str,
    ) -> PredictionSnapshot:
        """Build prediction snapshot from CGAN+LSTM model output."""
        
        temp = predictions.get('temperature_mean')
        humidity = predictions.get('humidity_mean')
        rainfall = predictions.get('rainfall_mean')
        
        # Ensure valid ranges
        temperature = None if temp is None else max(18.0, min(42.0, temp))
        humidity = None if humidity is None else max(30.0, min(100.0, humidity))
        rainfall = None if rainfall is None else max(0.0, rainfall)
        
        # Calculate uncertainty metrics
        uncertainty = {}
        if predictions.get('temperature'):
            temps = predictions['temperature']
            uncertainty['temperature_uncertainty'] = float(stdev(temps)) if len(temps) > 1 else 0.0
        if predictions.get('humidity'):
            humidities = predictions['humidity']
            uncertainty['humidity_uncertainty'] = float(stdev(humidities)) if len(humidities) > 1 else 0.0
        if predictions.get('rainfall'):
            rainfalls = predictions['rainfall']
            uncertainty['rainfall_uncertainty'] = float(stdev(rainfalls)) if len(rainfalls) > 1 else 0.0
        
        outlook = self._build_outlook(temperature, humidity, rainfall)
        
        return PredictionSnapshot(
            title=title,
            horizon=horizon,
            outlook=outlook,
            confidence=confidence,
            temperature=temperature,
            humidity=humidity,
            rainfall=self._round_value(rainfall, 2),
            source=source,
            uncertainty=uncertainty,
        )

    def _build_outlook(
        self,
        temperature: Optional[float],
        humidity: Optional[float],
        rainfall: Optional[float],
    ) -> str:
        if rainfall is not None and rainfall >= 7.5:
            return "High rainfall potential with wet conditions"
        if rainfall is not None and rainfall >= 2.5:
            return "Moderate rain potential with humid air"
        if temperature is not None and temperature >= 35:
            return "Hot and mostly dry conditions"
        if humidity is not None and humidity >= 80:
            return "Humid conditions with light rain risk"
        return "Stable local weather pattern expected"

    def _collect_numeric(self, readings: List[Dict[str, Any]], key: str) -> List[float]:
        values: List[float] = []
        for reading in readings:
            value = reading.get(key)
            if value is None:
                continue
            try:
                values.append(float(value))
            except (TypeError, ValueError):
                continue
        return values

    def _round_value(self, value: Optional[float], decimals: int = 1) -> Optional[float]:
        if value is None:
            return None
        return round(value, decimals)