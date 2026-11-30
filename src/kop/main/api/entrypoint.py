import uvicorn

from kop.main.config import Config
from kop.main.logging import configure_logging


def main() -> None:
    """Serve the HTTP API using the configured bind address."""
    configure_logging()
    config = Config.load()
    uvicorn.run(
        "kop.main.api.app:app_factory",
        factory=True,
        host=config.server.host,
        port=config.server.port,
        access_log=False,
    )
