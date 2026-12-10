import pytest

from helpers.api_test_helpers import create_contact, hand_over_primary_contact, list_site_contacts, replace_on_call_rota, update_contact
from resources.dependencies.control_room_fake import ControlRoomClient
from resources.enums.contact_enums import ContactRole
from resources.factories.contact import ContactFactory
from resources.utils.test_data_manager import SiteData


@pytest.mark.smoke
@pytest.mark.contacts
class TestApiContacts:
    _handovers = 3
    _outgoing_rota_size = 3
    _incoming_rota_size = 2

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

    def test_api_a_new_on_call_rota_takes_every_outgoing_contact_off_call(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        create_contact(api_client, unique_site.mpan, ContactFactory.build(role=ContactRole.PRIMARY))
        outgoing_rota = [
            create_contact(api_client, unique_site.mpan, ContactFactory.build(role=ContactRole.OPERATIONS)) for _ in range(self._outgoing_rota_size)
        ]
        incoming_payloads = [ContactFactory.build(role=ContactRole.OPERATIONS) for _ in range(self._incoming_rota_size)]
        incoming_rota = replace_on_call_rota(api_client, unique_site.mpan, outgoing_rota, incoming_payloads)
        on_call_ids = {on_call["id"] for on_call in list_site_contacts(api_client, unique_site.mpan, ContactRole.OPERATIONS)}
        incoming_ids = {incoming_contact["id"] for incoming_contact in incoming_rota}
        assert on_call_ids == incoming_ids, f"{unique_site.mpan} still has {sorted(on_call_ids - incoming_ids)} on call after its rota was replaced"

    def test_api_a_rota_handover_leaves_the_sites_primary_and_billing_contacts_as_they_were(
        self, api_client: ControlRoomClient, unique_site: SiteData
    ) -> None:
        office_contacts = [
            create_contact(api_client, unique_site.mpan, ContactFactory.build(role=role)) for role in (ContactRole.PRIMARY, ContactRole.BILLING)
        ]
        night_engineer = create_contact(api_client, unique_site.mpan, ContactFactory.build(role=ContactRole.OPERATIONS))
        incoming_rota = replace_on_call_rota(api_client, unique_site.mpan, [night_engineer], [ContactFactory.build(role=ContactRole.OPERATIONS)])
        contacts_by_id = {site_contact["id"]: site_contact for site_contact in list_site_contacts(api_client, unique_site.mpan)}
        expected_contacts = {site_contact["id"]: site_contact for site_contact in [*office_contacts, *incoming_rota]}
        assert contacts_by_id == expected_contacts, f"Handing {unique_site.mpan}'s rota over to {incoming_rota[0]['id']} changed its other contacts"
