from decimal import Decimal
from http import HTTPStatus

import pytest

from helpers.api_test_helpers import (
    get_meter_usage_kwh,
    list_meter_readings,
    list_serials_missed_on_round,
    list_site_meters,
    register_meter,
    submit_meter_reading,
    submit_round_sheet,
)
from resources.dependencies.control_room_fake import ApiError, ControlRoomClient
from resources.factories.meter import MeterFactory
from resources.factories.meter_round import MeterRoundFactory
from resources.utils.test_data_manager import SiteData


@pytest.mark.meters
class TestApiMeters:
    _register_by_riser = {"1": "412.500", "2": "388.125", "11": "97.250", "12": "1204.000"}

    def test_api_a_sites_meters_are_listed_in_registration_order_across_pages(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        meters_to_register = 7
        meter_payloads = [MeterFactory.build() for _ in range(meters_to_register)]
        registered_serials = [register_meter(api_client, unique_site.mpan, meter_payload)["serial_number"] for meter_payload in meter_payloads]
        listed_serials = [site_meter["serial_number"] for site_meter in list_site_meters(api_client, unique_site.mpan)]
        assert listed_serials == registered_serials

    def test_api_a_meter_register_may_stay_level_but_a_reading_may_not_repeat_a_date(
        self, api_client: ControlRoomClient, unique_site: SiteData
    ) -> None:
        meter = register_meter(api_client, unique_site.mpan, MeterFactory.build())
        submit_meter_reading(api_client, meter["id"], "2026-11-01", "100.000")
        submit_meter_reading(api_client, meter["id"], "2026-11-02", "100.000")
        with pytest.raises(ApiError) as repeated_date_error:
            api_client.submit_reading(meter["id"], {"read_at": "2026-11-02", "register_kwh": "120.000"})
        assert repeated_date_error.value.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        stored_readings = api_client.list_readings(meter["id"]).data["items"]
        assert [(stored["read_at"], stored["register_kwh"]) for stored in stored_readings] == [("2026-11-01", "100.000"), ("2026-11-02", "100.000")]

    def test_api_a_meters_usage_for_a_month_is_its_latest_register_minus_its_first(
        self, api_client: ControlRoomClient, unique_site: SiteData
    ) -> None:
        weekly_registers = {
            "2026-11-01": "940.250",
            "2026-11-08": "987.500",
            "2026-11-15": "1003.125",
            "2026-11-22": "1031.000",
            "2026-11-29": "1058.750",
        }
        meter = register_meter(api_client, unique_site.mpan, MeterFactory.build())
        for read_at, register_kwh in weekly_registers.items():
            submit_meter_reading(api_client, meter["id"], read_at, register_kwh)
        assert get_meter_usage_kwh(api_client, meter["id"]) == Decimal("118.500"), f"{meter['id']} did not record 118.500 kWh in November"

    @pytest.mark.parametrize("missed_riser", ["12", "1"], ids=["riser_12", "riser_1"])
    def test_api_a_meter_missed_on_a_round_is_read_on_the_follow_up_visit(
        self, api_client: ControlRoomClient, unique_site: SiteData, missed_riser: str
    ) -> None:
        building_serial = MeterFactory.build()["serial_number"]
        register_by_serial = {f"{building_serial}-{riser}": register_kwh for riser, register_kwh in self._register_by_riser.items()}
        meter_ids = {
            serial_number: register_meter(api_client, unique_site.mpan, {**MeterFactory.build(), "serial_number": serial_number})["id"]
            for serial_number in register_by_serial
        }
        missed_serial = f"{building_serial}-{missed_riser}"
        round_sheet = MeterRoundFactory.build({serial: register for serial, register in register_by_serial.items() if serial != missed_serial})
        submit_round_sheet(api_client, unique_site.mpan, "2026-12-14", round_sheet)
        serials_to_revisit = list_serials_missed_on_round(api_client, unique_site.mpan, round_sheet)
        follow_up_sheet = MeterRoundFactory.build({serial: register_by_serial[serial] for serial in serials_to_revisit})
        submit_round_sheet(api_client, unique_site.mpan, "2026-12-15", follow_up_sheet)
        read_dates = {serial: [reading["read_at"] for reading in list_meter_readings(api_client, meter_ids[serial])] for serial in meter_ids}
        expected_dates = {serial: ["2026-12-15" if serial == missed_serial else "2026-12-14"] for serial in meter_ids}
        assert read_dates == expected_dates, f"{unique_site.mpan} should have every meter read once, {missed_serial} on the follow-up visit"
