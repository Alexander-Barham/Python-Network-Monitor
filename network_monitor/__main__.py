import argparse

from network_monitor.lan import run_monitor


def main():
    parser = argparse.ArgumentParser(
        description="Continuously discover and ping devices on the current private LAN."
    )
    parser.add_argument(
        "--interval",
        type=float,
        default=30,
        help="seconds between scans (default: 30; minimum: 5)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=1.0,
        help="seconds to wait for each ping (default: 1)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=32,
        help="maximum concurrent pings (default: 32; maximum: 32)",
    )
    arguments = parser.parse_args()
    if arguments.interval < 5:
        parser.error("--interval must be at least 5 seconds")
    if not 0 < arguments.timeout <= 5:
        parser.error("--timeout must be greater than 0 and no more than 5 seconds")
    if not 1 <= arguments.workers <= 32:
        parser.error("--workers must be between 1 and 32")
    try:
        run_monitor(
            interval=arguments.interval,
            timeout=arguments.timeout,
            workers=arguments.workers,
        )
    except RuntimeError as error:
        parser.exit(1, f"network-monitor: {error}\n")


if __name__ == "__main__":
    main()
