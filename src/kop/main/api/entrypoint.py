from typing import Final

import uvicorn

from kop.main.config.config import Config
from kop.main.logging import build_log_config


_APP_FACTORY: Final[str] = "kop.main.api.app:app_factory"


def main() -> None:
    config: Config = Config.load()
    uvicorn.run(
        _APP_FACTORY,
        factory=True,
        host=config.server.host,
        port=config.server.port,
        workers=config.server.workers,
        reload=config.server.reload,
        log_config=build_log_config(config.logging, config.service),
        access_log=False,
    )
