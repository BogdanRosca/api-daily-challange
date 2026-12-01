from decimal import Decimal
from http import HTTPStatus

import pytest

from helpers.api_test_helpers import get_meter_usage_kwh, list_site_meters, register_meter, submit_meter_reading, submit_site_reading
from resources.dependencies.control_room_fake import ApiError, ControlRoomClient
from resources.enums.meter_enums import MeterType
from resources.factories.meter import MeterFactory
from resources.utils.test_data_manager import SiteData


@pytest.mark.meters
class TestApiMeters:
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

    def test_api_readings_after_a_meter_exchange_count_on_the_new_meter(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        old_meter = register_meter(api_client, unique_site.mpan, MeterFactory.build(MeterType.AMR))
        submit_site_reading(api_client, unique_site.mpan, "2026-11-01", "48210.500")
        submit_site_reading(api_client, unique_site.mpan, "2026-11-12", "48562.750")
        new_meter = register_meter(api_client, unique_site.mpan, MeterFactory.build(MeterType.SMART))
        # the exchange is on the 12th: the old meter's last reading and the new meter's first, which starts from zero
        submit_site_reading(api_client, unique_site.mpan, "2026-11-12", "0.000")
        submit_site_reading(api_client, unique_site.mpan, "2026-11-19", "211.375")
        submit_site_reading(api_client, unique_site.mpan, "2026-11-26", "398.000")
        assert get_meter_usage_kwh(api_client, old_meter["id"]) == Decimal("352.250"), f"{old_meter['id']} did not record 352.250 kWh to the exchange"
        assert get_meter_usage_kwh(api_client, new_meter["id"]) == Decimal("398.000"), f"{new_meter['id']} did not record 398.000 kWh after it"
