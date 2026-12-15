from typing import Any

import pytest

from helpers.api_test_helpers import create_alert_rule, delete_alert_rule, evaluate_day, get_alert_feed, list_site_alerts
from resources.dependencies.control_room_fake import ControlRoomClient
from resources.enums.alert_enums import AlertChannel
from resources.factories.alert_rule import AlertRuleFactory
from resources.utils.test_data_manager import SiteData


@pytest.mark.alerts
class TestApiAlerts:
    _feed_size = 3

    def test_api_a_week_of_consumption_alerts_only_on_days_above_the_threshold(self, api_client: ControlRoomClient, unique_site: SiteData) -> None:
        alert_rule = create_alert_rule(api_client, unique_site.mpan, AlertRuleFactory.build(threshold_kwh="100.000"))
        daily_kwh = {
            "2026-11-01": "80.000",
            "2026-11-02": "100.000",
            "2026-11-03": "100.001",
            "2026-11-04": "120.500",
            "2026-11-05": "99.999",
            "2026-11-06": "150.000",
            "2026-11-07": "60.000",
            "2026-11-08": "101.000",
        }
        for day, kwh in daily_kwh.items():
            evaluate_day(api_client, unique_site.mpan, day, kwh)
        alerted_days = [site_alert["day"] for site_alert in list_site_alerts(api_client, unique_site.mpan)]
        assert alerted_days == ["2026-11-03", "2026-11-04", "2026-11-06", "2026-11-08"], f"Rule {alert_rule['id']} alerted on the wrong days"

    def test_api_a_sites_alert_feed_shows_its_newest_alerts_first(
        self, api_client: ControlRoomClient, unique_site: SiteData, alert_rule: dict[str, Any]
    ) -> None:
        # in the order the readings reached the alert engine: the 1 December reading came in late, after the rest of the week
        daily_kwh = {
            "2026-12-02": "130.000",
            "2026-12-03": "100.000",
            "2026-12-04": "145.250",
            "2026-12-05": "101.500",
            "2026-12-06": "88.000",
            "2026-12-07": "112.125",
            "2026-12-08": "100.001",
            "2026-12-01": "126.000",
        }
        for day, kwh in daily_kwh.items():
            evaluate_day(api_client, unique_site.mpan, day, kwh)
        feed_days = [feed_alert["day"] for feed_alert in get_alert_feed(api_client, unique_site.mpan, self._feed_size)]
        # the late 1 December alert was raised last, so it heads the feed, ahead of the 8th and the 7th
        assert feed_days == ["2026-12-01", "2026-12-08", "2026-12-07"], (
            f"The alert feed of {unique_site.mpan} (rule {alert_rule['id']}) shows {feed_days}, not its three newest alerts"
        )

    def test_api_a_deleted_alert_rule_stops_alerting(self, api_client: ControlRoomClient, unique_site: SiteData, alert_rule: dict[str, Any]) -> None:
        triggered_before_delete = evaluate_day(api_client, unique_site.mpan, "2026-11-09", "120.000")
        delete_alert_rule(api_client, alert_rule["id"])
        triggered_after_delete = evaluate_day(api_client, unique_site.mpan, "2026-11-10", "120.000")
        alerted_days = [site_alert["day"] for site_alert in list_site_alerts(api_client, unique_site.mpan)]
        assert (triggered_before_delete, triggered_after_delete, alerted_days) == ([alert_rule["id"]], [], ["2026-11-09"]), (
            f"Rule {alert_rule['id']} kept alerting after it was deleted"
        )

    def test_api_a_fortnight_of_consumption_alerts_each_rule_only_on_days_above_its_own_threshold(
        self, api_client: ControlRoomClient, unique_site: SiteData
    ) -> None:
        email_rule = create_alert_rule(api_client, unique_site.mpan, AlertRuleFactory.build(threshold_kwh="100.000"))
        sms_rule = create_alert_rule(api_client, unique_site.mpan, AlertRuleFactory.build(threshold_kwh="150.000", channel=AlertChannel.SMS))
        daily_kwh = {
            "2026-11-16": "90.000",
            "2026-11-17": "100.000",
            "2026-11-18": "100.001",
            "2026-11-19": "95.500",
            "2026-11-20": "150.000",
            "2026-11-21": "60.250",
            "2026-11-22": "58.000",
            "2026-11-23": "150.001",
            "2026-11-24": "99.999",
            "2026-11-25": "88.125",
            "2026-11-26": "210.000",
            "2026-11-27": "97.000",
            "2026-11-28": "64.500",
            "2026-11-29": "61.000",
        }
        for day, kwh in daily_kwh.items():
            evaluate_day(api_client, unique_site.mpan, day, kwh)
        alerted = sorted((site_alert["day"], site_alert["channel"]) for site_alert in list_site_alerts(api_client, unique_site.mpan))
        expected_alerts = [
            ("2026-11-18", AlertChannel.EMAIL),
            ("2026-11-20", AlertChannel.EMAIL),
            ("2026-11-23", AlertChannel.EMAIL),
            ("2026-11-23", AlertChannel.SMS),
            ("2026-11-26", AlertChannel.EMAIL),
            ("2026-11-26", AlertChannel.SMS),
        ]
        assert alerted == expected_alerts, f"Rules {email_rule['id']} (EMAIL) and {sms_rule['id']} (SMS) alerted on the wrong days"
