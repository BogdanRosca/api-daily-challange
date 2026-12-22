"""Builds forecast upload payloads."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any


class ForecastFactory:
    """Builds a forecast file: one line per half-hour period, the kWh of a period growing by a fixed step through the day."""

    _periods_per_day = 48
    _period_length = timedelta(minutes=30)
    _header = "day,period,kwh"
    _watt_hour = Decimal("0.001")

    @classmethod
    def build(cls, forecast_days: list[str], kwh_step: str = "0.1") -> dict[str, Any]:
        forecast_lines = [cls._header]
        step_kwh = Decimal(kwh_step)
        assert step_kwh == step_kwh.quantize(cls._watt_hour), f"A step of {kwh_step} kWh is finer than the 0.001 kWh a forecast can carry"
        for forecast_day in forecast_days:
            for period in range(1, cls._periods_per_day + 1):
                forecast_lines.append(f"{forecast_day},{period},{(step_kwh * period):.3f}")
        return {"file_name": f"forecast-{uuid.uuid4().hex[:8]}.csv", "content": "\n".join(forecast_lines) + "\n"}

    @classmethod
    def build_with_outage(cls, forecast_days: list[str], outage_start: datetime, outage_end: datetime, kwh_step: str = "0.1") -> dict[str, Any]:
        """Builds the same file for a site that is switched off from outage_start up to, but not including, outage_end: 0 kWh in those periods."""
        forecast_payload = cls.build(forecast_days, kwh_step)
        forecast_lines = forecast_payload["content"].splitlines()
        outage_lines = [cls._header]
        for forecast_line in forecast_lines[1:]:
            forecast_day, period, period_kwh = forecast_line.split(",")
            planned_kwh = "0.000" if cls._is_in_outage(forecast_day, int(period), outage_start, outage_end) else period_kwh
            outage_lines.append(f"{forecast_day},{period},{planned_kwh}")
        return {**forecast_payload, "content": "\n".join(outage_lines) + "\n"}

    @classmethod
    def _is_in_outage(cls, forecast_day: str, period: int, outage_start: datetime, outage_end: datetime) -> bool:
        period_start = datetime.fromisoformat(forecast_day) + period * cls._period_length
        return outage_start <= period_start < outage_end
