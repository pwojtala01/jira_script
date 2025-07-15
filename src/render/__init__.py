"""src.render.__init__.py."""

from src.render.base import Renderer
from src.render.console import ConsoleRenderer
from src.render.csv import CSVRenderer
from src.render.graph import GraphRenderer


def get_renderer(output_type: str) -> Renderer:
    """Get renderer type."""
    match output_type:
        case "console":
            return ConsoleRenderer()
        case "csv":
            return CSVRenderer()
        case "graph":
            return GraphRenderer()
        case _:
            v_err = f"Unsupported output type: {output_type}"
            raise ValueError(v_err)
