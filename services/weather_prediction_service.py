from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime
from statistics import mean
from typing import Any, Dict, List, Optional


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

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


class WeatherPredictionService:
    """GAN-ready prediction scaffold with transparent baseline outputs.

    This service is intentionally structured so a trained GAN model can later
    replace `_baseline_prediction` and `_build_station_predictions` without
    changing the route or template contracts.
    """

    def __init__(self) -> None:
        self.model_name = "GAN Weather Predictor"
        self.model_ready = False
        self.model_version = "scaffold-v1"

    def get_prediction_overview(
        self,
        weather_data: List[Dict[str, Any]],
        sites: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        grouped = self._group_latest_station_history(weather_data, sites)
        stations = []

        for site in sites:
            station_id = site["id"]
            readings = grouped.get(station_id, [])
            stations.append(
                {
                    "id": station_id,
                    "name": site["name"],
                    "label": site.get("label", site["name"]),
                    "has_water_level": site.get("has_water_level", False),
                    "predictions": self._build_station_predictions(readings),
                }
            )

        return {
            "model": {
                "name": self.model_name,
                "version": self.model_version,
                "ready": self.model_ready,
                "status": "GAN scaffold mode",
                "message": "Baseline projections are shown until trained GAN weights and historical training data are added.",
            },
            "generated_at": datetime.now().isoformat(),
            "stations": stations,
        }

    def _group_latest_station_history(
        self,
        weather_data: List[Dict[str, Any]],
        sites: List[Dict[str, Any]],
    ) -> Dict[str, List[Dict[str, Any]]]:
        station_ids = {site["id"] for site in sites}
        grouped: Dict[str, List[Dict[str, Any]]] = {station_id: [] for station_id in station_ids}

        for reading in weather_data:
            station_id = reading.get("StationID")
            if station_id in grouped:
                grouped[station_id].append(reading)

        for station_id, readings in grouped.items():
            readings.sort(
                key=lambda item: item.get("DateTime")
                or item.get("DateTimeStamp")
                or "",
                reverse=True,
            )
            grouped[station_id] = readings[:48]

        return grouped

    def _build_station_predictions(
        self,
        readings: List[Dict[str, Any]],
    ) -> Dict[str, Dict[str, Any]]:
        latest = readings[0] if readings else {}
        temperature_values = self._collect_numeric(readings, "Temperature")
        humidity_values = self._collect_numeric(readings, "Humidity")
        rainfall_values = self._collect_numeric(readings, "HourlyRain")

        base_temperature = self._resolve_value(latest.get("Temperature"), temperature_values)
        base_humidity = self._resolve_value(latest.get("Humidity"), humidity_values)
        base_rainfall = self._resolve_value(latest.get("HourlyRain"), rainfall_values)

        hourly = self._baseline_prediction(
            title="Hourly Forecast",
            horizon="Next 6 Hours",
            temperature=base_temperature,
            humidity=base_humidity,
            rainfall=base_rainfall,
            confidence=62,
            scale=1.0,
        )
        daily = self._baseline_prediction(
            title="Daily Forecast",
            horizon="Next 24 Hours",
            temperature=base_temperature,
            humidity=base_humidity,
            rainfall=base_rainfall,
            confidence=56,
            scale=0.85,
        )
        weekly = self._baseline_prediction(
            title="Weekly Forecast",
            horizon="Next 7 Days",
            temperature=base_temperature,
            humidity=base_humidity,
            rainfall=base_rainfall,
            confidence=48,
            scale=0.7,
        )

        return {
            "hourly": hourly.to_dict(),
            "daily": daily.to_dict(),
            "weekly": weekly.to_dict(),
        }

    def _baseline_prediction(
        self,
        *,
        title: str,
        horizon: str,
        temperature: Optional[float],
        humidity: Optional[float],
        rainfall: Optional[float],
        confidence: int,
        scale: float,
    ) -> PredictionSnapshot:
        predicted_temperature = self._round_value(self._scale_temperature(temperature, scale))
        predicted_humidity = self._round_value(self._scale_humidity(humidity, scale))
        predicted_rainfall = self._round_value(self._scale_rainfall(rainfall, scale), 2)

        outlook = self._build_outlook(predicted_temperature, predicted_humidity, predicted_rainfall)

        return PredictionSnapshot(
            title=title,
            horizon=horizon,
            outlook=outlook,
            confidence=confidence,
            temperature=predicted_temperature,
            humidity=predicted_humidity,
            rainfall=predicted_rainfall,
            source="Baseline sequence projection (GAN-ready scaffold)",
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

    def _resolve_value(self, latest: Any, values: List[float]) -> Optional[float]:
        try:
            if latest is not None:
                return float(latest)
        except (TypeError, ValueError):
            pass
        return mean(values) if values else None

    def _scale_temperature(self, value: Optional[float], scale: float) -> Optional[float]:
        if value is None:
            return None
        adjustment = 0.8 * scale
        return max(18.0, min(42.0, value + adjustment - 0.4))

    def _scale_humidity(self, value: Optional[float], scale: float) -> Optional[float]:
        if value is None:
            return None
        adjustment = 4.0 * scale - 2.0
        return max(30.0, min(100.0, value + adjustment))

    def _scale_rainfall(self, value: Optional[float], scale: float) -> Optional[float]:
        if value is None:
            return None
        adjustment = 0.6 * scale
        return max(0.0, value + adjustment)

    def _round_value(self, value: Optional[float], decimals: int = 1) -> Optional[float]:
        if value is None:
            return None
        return round(value, decimals)