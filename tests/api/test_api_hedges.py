import pytest

from helpers.api_test_helpers import hedge_desk_trades, upload_hedge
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

    def test_api_a_week_of_desk_trades_is_hedged_once_per_delivery_day(self, api_client: ControlRoomClient) -> None:
        # the desk's export, in the order the trades were struck: a day can come back later in the week
        desk_trades = [
            ("2026-10-23", "4.000"),
            ("2026-10-23", "7.250"),
            ("2026-10-24", "9.500"),
            ("2026-10-25", "6.000"),
            ("2026-10-26", "12.000"),
            ("2026-10-25", "5.125"),
            ("2026-10-24", "1.500"),
            ("2026-10-27", "10.750"),
        ]
        stored_hedges = hedge_desk_trades(api_client, desk_trades)
        hedged_days = [(hedge["delivery_date"], hedge["period_count"], hedge["total_volume_mwh"]) for hedge in stored_hedges]
        # each day's trades added up by hand; 25 October is the autumn clock change, so 50 periods
        expected_hedges = [
            ("2026-10-23", 48, "11.250"),
            ("2026-10-24", 48, "11.000"),
            ("2026-10-25", 50, "11.125"),
            ("2026-10-26", 48, "12.000"),
            ("2026-10-27", 48, "10.750"),
        ]
        assert hedged_days == expected_hedges, f"The desk's week of {len(desk_trades)} trades was hedged as {hedged_days}"
