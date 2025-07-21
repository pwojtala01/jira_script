"""src.render.graph.py."""

import zipfile
from io import BytesIO

from graphviz import Digraph

from src.core.models import IssueData
from src.render.base import Renderer
from src.utils.time import format_timedelta


class GraphRenderer(Renderer):
    """Graph renderer."""

    def render(self, data: list[IssueData]) -> None:
        """Abstract method."""

    @staticmethod
    def render_single_graph(issue_data: IssueData) -> BytesIO:
        """Generating graph for issue."""
        dot = Digraph(comment=f"Status flow for {issue_data.key}")
        dot.attr(rankdir="LR")

        for status in issue_data.status_history:
            from_status = status.from_status
            to_status = status.to_status
            time_spent = status.time_spent
            dot.edge(from_status, to_status, label=format_timedelta(time_spent))

        # render to bytes
        output = dot.pipe(format="png")  # returns bytes
        buffer = BytesIO(output)
        buffer.seek(0)
        return buffer

    @staticmethod
    def render_many_graphs(issues: list[IssueData]) -> BytesIO:
        """Generating graphs for issues."""
        zip_buffer = BytesIO()

        with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zip_file:
            for issue in issues:
                dot = Digraph(comment=f"Status flow for {issue.key}")
                dot.attr(rankdir="LR")

                for status in issue.status_history:
                    dot.edge(status.from_status, status.to_status, label=format_timedelta(status.time_spent))

                image_bytes = dot.pipe(format="png")

                zip_file.writestr(f"{issue.key}.png", image_bytes)

        zip_buffer.seek(0)
        return zip_buffer
