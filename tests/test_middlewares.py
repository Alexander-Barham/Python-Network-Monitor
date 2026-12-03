import time
import unittest
from types import SimpleNamespace

from network_monitor.middlewares import NetworkTimingMiddleware


class NetworkTimingMiddlewareTests(unittest.TestCase):
    def test_records_response_time_for_response_and_exception(self):
        middleware = NetworkTimingMiddleware()
        request = SimpleNamespace(meta={})
        middleware.process_request(request, None)
        response = SimpleNamespace(meta=request.meta)
        self.assertIs(middleware.process_response(request, response, None), response)
        self.assertGreaterEqual(response.meta["network_monitor_response_time_ms"], 0)

        middleware.process_request(request, None)
        time.sleep(0.001)
        middleware.process_exception(request, RuntimeError("offline"), None)
        self.assertGreater(request.meta["network_monitor_response_time_ms"], 0)


if __name__ == "__main__":
    unittest.main()
