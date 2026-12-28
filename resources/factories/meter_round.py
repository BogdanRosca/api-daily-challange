"""Builds the sheets engineers send in after a meter-reading round."""

from __future__ import annotations


class MeterRoundFactory:
    """Builds a round sheet: a CSV with one line per meter read, in the order the engineer visited them."""

    _header = "serial_number,register_kwh"

    @classmethod
    def build(cls, register_by_serial: dict[str, str]) -> str:
        return "\n".join([cls._header, *(f"{serial_number},{register_kwh}" for serial_number, register_kwh in register_by_serial.items())])
