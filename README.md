# Python Network Monitor

A Python network monitor that can continuously discover devices on the
connected private IPv4 network and also check configured HTTP(S) endpoints.
Results are stored in a local SQLite database.

## Setup

Use Python 3.10 or newer and install the project dependency:

```shell
python -m pip install -r requirements.txt
```

## Automatically find and ping local devices

Start continuous discovery without entering any IP addresses:

```shell
python -m network_monitor
```

The monitor detects the system's default-route interface, checks at most 256
addresses in its directly connected private IPv4 subnet, and sends one ping to
each address every 30 seconds. It prints reachable device IP addresses,
response times, and MAC addresses when the operating system's neighbor table
provides them. Stop it with `Ctrl+C`.

Adjust the scan interval, ping timeout, and concurrency if needed:

```shell
python -m network_monitor --interval 60 --timeout 1 --workers 32
```

Discovery is limited to the active private LAN; it does not scan public or
routed networks. Devices may not respond when client isolation, firewalls, or
sleep settings block ping. MAC addresses are best-effort and may be unavailable.
The `devices` SQLite table tracks current reachability and first/last-seen times.

## Check HTTP endpoints

The optional Scrapy spider checks one or more explicitly provided HTTP(S)
endpoints:

```shell
scrapy crawl network -a urls=https://example.com,https://www.python.org
```

Every response, including HTTP error responses, and every failed request is
stored in the `network_checks` table.

Each row contains the checked URL and host, HTTP status code (empty for
connection failures), response time in milliseconds, UTC check time, and
error detail when a request fails.

By default, both monitors use `network_monitor.db` in the current directory.
Set `NETWORK_MONITOR_DATABASE=/path/to/checks.db` to choose another location.

## Tests

Run the focused SQLite persistence tests with:

```shell
python -m unittest discover -s tests
```
