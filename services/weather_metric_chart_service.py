"""Services for hourly and daily temperature/humidity charts."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Dict, List, Optional

from config import ChartConfig, SiteConfig
from utils.helpers import (
    create_hourly_intervals,
    format_day_label,
    format_time_label,
    parse_weather_timestamp,
    safe_float,
)


MIN_VALID_TEMPERATURE_C = -20.0
MAX_VALID_TEMPERATURE_C = 60.0
MIN_VALID_HUMIDITY_PERCENT = 0.0
MAX_VALID_HUMIDITY_PERCENT = 100.0


@dataclass
class MetricChartDataPoint:
    label: str
    y: float
    level: str
    day: str
    timestamp: str
    count: int
    show_label: bool


@dataclass
class DailyMetricDataPoint:
    date: str
    y: Optional[float]
    label: str
    count: int
    min_value: Optional[float] = None
    max_value: Optional[float] = None


class WeatherMetricChartService:
    """Build hourly chart data for weather metrics like temperature and humidity."""

    def __init__(
        self,
        field_name: str,
        min_valid: Optional[float],
        max_valid: Optional[float],
        decimals: int = 1,
    ):
        self.field_name = field_name
        self.min_valid = min_valid
        self.max_valid = max_valid
        self.decimals = decimals

    def get_24hour_intervals_per_station(
        self,
        weather_data: List[Dict],
        sites: List[Dict],
        target_date: Optional[datetime] = None,
    ) -> Dict[str, List[MetricChartDataPoint]]:
        display_date = self._determine_display_date(weather_data, target_date)

        start_time = display_date.replace(
            hour=ChartConfig.CHART_START_HOUR,
            minute=0,
            second=0,
            microsecond=0,
        )
        end_time = display_date.replace(
            hour=ChartConfig.CHART_END_HOUR,
            minute=0,
            second=0,
            microsecond=0,
        )

        intervals = create_hourly_intervals(
            start_time, end_time, ChartConfig.DATA_INTERVAL_HOURS
        )

        station_interval_data = self._group_readings_by_station_and_interval(
            weather_data, intervals, start_time, end_time
        )

        result = {}
        for site in sites:
            station_id = site["id"]
            station_data = station_interval_data.get(station_id, {})
            result[station_id] = self._format_interval_data(
                intervals, station_data, display_date
            )

        return result

    def _determine_display_date(
        self, weather_data: List[Dict], target_date: Optional[datetime]
    ) -> datetime:
        if target_date:
            return target_date

        latest_timestamp = None
        for reading in weather_data or []:
            parsed = parse_weather_timestamp(
                reading.get("DateTime") or reading.get("DateTimeStamp")
            )
            if parsed and (latest_timestamp is None or parsed > latest_timestamp):
                latest_timestamp = parsed

        return latest_timestamp or datetime.now()

    def _group_readings_by_station_and_interval(
        self,
        weather_data: List[Dict],
        intervals: List[datetime],
        start_time: datetime,
        end_time: datetime,
    ) -> Dict[str, Dict[datetime, List[float]]]:
        station_data = defaultdict(lambda: defaultdict(list))

        for reading in weather_data:
            parsed_time = parse_weather_timestamp(
                reading.get("DateTime") or reading.get("DateTimeStamp")
            )
            if not parsed_time:
                continue
            if not (start_time <= parsed_time <= end_time + timedelta(hours=1)):
                continue

            station_id = reading.get("StationID")
            value = safe_float(reading.get(self.field_name))

            if not station_id or value is None or not self._is_valid_value(value):
                continue

            for interval_time in intervals:
                next_interval = interval_time + timedelta(hours=1)
                if interval_time <= parsed_time < next_interval:
                    station_data[station_id][interval_time].append(value)
                    break

        return station_data

    def _format_interval_data(
        self,
        intervals: List[datetime],
        interval_data: Dict[datetime, List[float]],
        display_date: datetime,
    ) -> List[MetricChartDataPoint]:
        result = []

        for interval_time in intervals:
            values = interval_data.get(interval_time, [])
            avg_value = sum(values) / len(values) if values else 0
            y_value = round(avg_value, self.decimals)
            show_label = interval_time.hour % ChartConfig.LABEL_INTERVAL_HOURS == 0

            result.append(
                MetricChartDataPoint(
                    label=format_time_label(interval_time),
                    y=y_value,
                    level="normal",
                    day=format_day_label(interval_time, display_date),
                    timestamp=interval_time.isoformat(),
                    count=len(values),
                    show_label=show_label,
                )
            )

        return result

    def get_available_date_range(self, weather_data: List[Dict]) -> Optional[Dict]:
        valid_dates = []
        for reading in weather_data or []:
            parsed_time = parse_weather_timestamp(
                reading.get("DateTime") or reading.get("DateTimeStamp")
            )
            if parsed_time:
                valid_dates.append(parsed_time)

        if not valid_dates:
            return None

        return {
            "earliest": min(valid_dates),
            "latest": max(valid_dates),
        }

    def _is_valid_value(self, value: float) -> bool:
        if self.min_valid is not None and value < self.min_valid:
            return False
        if self.max_valid is not None and value > self.max_valid:
            return False
        return True


class DailyMetricTrendsService:
    """Build daily average trends for weather metrics like temperature and humidity."""

    MONTH_NAMES = [
        "Jan",
        "Feb",
        "Mar",
        "Apr",
        "May",
        "Jun",
        "Jul",
        "Aug",
        "Sep",
        "Oct",
        "Nov",
        "Dec",
    ]

    FULL_MONTH_NAMES = [
        "January",
        "February",
        "March",
        "April",
        "May",
        "June",
        "July",
        "August",
        "September",
        "October",
        "November",
        "December",
    ]

    def __init__(
        self,
        field_name: str,
        min_valid: Optional[float],
        max_valid: Optional[float],
        decimals: int = 1,
    ):
        self.field_name = field_name
        self.min_valid = min_valid
        self.max_valid = max_valid
        self.decimals = decimals

    def get_metric_data(
        self,
        weather_data: List[Dict],
        sites: List[Dict],
        period: str = None,
        year: int = None,
        month: int = None,
    ) -> Dict:
        if not weather_data:
            return {"stations": {}, "date_range": None}

        date_range = self._calculate_date_range(weather_data, period, year, month)
        if not date_range:
            return {"stations": {}, "date_range": None}

        station_daily_data = self._group_all_by_station_and_date(weather_data)
        result = {}

        for site in sites:
            station_id = site["id"]
            daily_data = station_daily_data.get(station_id, {})
            formatted = self._format_range_data(
                daily_data, date_range["start"], date_range["end"]
            )
            result[station_id] = {
                "name": site.get("name", station_id),
                "data": [
                    {
                        "date": point.date,
                        "y": point.y,
                        "label": point.label,
                        "count": point.count,
                        "min": point.min_value,
                        "max": point.max_value,
                    }
                    for point in formatted
                ],
            }

        return {
            "stations": result,
            "date_range": {
                "start": date_range["start"].isoformat(),
                "end": date_range["end"].isoformat(),
                "label": date_range["label"],
                "type": date_range["type"],
            },
            "period": period,
            "year": year,
            "month": month,
        }

    def get_available_periods(self, weather_data: List[Dict]) -> Dict:
        if not weather_data:
            return {"periods": [], "years": [], "months_by_year": {}}

        years = set()
        months_by_year = defaultdict(set)
        for reading in weather_data:
            timestamp = parse_weather_timestamp(
                reading.get("DateTime") or reading.get("DateTimeStamp")
            )
            if timestamp:
                years.add(timestamp.year)
                months_by_year[timestamp.year].add(timestamp.month)

        sorted_years = sorted(years, reverse=True)
        periods = [{"value": "last12", "label": "Last 12 months"}]
        for available_year in sorted_years:
            periods.append({"value": str(available_year), "label": str(available_year)})

        formatted_months = {}
        for available_year, months in months_by_year.items():
            formatted_months[available_year] = [
                {"value": month_value, "label": self.FULL_MONTH_NAMES[month_value - 1]}
                for month_value in sorted(months)
            ]

        return {
            "periods": periods,
            "years": sorted_years,
            "months_by_year": formatted_months,
            "current_year": datetime.now().year,
        }

    def _calculate_date_range(
        self,
        weather_data: List[Dict],
        period: Optional[str],
        year: Optional[int],
        month: Optional[int],
    ) -> Optional[Dict]:
        today = datetime.now()

        if period == "last12":
            earliest = self._get_earliest_date(weather_data)
            if not earliest:
                return None

            end_date = today
            start_12_months_ago = today - timedelta(days=365)
            start_date = max(earliest, start_12_months_ago)
            return {
                "start": start_date,
                "end": end_date,
                "label": "Last 12 months",
                "type": "last12",
            }

        if year:
            if month:
                start_date = datetime(year, month, 1)
                if month == 12:
                    end_date = datetime(year, 12, 31)
                else:
                    end_date = datetime(year, month + 1, 1) - timedelta(days=1)
                if end_date > today:
                    end_date = today
                return {
                    "start": start_date,
                    "end": end_date,
                    "label": f"{self.FULL_MONTH_NAMES[month - 1]} {year}",
                    "type": "month",
                }

            return {
                "start": datetime(year, 1, 1),
                "end": datetime(year, 12, 31),
                "label": str(year),
                "type": "year",
            }

        current_year = today.year
        return {
            "start": datetime(current_year, 1, 1),
            "end": datetime(current_year, 12, 31),
            "label": str(current_year),
            "type": "year",
        }

    def _get_earliest_date(self, weather_data: List[Dict]) -> Optional[datetime]:
        earliest = None
        for reading in weather_data:
            timestamp = parse_weather_timestamp(
                reading.get("DateTime") or reading.get("DateTimeStamp")
            )
            if timestamp and (earliest is None or timestamp < earliest):
                earliest = timestamp
        return earliest

    def _group_all_by_station_and_date(
        self, weather_data: List[Dict]
    ) -> Dict[str, Dict[str, List[float]]]:
        station_data = defaultdict(lambda: defaultdict(list))

        for reading in weather_data:
            timestamp = parse_weather_timestamp(
                reading.get("DateTime") or reading.get("DateTimeStamp")
            )
            if not timestamp:
                continue

            station_id = reading.get("StationID")
            value = safe_float(reading.get(self.field_name))
            if not station_id or value is None or not self._is_valid_value(value):
                continue

            date_key = timestamp.strftime("%Y-%m-%d")
            station_data[station_id][date_key].append(value)

        return station_data

    def _format_range_data(
        self,
        daily_data: Dict[str, List[float]],
        start_date: datetime,
        end_date: datetime,
    ) -> List[DailyMetricDataPoint]:
        result = []
        current_date = start_date

        while current_date <= end_date:
            date_key = current_date.strftime("%Y-%m-%d")
            month = current_date.month
            day = current_date.day
            year = current_date.year
            values = daily_data.get(date_key, [])

            average_value = round(sum(values) / len(values), self.decimals) if values else None
            min_value = round(min(values), self.decimals) if values else None
            max_value = round(max(values), self.decimals) if values else None
            count = len(values)

            label = f"{self.MONTH_NAMES[month - 1]} {year}" if day == 1 else f"{self.MONTH_NAMES[month - 1]} {day}, {year}"

            result.append(
                DailyMetricDataPoint(
                    date=date_key,
                    y=average_value,
                    label=label,
                    count=count,
                    min_value=min_value,
                    max_value=max_value,
                )
            )

            current_date += timedelta(days=1)

        return result

    def _is_valid_value(self, value: float) -> bool:
        if self.min_valid is not None and value < self.min_valid:
            return False
        if self.max_valid is not None and value > self.max_valid:
            return False
        return True


class TemperatureService(WeatherMetricChartService):
    def __init__(self):
        super().__init__(
            field_name="Temperature",
            min_valid=MIN_VALID_TEMPERATURE_C,
            max_valid=MAX_VALID_TEMPERATURE_C,
            decimals=1,
        )


class HumidityService(WeatherMetricChartService):
    def __init__(self):
        super().__init__(
            field_name="Humidity",
            min_valid=MIN_VALID_HUMIDITY_PERCENT,
            max_valid=MAX_VALID_HUMIDITY_PERCENT,
            decimals=1,
        )


class TemperatureTrendsService(DailyMetricTrendsService):
    def __init__(self):
        super().__init__(
            field_name="Temperature",
            min_valid=MIN_VALID_TEMPERATURE_C,
            max_valid=MAX_VALID_TEMPERATURE_C,
            decimals=1,
        )


class HumidityTrendsService(DailyMetricTrendsService):
    def __init__(self):
        super().__init__(
            field_name="Humidity",
            min_valid=MIN_VALID_HUMIDITY_PERCENT,
            max_valid=MAX_VALID_HUMIDITY_PERCENT,
            decimals=1,
        )