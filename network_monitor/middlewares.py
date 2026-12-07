import time


class NetworkTimingMiddleware:
    def process_request(self, request, spider):
        request.meta.pop("network_monitor_response_time_ms", None)
        request.meta["_network_monitor_started_at"] = time.monotonic()

    def process_response(self, request, response, spider):
        request.meta["network_monitor_response_time_ms"] = self._elapsed(request)
        request.meta.pop("_network_monitor_started_at", None)
        return response

    def process_exception(self, request, exception, spider):
        request.meta["network_monitor_response_time_ms"] = self._elapsed(request)

    @staticmethod
    def _elapsed(request):
        started_at = request.meta.pop("_network_monitor_started_at", time.monotonic())
        return (time.monotonic() - started_at) * 1000
