"""Builds forecast upload payloads."""

from __future__ import annotations

import uuid
from datetime import date, timedelta
from decimal import Decimal
from typing import Any


class ForecastFactory:
    """Builds a forecast file: one line per half-hour period, the kWh of a period growing by a fixed step through the day."""

    _periods_per_day = 48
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
    def build_moved(cls, forecast_payload: dict[str, Any], days_later: int) -> dict[str, Any]:
        """Builds the same forecast for days_later days on (earlier if negative), in a file of its own. The payload passed in stays as it is."""
        moved_content = forecast_payload["content"]
        for forecast_day in cls._forecast_days(forecast_payload):
            moved_day = (date.fromisoformat(forecast_day) + timedelta(days=days_later)).isoformat()
            moved_content = moved_content.replace(forecast_day, moved_day)
        return {"file_name": f"forecast-{uuid.uuid4().hex[:8]}.csv", "content": moved_content}

    @classmethod
    def _forecast_days(cls, forecast_payload: dict[str, Any]) -> list[str]:
        """The days a forecast file covers, each one once, in the order of the file."""
        return list(dict.fromkeys(forecast_line.split(",")[0] for forecast_line in forecast_payload["content"].splitlines()[1:]))
