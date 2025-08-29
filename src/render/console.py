"""src.render.console.py."""

import logging

from src.core.changelog import calc_full_task_time
from src.core.models import IssueData
from src.render.base import Renderer
from src.utils.time import format_timedelta

logger = logging.getLogger(__name__)
logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s")


class ConsoleRenderer(Renderer):
    """Console renderer."""

    def render(self, data: list[IssueData]) -> None:
        """Default render function."""
        for d in data:
            logger.info("Issue: %s", d.key)
            logger.info("Assigned person: %s", d.assignee)
            logger.info("Status flow")
            for status in d.status_history:
                logger.info(
                    "%s -> %s : %s",
                    status.from_status,
                    status.to_status,
                    format_timedelta(status.time_spent),
                )

            full_status_time = calc_full_task_time(d.status_history)

            total_seconds = int(full_status_time.total_seconds())
            days = total_seconds // 86400
            hours = (total_seconds % 86400) // 3600
            minutes = (total_seconds % 3600) // 60

            logger.info("Total cycle time: %s d %s h %s m", days, hours, minutes)
            logger.info("")
