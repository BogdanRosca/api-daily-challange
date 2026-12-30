import pytest

from helpers.api_test_helpers import (
    create_contact,
    hand_over_primary_contact,
    list_site_contacts,
    remove_leaver,
    remove_leavers,
    update_contact,
)
from resources.dependencies.control_room_fake import ControlRoomClient
from resources.enums.contact_enums import ContactRole
from resources.factories.contact import ContactFactory
from resources.utils.test_data_manager import SiteData


@pytest.mark.smoke
@pytest.mark.contacts
class TestApiContacts:
    _handovers = 3
    _engineer_emails = ("priya.shah@example.com", "dan.marsh@example.com", "jordan.marsh@example.com", "lewis.kay@example.com")

    def test_api_changing_a_contacts_email_keeps_their_other_details(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        contact = create_contact(api_client, unique_site.mpan, ContactFactory.build(role=ContactRole.BILLING))
        new_email = f"moved.{contact['email']}"
        updated_contact = update_contact(api_client, contact, {"email": new_email})
        assert updated_contact == {**contact, "email": new_email}, f"Changing the email of {contact['id']} changed other details"

    def test_api_each_primary_contact_handover_leaves_only_the_new_primary(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        create_contact(api_client, unique_site.mpan, ContactFactory.build(role=ContactRole.PRIMARY))
        billing_contact = create_contact(api_client, unique_site.mpan, ContactFactory.build(role=ContactRole.BILLING))
        for _ in range(self._handovers):
            new_primary = hand_over_primary_contact(api_client, unique_site.mpan, ContactFactory.build(role=ContactRole.PRIMARY))
            contact_roles = {site_contact["id"]: site_contact["role"] for site_contact in list_site_contacts(api_client, unique_site.mpan)}
            assert contact_roles == {new_primary["id"]: ContactRole.PRIMARY, billing_contact["id"]: ContactRole.BILLING}, (
                f"Handing {unique_site.mpan} over to {new_primary['id']} did not leave it as the only PRIMARY"
            )

    def test_api_a_primary_handover_leaves_the_sites_other_contacts_as_they_were(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        create_contact(api_client, unique_site.mpan, ContactFactory.build(role=ContactRole.PRIMARY))
        other_contacts = [
            create_contact(api_client, unique_site.mpan, ContactFactory.build(role=role)) for role in (ContactRole.BILLING, ContactRole.OPERATIONS)
        ]
        new_primary = hand_over_primary_contact(api_client, unique_site.mpan, ContactFactory.build(role=ContactRole.PRIMARY))
        contacts_by_id = {site_contact["id"]: site_contact for site_contact in list_site_contacts(api_client, unique_site.mpan)}
        expected_contacts = {site_contact["id"]: site_contact for site_contact in [new_primary, *other_contacts]}
        assert contacts_by_id == expected_contacts, f"Handing {unique_site.mpan} over to {new_primary['id']} changed its other contacts"

    def test_api_removing_one_leaver_keeps_every_other_engineer(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        self._add_engineers(api_client, unique_site.mpan)
        remove_leaver(api_client, unique_site.mpan, "jordan.marsh@example.com")
        remaining_emails = self._engineer_emails_on_site(api_client, unique_site.mpan)
        assert remaining_emails == ["dan.marsh@example.com", "lewis.kay@example.com", "priya.shah@example.com"], (
            f"Only jordan.marsh@example.com left {unique_site.mpan}"
        )

    def test_api_removing_two_leavers_keeps_every_other_engineer(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        self._add_engineers(api_client, unique_site.mpan)
        remove_leavers(api_client, unique_site.mpan, ["jordan.marsh@example.com", "lewis.kay@example.com"])
        remaining_emails = self._engineer_emails_on_site(api_client, unique_site.mpan)
        assert remaining_emails == ["dan.marsh@example.com", "priya.shah@example.com"], (
            f"Only jordan.marsh@example.com and lewis.kay@example.com left {unique_site.mpan}"
        )

    def _add_engineers(self, api_client: ControlRoomClient, mpan_core: str) -> None:
        for engineer_email in self._engineer_emails:
            create_contact(api_client, mpan_core, {**ContactFactory.build(role=ContactRole.OPERATIONS), "email": engineer_email})

    @staticmethod
    def _engineer_emails_on_site(api_client: ControlRoomClient, mpan_core: str) -> list[str]:
        """The addresses of the site's OPERATIONS contacts, A to Z."""
        return sorted(engineer["email"] for engineer in list_site_contacts(api_client, mpan_core, ContactRole.OPERATIONS))
