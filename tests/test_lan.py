import ipaddress
import socket
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from network_monitor.lan import (
    DeviceStore,
    LocalNetwork,
    detect_local_network,
    parse_neighbor_output,
    ping_host,
    run_monitor,
    scan_network,
    scan_addresses,
)


class LanMonitoringTests(unittest.TestCase):
    @patch(
        "network_monitor.lan.psutil.net_if_addrs",
        return_value={
            "wlan0": [
                SimpleNamespace(
                    family=socket.AF_INET,
                    address="192.168.1.12",
                    netmask="255.255.255.0",
                )
            ]
        },
    )
    @patch("network_monitor.lan.socket.socket")
    def test_detects_the_default_route_private_interface(self, make_socket, _addresses):
        route_socket = make_socket.return_value
        route_socket.getsockname.return_value = ("192.168.1.12", 0)

        result = detect_local_network()

        self.assertEqual(result.interface, "wlan0")
        self.assertEqual(result.address, ipaddress.ip_address("192.168.1.12"))
        self.assertEqual(result.network, ipaddress.ip_network("192.168.1.0/24"))
        route_socket.connect.assert_called_once_with(("192.0.2.1", 9))
        route_socket.close.assert_called_once()

    def test_scan_addresses_excludes_local_host_and_caps_large_network(self):
        network = ipaddress.ip_network("10.2.0.0/16")
        addresses = scan_addresses(network, ipaddress.ip_address("10.2.5.20"))

        self.assertEqual(len(addresses), 255)
        self.assertNotIn(ipaddress.ip_address("10.2.5.20"), addresses)
        self.assertEqual(addresses[0], ipaddress.ip_address("10.2.5.0"))
        self.assertEqual(addresses[-1], ipaddress.ip_address("10.2.5.255"))

    def test_parse_neighbor_output_matches_ip_and_mac(self):
        output = (
            "192.168.1.12 dev wlan0 lladdr aa:bb:cc:dd:ee:ff REACHABLE\n"
            "? (192.168.1.13) at 00-11-22-33-44-55 on en0\n"
            "192.168.1.14 dev wlan0 INCOMPLETE\n"
        )
        self.assertEqual(
            parse_neighbor_output(output),
            {
                "192.168.1.12": "aa:bb:cc:dd:ee:ff",
                "192.168.1.13": "00:11:22:33:44:55",
            },
        )

    @patch(
        "network_monitor.lan.read_neighbor_table",
        return_value={"192.168.1.2": "aa:bb:cc:dd:ee:ff"},
    )
    @patch("network_monitor.lan.ping_host", return_value=3.5)
    def test_scan_network_returns_reachable_devices_with_neighbor_mac(
        self, ping, _neighbors
    ):
        local_network = LocalNetwork(
            "wlan0",
            ipaddress.ip_address("192.168.1.1"),
            ipaddress.ip_network("192.168.1.0/30"),
        )

        devices = scan_network(local_network, workers=1)

        self.assertEqual(
            devices,
            [{"ip": "192.168.1.2", "latency_ms": 3.5, "mac": "aa:bb:cc:dd:ee:ff"}],
        )
        ping.assert_called_once_with(ipaddress.ip_address("192.168.1.2"), 1.0)

    def test_monitor_sleeps_after_each_scan(self):
        local_network = LocalNetwork(
            "wlan0",
            ipaddress.ip_address("192.168.1.1"),
            ipaddress.ip_network("192.168.1.0/30"),
        )
        with (
            patch("network_monitor.lan.shutil.which", return_value="/usr/bin/ping"),
            patch("network_monitor.lan.detect_local_network", return_value=local_network),
            patch("network_monitor.lan.scan_network", return_value=[]),
            patch("network_monitor.lan.DeviceStore"),
            patch("network_monitor.lan.time.sleep", side_effect=KeyboardInterrupt) as sleep,
            patch("builtins.print"),
        ):
            with self.assertRaises(KeyboardInterrupt):
                run_monitor(interval=5)

        sleep.assert_called_once_with(5)

    @patch("network_monitor.lan.platform.system", return_value="Linux")
    @patch("network_monitor.lan.subprocess.run")
    def test_ping_host_reports_latency_only_for_success(self, run, _system):
        run.return_value.returncode = 0
        self.assertIsNotNone(ping_host("192.168.1.12"))
        self.assertEqual(
            run.call_args.args[0][:6],
            ["ping", "-n", "-c", "1", "-W", "1"],
        )

        run.return_value.returncode = 1
        self.assertIsNone(ping_host("192.168.1.12"))

    def test_store_updates_known_devices_and_marks_missing_ones_offline(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "devices.db"
            with DeviceStore(str(database)) as store:
                store.save_scan(
                    [{"ip": "192.168.1.12", "mac": "aa:bb:cc:dd:ee:ff", "latency_ms": 4.2}],
                    "2026-12-07T10:00:00+00:00",
                )
                store.save_scan([], "2026-12-07T10:01:00+00:00")

            with sqlite3.connect(database) as connection:
                row = connection.execute(
                    "SELECT ip, mac, reachable, latency_ms, last_seen, checked_at FROM devices"
                ).fetchone()

        self.assertEqual(
            row,
            (
                "192.168.1.12",
                "aa:bb:cc:dd:ee:ff",
                0,
                None,
                "2026-12-07T10:00:00+00:00",
                "2026-12-07T10:01:00+00:00",
            ),
        )


if __name__ == "__main__":
    unittest.main()
