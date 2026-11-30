import argparse
import asyncio

from kop.main.config.config import Config
from kop.main.logging import configure_logging
from kop.main.relay.service import run_relay
from kop.main.signals import stop_on_signals


def main() -> None:
    """Move ready outbox tasks to RabbitMQ and reap expired delivery leases."""
    argparse.ArgumentParser(description=main.__doc__).parse_args()
    config: Config = Config.load()
    configure_logging(config.logging, config.service)
    asyncio.run(_run(config))


async def _run(config: Config) -> None:
    with stop_on_signals() as stop:
        await run_relay(config, stop)
