import argparse
import asyncio

from kop.application.interfaces.messaging.outbox import RoutingKey
from kop.main.channels import CHANNEL_TYPES
from kop.main.config.config import Config
from kop.main.logging import configure_logging
from kop.main.signals import stop_on_signals
from kop.main.worker.service import run_worker


def main() -> None:
    """Deliver posts for one supported channel type."""
    parser: argparse.ArgumentParser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--channel", choices=CHANNEL_TYPES, required=True)
    args: argparse.Namespace = parser.parse_args()
    config: Config = Config.load()
    configure_logging(config.logging, config.service)
    asyncio.run(_run(config, RoutingKey(args.channel)))


async def _run(config: Config, routing_key: RoutingKey) -> None:
    with stop_on_signals() as stop:
        await run_worker(config, routing_key, stop)
