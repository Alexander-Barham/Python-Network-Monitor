from datetime import datetime, timezone
from urllib.parse import urlsplit

import scrapy
from scrapy import Request


class NetworkSpider(scrapy.Spider):
    name = "network"

    def __init__(self, urls=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if not urls:
            raise ValueError(
                "Provide one or more comma-separated HTTP(S) URLs with -a urls=..."
            )

        self.urls = [url.strip() for url in urls.split(",") if url.strip()]
        if not self.urls:
            raise ValueError("At least one URL is required")
        for url in self.urls:
            if urlsplit(url).scheme not in {"http", "https"} or not urlsplit(url).hostname:
                raise ValueError(f"Expected an absolute HTTP(S) URL, got: {url}")

    async def start(self):
        for url in self.urls:
            yield Request(
                url,
                callback=self.parse,
                errback=self.handle_error,
                meta={"handle_httpstatus_all": True},
            )

    def parse(self, response):
        yield self._result(
            response.url,
            response.status,
            response.meta["network_monitor_response_time_ms"],
        )

    def handle_error(self, failure):
        request = failure.request
        yield self._result(
            request.url,
            None,
            request.meta.get("network_monitor_response_time_ms", 0.0),
            error=failure.getErrorMessage(),
        )

    @staticmethod
    def _result(url, status_code, response_time_ms, error=None):
        return {
            "url": url,
            "host": urlsplit(url).hostname,
            "status_code": status_code,
            "response_time_ms": response_time_ms,
            "checked_at": datetime.now(timezone.utc).isoformat(),
            "error": error,
        }
