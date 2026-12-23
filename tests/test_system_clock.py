# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Verify clock changes without mutating the test host.
import threading
import unittest
from unittest.mock import Mock, call

from test_kiwix_catalog import portal


class SystemClockTests(unittest.TestCase):
    def setUp(self):
        self.state = portal.PortalState.__new__(portal.PortalState)
        self.state.upgrading = False
        self.state.software = Mock(lock=threading.RLock(), writers=1)
        self.state.software.running.return_value = False
        self.state.software.check_lock.locked.return_value = False
        self.state.software.busy.return_value = False
        self.before = {"supported": True, "ntp_enabled": True, "ntp_available": True}

    def test_clock_reports_enabled_but_unsynchronized(self):
        self.state.run_timedatectl = Mock(return_value="Timezone=America/Los_Angeles\nCanNTP=yes\nNTP=yes\nNTPSynchronized=no\n")
        status = self.state.clock_status()
        self.assertTrue(status["supported"])
        self.assertTrue(status["ntp_enabled"])
        self.assertFalse(status["ntp_synchronized"])
        self.assertEqual(status["timezone"], "America/Los_Angeles")
        self.assertIsInstance(status["rtc_detected"], bool)

    def test_unavailable_clock_service_is_reported_without_claiming_ntp_state(self):
        self.state.run_timedatectl = Mock(side_effect=RuntimeError("No timedated"))
        status = self.state.clock_status()
        self.assertFalse(status["supported"])
        self.assertIsNone(status["ntp_enabled"])
        self.assertEqual(status["error"], "No timedated")

    def test_manual_sync_restores_enabled_ntp(self):
        self.state.clock_status = Mock(return_value=self.before)
        self.state.run_timedatectl = Mock()
        self.state.update_clock({"action": "set-time", "epoch_seconds": 1800000000, "confirmed": True})
        self.assertEqual(self.state.run_timedatectl.call_args_list, [
            call("set-ntp", "false"), call("set-time", "2027-01-15 08:00:00 UTC"), call("set-ntp", "true"),
        ])

    def test_manual_sync_keeps_disabled_ntp_disabled(self):
        self.state.clock_status = Mock(return_value={**self.before, "ntp_enabled": False})
        self.state.run_timedatectl = Mock()
        self.state.update_clock({"action": "set-time", "epoch_seconds": 1800000000, "confirmed": True})
        self.state.run_timedatectl.assert_called_once_with("set-time", "2027-01-15 08:00:00 UTC")

    def test_restores_ntp_after_failed_time_change(self):
        self.state.clock_status = Mock(return_value=self.before)
        self.state.run_timedatectl = Mock(side_effect=["", RuntimeError("set-time failed"), ""])
        with self.assertRaisesRegex(RuntimeError, "set-time failed"):
            self.state.update_clock({"action": "set-time", "epoch_seconds": 1800000000, "confirmed": True})
        self.assertEqual(self.state.run_timedatectl.call_args_list[-1], call("set-ntp", "true"))

    def test_ntp_toggle_checks_result(self):
        self.state.clock_status = Mock(side_effect=[self.before, {**self.before, "ntp_enabled": False}])
        self.state.run_timedatectl = Mock()
        result = self.state.update_clock({"action": "set-ntp", "enabled": False, "confirmed": True})
        self.assertFalse(result["ntp_enabled"])
        self.state.run_timedatectl.assert_called_once_with("set-ntp", "false")

    def test_invalid_unconfirmed_and_busy_requests_do_not_change_clock(self):
        self.state.clock_status = Mock(return_value=self.before)
        self.state.run_timedatectl = Mock()
        for payload in (
            {"action": "set-time", "epoch_seconds": 1800000000},
            {"action": "set-time", "epoch_seconds": "1800000000", "confirmed": True},
            {"action": "set-time", "epoch_seconds": 0, "confirmed": True},
            {"action": "set-ntp", "enabled": "false", "confirmed": True},
            {"action": "set-time", "epoch_seconds": True, "confirmed": True},
        ):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.state.update_clock(payload)
        self.state.software.busy.return_value = True
        with self.assertRaisesRegex(RuntimeError, "Wait for active"):
            self.state.update_clock({"action": "set-time", "epoch_seconds": 1800000000, "confirmed": True})
        self.state.run_timedatectl.assert_not_called()


if __name__ == "__main__":
    unittest.main()
