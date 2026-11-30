from pathlib import Path

from pydantic import PositiveInt

from kop.main.config.base import BaseConfig


class MediaConfig(BaseConfig):
    root: Path = Path("var/media")
    max_upload_bytes: PositiveInt = 10 * 1024 * 1024
    max_image_pixels: PositiveInt = 50_000_000
