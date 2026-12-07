import sqlite3
import tempfile
import unittest
from pathlib import Path

from network_monitor.pipelines import SQLitePipeline


class SQLitePipelineTests(unittest.TestCase):
    def test_persists_successful_and_failed_checks(self):
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "monitor" / "checks.db"
            pipeline = SQLitePipeline(str(database))
            pipeline.open_spider(None)
            successful_check = {
                "url": "https://example.com",
                "host": "example.com",
                "status_code": 200,
                "response_time_ms": 14.5,
                "checked_at": "2026-12-03T07:00:00+00:00",
                "error": None,
            }
            failed_check = {
                "url": "http://offline.example",
                "host": "offline.example",
                "status_code": None,
                "response_time_ms": 1000.0,
                "checked_at": "2026-12-03T07:00:01+00:00",
                "error": "connection refused",
            }

            self.assertEqual(pipeline.process_item(successful_check, None), successful_check)
            pipeline.process_item(failed_check, None)
            pipeline.close_spider(None)

            with sqlite3.connect(database) as connection:
                rows = connection.execute(
                    """
                    SELECT url, host, status_code, response_time_ms, error
                    FROM network_checks ORDER BY id
                    """
                ).fetchall()

        self.assertEqual(rows[0], ("https://example.com", "example.com", 200, 14.5, None))
        self.assertEqual(
            rows[1],
            ("http://offline.example", "offline.example", None, 1000.0, "connection refused"),
        )


if __name__ == "__main__":
    unittest.main()
