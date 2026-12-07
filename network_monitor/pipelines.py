import sqlite3
from pathlib import Path


class SQLitePipeline:
    def __init__(self, database_path):
        self.database_path = database_path
        self.connection = None

    @classmethod
    def from_crawler(cls, crawler):
        return cls(crawler.settings.get("DATABASE_PATH", "network_monitor.db"))

    def open_spider(self, spider):
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        self.connection = sqlite3.connect(self.database_path)
        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS network_checks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                url TEXT NOT NULL,
                host TEXT NOT NULL,
                status_code INTEGER,
                response_time_ms REAL NOT NULL,
                checked_at TEXT NOT NULL,
                error TEXT
            )
            """
        )
        self.connection.commit()

    def process_item(self, item, spider):
        self.connection.execute(
            """
            INSERT INTO network_checks
                (url, host, status_code, response_time_ms, checked_at, error)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                item["url"],
                item["host"],
                item.get("status_code"),
                item["response_time_ms"],
                item["checked_at"],
                item.get("error"),
            ),
        )
        self.connection.commit()
        return item

    def close_spider(self, spider):
        if self.connection is not None:
            self.connection.close()
