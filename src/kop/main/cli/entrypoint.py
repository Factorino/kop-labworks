from kop.main.cli.container import create_cli_container
from kop.presentation.cli.app import create_app


app = create_app(create_cli_container)


def main() -> None:
    """Run the installed operator CLI."""
    app()
