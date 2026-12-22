# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# LAN and hotspot address selection. SPDX-License-Identifier: MIT
import json
import unittest
from unittest.mock import Mock, patch

from test_kiwix_catalog import portal


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.state = portal.PortalState.__new__(portal.PortalState)
        self.applied = {}
        config = patch.object(portal, "read_env_file", return_value=self.applied)
        config.start()
        self.addCleanup(config.stop)
        self.ap = {"interface": "wlan0", "running": True, "enabled": True,
                   "ssid": "Offline", "address": "10.0.1.1", "passphrase": "secret"}
        self.state.access_point_status = Mock(return_value=self.ap)

    def info(self, addresses):
        data = [{"ifname": name, "addr_info": [{"local": ip, "scope": "global"}]}
                for name, ip in addresses]
        with patch.object(portal.socket, "gethostname", return_value="Cabin.local"), \
                patch.object(portal.subprocess, "run", return_value=Mock(stdout=json.dumps(data))):
            return self.state.connection_info()

    def test_separates_live_addresses_and_omits_password(self):
        info = self.info([("wlan0", "10.0.1.1"), ("eth0", "192.168.4.28"), ("lo", "127.0.0.1"),
                          ("docker0", "172.17.0.1"), ("wg0", "10.1.0.1"), ("eth1", "169.254.1.2")])
        self.assertEqual(info["lan"], [{"address": "192.168.4.28", "interface": "eth0"}])
        self.assertEqual(info["hostname"], "cabin.local")
        self.assertEqual(info["hotspot"]["address"], "10.0.1.1")
        self.assertNotIn("secret", json.dumps(info))

    def test_saved_settings_do_not_replace_the_running_hotspot(self):
        self.applied.update(interface="wlan1", ssid="Running", wpa_passphrase="private")
        info = self.info([("wlan1", "10.12.0.1"), ("wlan0", "192.168.2.3")])
        self.assertEqual(info["hotspot"]["address"], "10.12.0.1")
        self.assertEqual(info["hotspot"]["ssid"], "Running")
        self.assertEqual(info["lan"][0]["interface"], "wlan0")
        self.assertNotIn("private", json.dumps(info))

    def test_wifi_client_and_inactive_ap(self):
        self.ap.update(enabled=False, running=False)
        info = self.info([("wlan0", "192.168.2.3")])
        self.assertIsNone(info["hotspot"]["address"])
        self.assertEqual(info["lan"][0]["address"], "192.168.2.3")
        self.assertEqual(info["hotspot"]["configured"], "10.0.1.1")

    def test_no_guessed_addresses_when_ip_unavailable(self):
        with patch.object(portal.subprocess, "run", side_effect=FileNotFoundError):
            info = self.state.connection_info()
        self.assertEqual(info["lan"], [])
        self.assertIsNone(info["hotspot"]["address"])
