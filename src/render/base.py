"""src.render.base.py."""

from abc import ABC, abstractmethod

from src.core.model import IssueData


class Renderer(ABC):
    """Render class, inherit from this one, if u want to add new renderer."""

    @abstractmethod
    def render(self, issues: list[IssueData]) -> None:
        """Default render function."""
