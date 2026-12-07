from typing import Any

import pytest

from helpers.api_test_helpers import create_alert_rule, delete_alert_rule, evaluate_day, evaluate_days, list_site_alerts
from resources.dependencies.control_room_fake import ControlRoomClient
from resources.enums.alert_enums import AlertChannel
from resources.factories.alert_rule import AlertRuleFactory
from resources.utils.test_data_manager import SiteData


@pytest.mark.alerts
class TestApiAlerts:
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

    def test_api_two_working_weeks_evaluated_a_week_at_a_time_alert_once_on_each_day_above_the_threshold(
        self, api_client: ControlRoomClient, unique_site: SiteData
    ) -> None:
        alert_rule = create_alert_rule(api_client, unique_site.mpan, AlertRuleFactory.build(threshold_kwh="100.000"))
        working_weeks = [
            {"2026-11-30": "96.500", "2026-12-01": "100.000", "2026-12-02": "104.250", "2026-12-03": "99.999", "2026-12-04": "100.001"},
            {"2026-12-07": "112.000", "2026-12-08": "100.000", "2026-12-09": "87.750", "2026-12-10": "130.500", "2026-12-11": "100.002"},
        ]
        for working_week in working_weeks:
            evaluate_days(api_client, unique_site.mpan, working_week)
        alerted_days = [site_alert["day"] for site_alert in list_site_alerts(api_client, unique_site.mpan)]
        assert alerted_days == ["2026-12-02", "2026-12-04", "2026-12-07", "2026-12-10", "2026-12-11"], (
            f"Rule {alert_rule['id']} did not alert exactly once on each day above its threshold"
        )
