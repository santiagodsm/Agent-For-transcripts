import logging


class NoTreeFilter(logging.Filter):
    """Suppresses GET /tree access log entries to reduce terminal noise."""

    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        return "GET /tree" not in msg
