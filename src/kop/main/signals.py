import asyncio
from collections.abc import Generator
from contextlib import contextmanager
import signal


@contextmanager
def stop_on_signals() -> Generator[asyncio.Event]:
    """Set the process stop event on SIGINT or SIGTERM."""
    stop: asyncio.Event = asyncio.Event()
    loop: asyncio.AbstractEventLoop = asyncio.get_running_loop()
    registered: list[signal.Signals] = []

    try:
        for signum in (signal.SIGINT, signal.SIGTERM):
            try:
                loop.add_signal_handler(signum, stop.set)
            except NotImplementedError:
                break
            registered.append(signum)
        yield stop
    finally:
        for signum in registered:
            loop.remove_signal_handler(signum)
