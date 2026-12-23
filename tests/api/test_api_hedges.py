import pytest

from helpers.api_test_helpers import hedge_block_trade, upload_hedge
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

    def test_api_a_block_trade_over_the_clock_change_weekend_hedges_each_of_its_days(self, api_client: ControlRoomClient) -> None:
        stored_hedges = hedge_block_trade(api_client, ["2026-10-24", "2026-10-25", "2026-10-26"], "0.250")
        hedged_days = [(hedge["delivery_date"], hedge["total_volume_mwh"]) for hedge in stored_hedges]
        # 0.250 MWh in each of 48, 50 and 48 settlement periods
        assert hedged_days == [("2026-10-24", "12.000"), ("2026-10-25", "12.500"), ("2026-10-26", "12.000")], f"The block was hedged as {hedged_days}"

    def test_api_a_working_days_block_trade_hedges_every_working_day_of_the_fortnight(self, api_client: ControlRoomClient) -> None:
        # Monday 4 January to Sunday 17 January 2027
        stored_hedges = hedge_block_trade(api_client, HedgeFactory.working_days("2027-01-04", "2027-01-17"), "0.250")
        hedged_days = [hedge["delivery_date"] for hedge in stored_hedges]
        first_week = ["2027-01-04", "2027-01-05", "2027-01-06", "2027-01-07", "2027-01-08"]
        second_week = ["2027-01-11", "2027-01-12", "2027-01-13", "2027-01-14", "2027-01-15"]
        assert hedged_days == [*first_week, *second_week], f"The fortnight's block was hedged on {len(hedged_days)} days, not 10: {hedged_days}"
