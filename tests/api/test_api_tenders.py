from http import HTTPStatus

import pytest

from helpers.api_test_helpers import bill_month_at_tendered_rate, get_priced_tender, get_site, request_tender, wait_for_priced_tender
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

    @pytest.mark.parametrize(
        ("site_type", "consumption_kwh", "expected_pence"),
        [(SiteType.BUY, "1012.500", 24908), (SiteType.SELL, "1010.000", -9949)],
        indirect=["site_type"],
        ids=["BUY", "SELL"],
    )
    def test_api_a_month_billed_at_a_tendered_rate_is_charged_what_the_tender_quoted(
        self, api_client: ControlRoomClient, unique_site: SiteData, consumption_kwh: str, expected_pence: int
    ) -> None:
        # Worked by hand: 1012.5 kWh x 24.6p = 24907.5p and 1010 kWh x 9.85p = 9948.5p, halves rounded away from zero, SELL a credit.
        priced_tender = get_priced_tender(api_client, unique_site.mpan, 12)
        month_invoice = bill_month_at_tendered_rate(api_client, unique_site.mpan, "2026-11", consumption_kwh, priced_tender)
        assert month_invoice["amount_pence"] == expected_pence, (
            f"{unique_site.mpan} was billed {month_invoice['amount_pence']}p for {consumption_kwh} kWh at {priced_tender['id']}, not {expected_pence}"
        )
