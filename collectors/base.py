from abc import ABC, abstractmethod

from models import CollectionResult


class CollectorParseError(RuntimeError):
    """Raised when a source response is present but does not match its parser contract."""

    def __init__(self, message: str) -> None:
        super().__init__(f"parser_error: {message}")


class BaseCollector(ABC):
    @abstractmethod
    def collect(
        self,
        *,
        platform: str,
        country: str,
        city: str,
        restaurant: str,
        location: str,
        url: str,
        items: list[str],
    ) -> CollectionResult:
        """Collect competitor intelligence for one restaurant."""
