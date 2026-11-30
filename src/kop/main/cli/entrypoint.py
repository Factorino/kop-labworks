from typer import Typer

from kop.main.cli.container import create_cli_container
from kop.presentation.cli.app import create_app


app: Typer = create_app(create_cli_container)


def main() -> None:
    app()
