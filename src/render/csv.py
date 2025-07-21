"""src.render.csv.py."""

import csv
import io
from datetime import timedelta

from src.core.models import IssueData
from src.render.base import Renderer


class CSVRenderer(Renderer):
    """CSV renderer."""

    def render(self, data: list[IssueData]) -> None:
        """Abstract method."""

    @staticmethod
    def render_to_string(data: list[IssueData]) -> str:
        """Default render function."""
        output = io.StringIO()

        writer = csv.writer(output, delimiter=";")

        writer.writerow(["Issue Key", "Summary", "Assignee", "Status transitions and times", "Full time spent"])

        for task in data:
            full_status_time = timedelta(0)
            key = task.key
            summary = task.summary
            assignee = task.assignee

            status_transitions = []

            for status in task.status_history:
                transition = f"{status.from_status} -> {status.to_status}"
                time = status.time_spent
                full_status_time += time
                status_transitions.append(f"{transition} : {time}")

            total_seconds = int(full_status_time.total_seconds())
            days = total_seconds // 86400
            hours = (total_seconds % 86400) // 3600
            minutes = (total_seconds % 3600) // 60
            full_time_str = f"{days} days {hours} hours {minutes} minutes"

            writer.writerow([key, summary, assignee, " | ".join(status_transitions), full_time_str])

        return output.getvalue()
