from pathlib import Path


class FileHeartbeat:
    def __init__(self, path: Path) -> None:
        self._path: Path = path
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def beat(self) -> None:
        self._path.touch()
