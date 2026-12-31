from datetime import date, timedelta

import pytest

from helpers.api_test_helpers import create_contract, list_site_contracts, list_supply_gaps, renew_contract
from resources.dependencies.control_room_fake import ApiError, ControlRoomClient
from resources.enums.contract_enums import ContractType
from resources.enums.site_enums import SiteType
from resources.factories.contract import ContractFactory
from resources.utils.test_data_manager import SiteData


# SELL sites keep the BUY sites of the tests after these in the pool where they were
@pytest.mark.contracts
@pytest.mark.parametrize("site_type", [SiteType.SELL], indirect=True)
class TestApiContracts:
    _renewal_months = 6

    @pytest.mark.usefixtures("overlaps_allowed")
    def test_api_overlapping_contracts_are_both_stored_when_overlaps_are_allowed(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        first_contract = create_contract(api_client, unique_site.mpan, ContractFactory.build("2026-11-01", "2026-11-30"))
        second_contract = create_contract(api_client, unique_site.mpan, ContractFactory.build("2026-11-15", "2026-12-15"))
        listed_ids = [listed_contract["id"] for listed_contract in api_client.list_contracts(unique_site.mpan).data["items"]]
        assert listed_ids == [first_contract["id"], second_contract["id"]], f"{unique_site.mpan} did not keep both contracts"

    def test_api_a_contract_sharing_one_day_with_an_existing_contract_is_rejected(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        create_contract(api_client, unique_site.mpan, ContractFactory.build("2026-11-01", "2026-11-30"))
        with pytest.raises(ApiError) as overlap_error:
            api_client.create_contract(unique_site.mpan, ContractFactory.build("2026-11-30", "2026-12-31"))
        assert overlap_error.value.status_code == 409, f"{unique_site.mpan} accepted a contract sharing 2026-11-30"
        assert [listed_contract["start_date"] for listed_contract in api_client.list_contracts(unique_site.mpan).data["items"]] == ["2026-11-01"]

    def test_api_back_to_back_contracts_either_side_of_the_spring_clock_change_keep_their_uk_dates(
        self, api_client: ControlRoomClient, unique_site: SiteData
    ) -> None:
        create_contract(api_client, unique_site.mpan, ContractFactory.build("2027-03-01", "2027-03-31"))
        create_contract(api_client, unique_site.mpan, ContractFactory.build("2027-04-01", "2027-04-30", ContractType.FLEX))
        listed_contracts = api_client.list_contracts(unique_site.mpan).data["items"]
        stored_dates = [(listed_contract["start_date"], listed_contract["end_date"]) for listed_contract in listed_contracts]
        expected_dates = [("2027-03-01", "2027-03-31"), ("2027-04-01", "2027-04-30")]
        assert stored_dates == expected_dates, f"{unique_site.mpan} did not store March and April as UK dates"

    def test_api_a_sites_fixed_contracts_are_listed_oldest_first_across_pages(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        contract_types_by_month = {
            "2027-01": ContractType.FIXED,
            "2027-02": ContractType.FLEX,
            "2027-03": ContractType.FIXED,
            "2027-04": ContractType.FIXED,
            "2027-05": ContractType.FLEX,
            "2027-06": ContractType.FIXED,
            "2027-07": ContractType.FIXED,
        }
        for month, contract_type in contract_types_by_month.items():
            last_day = (date.fromisoformat(f"{month}-01") + timedelta(days=31)).replace(day=1) - timedelta(days=1)
            create_contract(api_client, unique_site.mpan, ContractFactory.build(f"{month}-01", last_day.isoformat(), contract_type))
        fixed_start_dates = [fixed_contract["start_date"] for fixed_contract in list_site_contracts(api_client, unique_site.mpan, ContractType.FIXED)]
        expected_start_dates = [f"{month}-01" for month, contract_type in contract_types_by_month.items() if contract_type == ContractType.FIXED]
        assert fixed_start_dates == expected_start_dates, f"{unique_site.mpan} did not list exactly its FIXED contracts, oldest first"

    def test_api_a_contract_renewed_twice_runs_on_without_a_gap_or_an_overlap(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        first_contract = create_contract(api_client, unique_site.mpan, ContractFactory.build("2026-06-01", "2026-11-30"))
        first_renewal = renew_contract(api_client, unique_site.mpan, first_contract, self._renewal_months)
        renew_contract(api_client, unique_site.mpan, first_renewal, self._renewal_months)
        site_contracts = list_site_contracts(api_client, unique_site.mpan)
        stored_dates = [(site_contract["start_date"], site_contract["end_date"]) for site_contract in site_contracts]
        expected_dates = [("2026-06-01", "2026-11-30"), ("2026-12-01", "2027-05-31"), ("2027-06-01", "2027-11-30")]
        assert stored_dates == expected_dates, f"{unique_site.mpan} did not keep its contract and both renewals back to back"

    def test_api_a_site_between_two_contracts_has_one_gap_in_its_supply(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        for first_day, last_day in [("2027-01-01", "2027-03-31"), ("2027-05-01", "2027-06-30"), ("2027-07-01", "2027-12-31")]:
            create_contract(api_client, unique_site.mpan, ContractFactory.build(first_day, last_day))
        supply_gaps = list_supply_gaps(api_client, unique_site.mpan)
        assert supply_gaps == [("2027-04-01", "2027-04-30")], f"{unique_site.mpan} is without a contract in April 2027 and at no other time"

    @pytest.mark.usefixtures("overlaps_allowed")
    def test_api_a_fixed_year_with_flex_top_ups_has_no_gap_until_it_ends(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        create_contract(api_client, unique_site.mpan, ContractFactory.build("2027-01-01", "2027-12-31"))
        for first_day, last_day in [("2027-02-01", "2027-02-28"), ("2027-11-01", "2027-11-30")]:
            create_contract(api_client, unique_site.mpan, ContractFactory.build(first_day, last_day, ContractType.FLEX))
        create_contract(api_client, unique_site.mpan, ContractFactory.build("2028-02-01", "2028-12-31"))
        supply_gaps = list_supply_gaps(api_client, unique_site.mpan)
        assert supply_gaps == [("2028-01-01", "2028-01-31")], f"{unique_site.mpan} is without a contract in January 2028 and at no other time"
