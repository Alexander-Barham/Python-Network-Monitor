import ipaddress
import math
import os
import platform
import re
import shutil
import socket
import sqlite3
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import psutil


MAX_SCAN_ADDRESSES = 256
PRIVATE_NETWORKS = tuple(
    ipaddress.ip_network(network)
    for network in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
)


@dataclass(frozen=True)
class LocalNetwork:
    interface: str
    address: ipaddress.IPv4Address
    network: ipaddress.IPv4Network


def detect_local_network():
    """Find the IPv4 network selected by the system's default route."""
    route_socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        route_socket.connect(("192.0.2.1", 9))
        local_address = ipaddress.ip_address(route_socket.getsockname()[0])
    except OSError as error:
        raise RuntimeError("Could not determine the active network interface") from error
    finally:
        route_socket.close()

    for interface, addresses in psutil.net_if_addrs().items():
        for address in addresses:
            if address.family != socket.AF_INET or address.address != str(local_address):
                continue
            if not address.netmask:
                raise RuntimeError(f"Could not determine the subnet mask for {interface}")
            network = ipaddress.ip_interface(
                f"{address.address}/{address.netmask}"
            ).network
            if not any(network.subnet_of(private) for private in PRIVATE_NETWORKS):
                raise RuntimeError(
                    f"The active network {network} is not a private IPv4 network; "
                    "automatic discovery is limited to private local networks"
                )
            return LocalNetwork(interface, local_address, network)

    raise RuntimeError(
        f"Could not find active interface details for {local_address}"
    )


def scan_addresses(network, local_address, limit=MAX_SCAN_ADDRESSES):
    """Return local-subnet host addresses, capped to one small address block."""
    host_count = network.num_addresses - (2 if network.prefixlen < 31 else 0)
    if host_count > limit:
        block_start = (int(local_address) // limit) * limit
        start = max(block_start, int(network.network_address) + 1)
        end = min(
            block_start + limit - 1,
            int(network.broadcast_address) - 1,
        )
        addresses = [
            ipaddress.ip_address(value)
            for value in range(start, end + 1)
        ]
    else:
        addresses = list(network.hosts())
    return [address for address in addresses if address != local_address]


def ping_host(address, timeout=1.0):
    """Send one ICMP echo request and return its measured latency if reachable."""
    system = platform.system()
    command_timeout = max(1, math.ceil(timeout))
    if system == "Windows":
        command = [
            "ping",
            "-n",
            "1",
            "-w",
            str(int(command_timeout * 1000)),
            str(address),
        ]
    elif system == "Darwin":
        command = [
            "ping",
            "-n",
            "-c",
            "1",
            "-W",
            str(int(command_timeout * 1000)),
            str(address),
        ]
    else:
        command = ["ping", "-n", "-c", "1", "-W", str(command_timeout), str(address)]

    started_at = time.monotonic()
    try:
        result = subprocess.run(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=command_timeout + 1,
        )
    except subprocess.TimeoutExpired:
        return None
    if result.returncode != 0:
        return None
    return (time.monotonic() - started_at) * 1000


def read_neighbor_table(interface):
    """Read best-effort IPv4-to-MAC mappings from the local neighbor cache."""
    if platform.system() == "Linux" and shutil.which("ip"):
        commands = [["ip", "neigh", "show", "dev", interface]]
    elif shutil.which("arp"):
        commands = [["arp", "-a"]]
    else:
        return {}

    for command in commands:
        try:
            result = subprocess.run(
                command,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                check=False,
                timeout=2,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if result.returncode == 0:
            return parse_neighbor_output(result.stdout)
    return {}


def parse_neighbor_output(output):
    neighbors = {}
    for line in output.splitlines():
        address = re.search(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", line)
        mac = re.search(r"\b(?:[0-9a-fA-F]{2}[:-]){5}[0-9a-fA-F]{2}\b", line)
        if address and mac:
            try:
                normalized_address = str(ipaddress.IPv4Address(address.group()))
            except ipaddress.AddressValueError:
                continue
            neighbors[normalized_address] = mac.group().replace("-", ":").lower()
    return neighbors


def scan_network(local_network, timeout=1.0, workers=32):
    """Ping hosts on the detected private LAN and include known MAC addresses."""
    addresses = scan_addresses(local_network.network, local_network.address)
    with ThreadPoolExecutor(max_workers=workers) as executor:
        latencies = executor.map(
            lambda address: ping_host(address, timeout),
            addresses,
        )
        devices = [
            {"ip": str(address), "latency_ms": latency}
            for address, latency in zip(addresses, latencies)
            if latency is not None
        ]

    neighbors = read_neighbor_table(local_network.interface)
    for device in devices:
        device["mac"] = neighbors.get(device["ip"])
    return devices


class DeviceStore:
    def __init__(self, database_path):
        self.database_path = database_path
        self.connection = None

    def __enter__(self):
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.database_path)
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS devices (
                ip TEXT PRIMARY KEY,
                mac TEXT,
                reachable INTEGER NOT NULL,
                latency_ms REAL,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                checked_at TEXT NOT NULL
            )
            """
        )
        self.connection.commit()
        return self

    def save_scan(self, devices, checked_at):
        with self.connection:
            self.connection.execute(
                """
                UPDATE devices
                SET reachable = 0, latency_ms = NULL, checked_at = ?
                """,
                (checked_at,),
            )
            for device in devices:
                self.connection.execute(
                    """
                    INSERT INTO devices
                        (ip, mac, reachable, latency_ms, first_seen, last_seen, checked_at)
                    VALUES (?, ?, 1, ?, ?, ?, ?)
                    ON CONFLICT(ip) DO UPDATE SET
                        mac = COALESCE(excluded.mac, devices.mac),
                        reachable = 1,
                        latency_ms = excluded.latency_ms,
                        last_seen = excluded.last_seen,
                        checked_at = excluded.checked_at
                    """,
                    (
                        device["ip"],
                        device.get("mac"),
                        device["latency_ms"],
                        checked_at,
                        checked_at,
                        checked_at,
                    ),
                )

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


def run_monitor(interval=30, timeout=1.0, workers=32):
    if not shutil.which("ping"):
        raise RuntimeError("The system 'ping' command is required")
    local_network = detect_local_network()
    scan_count = len(scan_addresses(local_network.network, local_network.address))
    print(
        f"Monitoring {local_network.network} on {local_network.interface}; "
        f"checking at most {scan_count} other local addresses every {interval}s. "
        "Press Ctrl+C to stop.",
        flush=True,
    )

    database_path = os.environ.get("NETWORK_MONITOR_DATABASE", "network_monitor.db")
    with DeviceStore(database_path) as store:
        while True:
            checked_at = datetime.now(timezone.utc).isoformat()
            devices = scan_network(local_network, timeout=timeout, workers=workers)
            store.save_scan(devices, checked_at)
            print(f"\n{checked_at} — {len(devices)} reachable device(s)")
            for device in devices:
                mac = device["mac"] or "MAC unavailable"
                print(
                    f"  {device['ip']:<15} {mac:<17} "
                    f"{device['latency_ms']:.1f} ms"
                )
            if not devices:
                print("  No other devices responded to ping.")

            time.sleep(interval)
