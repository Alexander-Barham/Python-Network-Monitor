import os


BOT_NAME = "network_monitor"
SPIDER_MODULES = ["network_monitor.spiders"]
NEWSPIDER_MODULE = "network_monitor.spiders"
ROBOTSTXT_OBEY = False

ITEM_PIPELINES = {
    "network_monitor.pipelines.SQLitePipeline": 300,
}

DOWNLOADER_MIDDLEWARES = {
    "network_monitor.middlewares.NetworkTimingMiddleware": 1000,
}

DATABASE_PATH = os.environ.get("NETWORK_MONITOR_DATABASE", "network_monitor.db")
