"""src.render.graph.py."""

from pathlib import Path

from graphviz import Digraph

from src.core.model import IssueData
from src.render.base import Renderer
from src.utils.time import format_timedelta


class GraphRenderer(Renderer):
    """Graph renderer."""

    def render(self, data: list[IssueData], output_dir: str = "status_graphs") -> None:
        """Default render function."""
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        for issue_data in data:
            issue_key = issue_data.key
            dot = Digraph(comment=f"Status flow for {issue_key}")
            dot.attr(rankdir="LR")

            for status in issue_data.status_history:
                from_status = status.from_status
                to_status = status.to_status
                time_spent = status.time_spent
                dot.edge(from_status, to_status, label=format_timedelta(time_spent))

            filename = Path(output_dir) / f"{issue_key}_status_flow"
            dot.render(filename, format="png", cleanup=True)
