# Python Network Monitor

A Scrapy-based HTTP monitor that checks configured network endpoints, records
their response status and response time, and stores each check in a local
SQLite database.

## Setup

Use Python 3.10 or newer and install the project dependency:

```shell
python -m pip install -r requirements.txt
```

## Run a check

Pass one or more comma-separated HTTP(S) endpoints you are authorized to
monitor:

```shell
scrapy crawl network -a urls=https://example.com,https://www.python.org
```

Every response, including HTTP error responses, and every failed request is
stored in the `network_checks` table. By default, the database is
`network_monitor.db` in the current directory. Set
`NETWORK_MONITOR_DATABASE=/path/to/checks.db` to choose another location.

Each row contains the checked URL and host, HTTP status code (empty for
connection failures), response time in milliseconds, UTC check time, and
error detail when a request fails.

## Tests

Run the focused SQLite persistence tests with:

```shell
python -m unittest discover -s tests
```
