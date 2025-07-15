"""src.render.console.py."""

import logging
from datetime import timedelta

from src.core.model import IssueData
from src.render.base import Renderer
from src.utils.time import format_timedelta

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


class ConsoleRenderer(Renderer):
    """Console renderer."""

    def render(self, data: list[IssueData]) -> None:
        """Default render function."""
        for d in data:
            full_status_time = timedelta(0)
            logger.info("Zgłoszenie: %s", d.key)
            logger.info("Osoba przypisana: %s", d.assignee)
            logger.info("Przepływ statusów")
            for status in d.status_history:
                logger.info(
                    "%s -> %s : %s",
                    status.from_status,
                    status.to_status,
                    format_timedelta(status.time_spent),
                )
                full_status_time += status.time_spent

            total_seconds = int(full_status_time.total_seconds())
            days = total_seconds // 86400
            hours = (total_seconds % 86400) // 3600
            minutes = (total_seconds % 3600) // 60

            logger.info("Całkowity czas cyklu: %s d %s h %s m", days, hours, minutes)
            logger.info("")
