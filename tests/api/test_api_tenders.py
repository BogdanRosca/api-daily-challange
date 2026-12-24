from http import HTTPStatus

import pytest

from helpers.api_test_helpers import get_priced_tender, get_site, price_portfolio, request_tender, wait_for_priced_tender
from resources.dependencies.control_room_fake import ApiError, ControlRoomClient
from resources.enums.site_enums import SiteStatus, SiteType
from resources.enums.tender_enums import TenderStatus
from resources.utils.test_data_manager import DataManager, SiteData


@pytest.mark.tenders
class TestApiTenders:
    _buy_rate_pence_per_kwh = 24.6
    _sell_rate_pence_per_kwh = 9.85
    _contract_lengths_in_months = (12, 24, 36)

    def test_api_a_tender_for_a_deactivated_site_is_refused(self, api_client: ControlRoomClient, deactivated_site: SiteData) -> None:
        with pytest.raises(ApiError) as refused_tender:
            api_client.request_tender(deactivated_site.mpan, {"contract_months": 12})
        assert refused_tender.value.status_code == HTTPStatus.CONFLICT, f"{deactivated_site.mpan} was tendered after it was switched off"
        assert get_site(api_client, deactivated_site.mpan)["status"] == SiteStatus.INACTIVE, f"{deactivated_site.mpan} came back on"

    def test_api_a_buy_site_tender_starts_pending_and_is_priced_at_the_buy_rate(
        self, api_client: ControlRoomClient, data_manager: DataManager
    ) -> None:
        unique_buy_site = data_manager.get_next_available_site(site_type=SiteType.BUY)
        pending_tender = request_tender(api_client, unique_buy_site.mpan, 12)
        priced_tender = wait_for_priced_tender(api_client, pending_tender["id"])
        assert (pending_tender["status"], priced_tender["unit_rate_pence_per_kwh"]) == (TenderStatus.PENDING, self._buy_rate_pence_per_kwh)

    @pytest.mark.parametrize("site_type", [SiteType.SELL], indirect=True)
    def test_api_a_sell_site_tender_is_priced_at_the_sell_rate(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        priced_tender = get_priced_tender(api_client, unique_site.mpan, 24)
        priced_terms = (priced_tender["mpan_core"], priced_tender["contract_months"], priced_tender["unit_rate_pence_per_kwh"])
        assert priced_terms == (unique_site.mpan, 24, self._sell_rate_pence_per_kwh), f"{unique_site.mpan} was priced as {priced_terms}"

    def test_api_a_tender_for_an_unsupported_contract_length_is_refused(self, api_client: ControlRoomClient, data_manager: DataManager) -> None:
        unique_buy_site = data_manager.get_next_available_site(site_type=SiteType.BUY)
        with pytest.raises(ApiError) as refused_tender:
            api_client.request_tender(unique_buy_site.mpan, {"contract_months": 18})
        assert refused_tender.value.status_code == HTTPStatus.UNPROCESSABLE_ENTITY, "an 18-month tender was accepted"

    def test_api_each_contract_length_gets_its_own_priced_tender(self, api_client: ControlRoomClient, data_manager: DataManager) -> None:
        unique_buy_site = data_manager.get_next_available_site(site_type=SiteType.BUY)
        pending_tenders = [request_tender(api_client, unique_buy_site.mpan, contract_months) for contract_months in self._contract_lengths_in_months]
        priced_tenders = [wait_for_priced_tender(api_client, pending_tender["id"]) for pending_tender in pending_tenders]
        priced_lengths = [(priced_tender["contract_months"], priced_tender["status"]) for priced_tender in priced_tenders]
        assert priced_lengths == [(contract_months, TenderStatus.PRICED) for contract_months in self._contract_lengths_in_months]
        assert len({priced_tender["id"] for priced_tender in priced_tenders}) == len(self._contract_lengths_in_months), (
            "two lengths shared one tender"
        )

    def test_api_a_priced_tender_keeps_its_rate_when_read_again(self, api_client: ControlRoomClient, data_manager: DataManager) -> None:
        unique_buy_site = data_manager.get_next_available_site(site_type=SiteType.BUY)
        pending_tender = request_tender(api_client, unique_buy_site.mpan, 36)
        priced_tender = wait_for_priced_tender(api_client, pending_tender["id"])
        reread_rates = [api_client.get_tender(pending_tender["id"]).data["unit_rate_pence_per_kwh"] for _ in range(6)]
        assert reread_rates == [priced_tender["unit_rate_pence_per_kwh"]] * 6, f"{pending_tender['id']} changed its rate after it was priced"

    def test_api_a_portfolio_priced_for_one_length_quotes_each_site_at_its_own_rate(
        self, api_client: ControlRoomClient, data_manager: DataManager
    ) -> None:
        buy_mpan = data_manager.get_next_available_site(site_type=SiteType.BUY).mpan
        sell_mpan = data_manager.get_next_available_site(site_type=SiteType.SELL).mpan
        tenders_by_length = price_portfolio(api_client, [buy_mpan, sell_mpan], [24])
        quoted_rates = {mpan_core: priced_tender["unit_rate_pence_per_kwh"] for mpan_core, priced_tender in tenders_by_length[24].items()}
        assert quoted_rates == {buy_mpan: self._buy_rate_pence_per_kwh, sell_mpan: self._sell_rate_pence_per_kwh}, f"Quoted {quoted_rates}"

    def test_api_a_portfolio_priced_for_two_lengths_quotes_each_site_for_both(self, api_client: ControlRoomClient, data_manager: DataManager) -> None:
        buy_mpan = data_manager.get_next_available_site(site_type=SiteType.BUY).mpan
        sell_mpan = data_manager.get_next_available_site(site_type=SiteType.SELL).mpan
        tenders_by_length = price_portfolio(api_client, [buy_mpan, sell_mpan], [12, 36])
        quoted_months = {
            contract_months: {mpan_core: priced_tender["contract_months"] for mpan_core, priced_tender in site_tenders.items()}
            for contract_months, site_tenders in tenders_by_length.items()
        }
        expected_months = {12: {buy_mpan: 12, sell_mpan: 12}, 36: {buy_mpan: 36, sell_mpan: 36}}
        assert quoted_months == expected_months, f"The portfolio's tenders run for {quoted_months} months"
