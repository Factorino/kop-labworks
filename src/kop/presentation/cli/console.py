from rich.console import Console


class ConsoleWriter:
    """Write command results to stdout and errors to stderr."""

    def __init__(self) -> None:
        self._out = Console(highlight=False)
        self._err = Console(stderr=True, highlight=False)

    def result(self, message: str) -> None:
        """Print one plain-text command result."""
        self._out.print(message, markup=False, emoji=False, soft_wrap=True)

    def failure(self, message: str) -> None:
        """Display an error without interpreting it as markup."""
        self._err.print(f"error: {message}", style="red", markup=False, emoji=False)
