from abc import abstractmethod
from typing import Protocol


class Interactor[RequestData, ResponseData](Protocol):
    """Application entry point with a typed request and response."""

    @abstractmethod
    async def execute(self, request: RequestData) -> ResponseData:
        """Run the use case for the supplied request."""
