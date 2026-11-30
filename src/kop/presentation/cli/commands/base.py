from abc import abstractmethod
from typing import Protocol


class CliCommand[RequestData, ResponseData](Protocol):
    """Execute one typed command independently of the command-line parser."""

    @abstractmethod
    async def execute(self, request: RequestData) -> ResponseData:
        """Run the command with the supplied input."""
