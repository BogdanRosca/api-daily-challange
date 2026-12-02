"""Builds hedge upload files."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo


class HedgeFactory:
    """Builds a hedge CSV for one delivery day: one row per half-hour settlement period, each hedging the same volume."""

    _MARCH = 3
    _OCTOBER = 10
    _SUNDAY = 6
    _periods_per_day = 48
    _header = "delivery_date,settlement_period,volume_mwh"
    _volume_step_mwh = Decimal("0.001")
    _settlement_zone = ZoneInfo("Europe/London")
    _settlement_period_length = timedelta(minutes=30)

    @classmethod
    def build(cls, delivery_date: str, volume_mwh: str = "0.500") -> str:
        return cls._build_csv(delivery_date, [volume_mwh] * cls._period_count(delivery_date))

    @classmethod
    def build_for_day_volume(cls, delivery_date: str, day_volume_mwh: str) -> str:
        """Builds a hedge for one day's traded volume in whole kWh: periods differ by at most 1 kWh and add up to exactly the traded volume."""
        period_count = cls._period_count(delivery_date)
        day_volume_kwh = int(Decimal(day_volume_mwh) / cls._volume_step_mwh)
        base_period_kwh, leftover_kwh = divmod(day_volume_kwh, period_count)
        period_volumes_mwh = [
            f"{(base_period_kwh + (1 if period_index < leftover_kwh else 0)) * cls._volume_step_mwh}" for period_index in range(period_count)
        ]
        return cls._build_csv(delivery_date, period_volumes_mwh)

    @classmethod
    def build_from_trades(cls, half_hourly_trades: list[dict[str, str]]) -> str:
        """Builds the hedge for one delivery day from the trading desk's export: one trade per half-hour, keyed by its start in UTC.

        Settlement periods are numbered from 1 at midnight on the UK clock, so each trade's start is read in Europe/London first.
        """
        delivery_dates: set[str] = set()
        hedge_lines = [cls._header]
        for desk_trade in half_hourly_trades:
            uk_period_start = datetime.fromisoformat(desk_trade["period_start"]).astimezone(cls._settlement_zone)
            uk_midnight = uk_period_start.replace(hour=0, minute=0)
            settlement_period = (uk_period_start - uk_midnight) // cls._settlement_period_length + 1
            delivery_dates.add(uk_period_start.date().isoformat())
            hedge_lines.append(f"{uk_period_start.date().isoformat()},{settlement_period},{desk_trade['volume_mwh']}")
        if len(delivery_dates) != 1:
            raise ValueError(f"A hedge covers one UK delivery day, but the trades fall on {sorted(delivery_dates)}")
        return "\n".join(hedge_lines) + "\n"

    @classmethod
    def _build_csv(cls, delivery_date: str, period_volumes_mwh: list[str]) -> str:
        hedge_lines = [cls._header]
        for settlement_period, volume_mwh in enumerate(period_volumes_mwh, start=1):
            hedge_lines.append(f"{delivery_date},{settlement_period},{volume_mwh}")
        return "\n".join(hedge_lines) + "\n"

    @classmethod
    def _period_count(cls, delivery_date: str) -> int:
        date_obj = datetime.strptime(delivery_date, "%Y-%m-%d")
        if cls._is_uk_clock_change_day(date_obj):
            return 46 if date_obj.month == cls._MARCH else 50
        return cls._periods_per_day

    @classmethod
    def _is_uk_clock_change_day(cls, delivery_date: datetime) -> bool:

        if delivery_date.month not in [cls._MARCH, cls._OCTOBER]:
            return False

        if delivery_date.weekday() != cls._SUNDAY:
            return False

        if cls._is_last_sunday_of_month(delivery_date):
            return True

        return False

    @classmethod
    def _is_last_sunday_of_month(cls, delivery_date: datetime) -> bool:
        next_week = delivery_date + timedelta(days=7)
        return next_week.month != delivery_date.month
