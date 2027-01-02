import pytest

from helpers.api_test_helpers import hedge_traded_day, upload_hedge
from resources.dependencies.control_room_fake import ControlRoomClient
from resources.factories.hedge import HedgeFactory


@pytest.mark.hedges
class TestApiHedges:
    _traded_day_volume_mwh = "12.000"

    def test_api_a_hedge_for_each_clock_change_day_covers_every_settlement_period(self, api_client: ControlRoomClient) -> None:
        spring_hedge = upload_hedge(api_client, HedgeFactory.build("2026-03-29"))
        autumn_hedge = upload_hedge(api_client, HedgeFactory.build("2026-10-25"))
        stored_hedges = [(hedge["delivery_date"], hedge["period_count"], hedge["total_volume_mwh"]) for hedge in (spring_hedge, autumn_hedge)]
        # 46 and 50 periods of 0.5 MWh on the days the clocks change
        assert stored_hedges == [("2026-03-29", 46, "23.000"), ("2026-10-25", 50, "25.000")], "A clock-change day was not hedged period by period"

    @pytest.mark.parametrize(
        "delivery_date",
        ["2026-11-20", "2026-03-29", "2026-10-25"],
        ids=["ordinary_day", "spring_clock_change", "autumn_clock_change"],
    )
    def test_api_a_hedge_for_a_days_trade_covers_exactly_the_traded_volume(self, api_client: ControlRoomClient, delivery_date: str) -> None:
        stored_hedge = upload_hedge(api_client, HedgeFactory.build_for_day_volume(delivery_date, self._traded_day_volume_mwh))
        assert stored_hedge["total_volume_mwh"] == self._traded_day_volume_mwh, (
            f"{delivery_date} hedged {stored_hedge['total_volume_mwh']} MWh over {stored_hedge['period_count']} periods, "
            f"but {self._traded_day_volume_mwh} MWh was traded"
        )

    def test_api_a_trade_the_desk_sends_twice_is_hedged_once(self, api_client: ControlRoomClient) -> None:
        desk_export = [
            {"trade_ref": "DT-2101", "delivery_date": "2027-01-14", "volume_mwh": "4.000"},
            {"trade_ref": "DT-2102", "delivery_date": "2027-01-14", "volume_mwh": "7.250"},
            {"trade_ref": "DT-2103", "delivery_date": "2027-01-15", "volume_mwh": "9.000"},
            {"trade_ref": "DT-2102", "delivery_date": "2027-01-14", "volume_mwh": "7.250"},
            {"trade_ref": "DT-2104", "delivery_date": "2027-01-14", "volume_mwh": "1.125"},
        ]
        stored_hedge = hedge_traded_day(api_client, "2027-01-14", desk_export)
        # DT-2101, DT-2102 and DT-2104: 4.000 + 7.250 + 1.125
        assert stored_hedge["total_volume_mwh"] == "12.375", (
            f"14 January was hedged for {stored_hedge['total_volume_mwh']} MWh, not the 12.375 traded"
        )

    def test_api_every_trade_the_desk_struck_for_a_day_is_hedged(self, api_client: ControlRoomClient) -> None:
        desk_export = [
            {"trade_ref": "DT-2201", "delivery_date": "2027-01-21", "volume_mwh": "3.500"},
            {"trade_ref": "DT-2202", "delivery_date": "2027-01-21", "volume_mwh": "5.250"},
            {"trade_ref": "DT-2203", "delivery_date": "2027-01-21", "volume_mwh": "3.500"},
            {"trade_ref": "DT-2202", "delivery_date": "2027-01-21", "volume_mwh": "5.250"},
            {"trade_ref": "DT-2204", "delivery_date": "2027-01-22", "volume_mwh": "6.000"},
        ]
        stored_hedge = hedge_traded_day(api_client, "2027-01-21", desk_export)
        # DT-2201, DT-2202 and DT-2203: 3.500 + 5.250 + 3.500
        assert stored_hedge["total_volume_mwh"] == "12.250", (
            f"21 January was hedged for {stored_hedge['total_volume_mwh']} MWh, not the 12.250 traded"
        )
