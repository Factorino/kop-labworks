from functools import partial
from typing import TYPE_CHECKING, Annotated

import typer

from kop.application.commands.system.bootstrap_admin import (
    BootstrapAdmin,
    BootstrapAdminRequest,
    BootstrapAdminResponse,
)
from kop.application.commands.system.set_password import SetPassword, SetPasswordRequest
from kop.presentation.cli.commands.database import (
    CreateRevision,
    CreateRevisionRequest,
    DowngradeDatabase,
    ShowCurrentRevision,
    UpgradeDatabase,
)
from kop.presentation.cli.console import ConsoleWriter
from kop.presentation.cli.runner import CliState, run


if TYPE_CHECKING:
    from collections.abc import Callable

    from dishka import AsyncContainer


type ConfiguredContainerFactory = Callable[[str | None], AsyncContainer]

Username = Annotated[str, typer.Option(prompt=True, help="Account name.")]
Password = Annotated[
    str,
    typer.Option(prompt=True, hide_input=True, confirmation_prompt=True, help="New password."),
]

db_app = typer.Typer(help="Database schema migrations.", no_args_is_help=True)
users_app = typer.Typer(help="Staff accounts.", no_args_is_help=True)


def create_app(open_container: ConfiguredContainerFactory) -> typer.Typer:
    """Create the command tree with the composition root's container factory."""
    app = typer.Typer(
        help="Operator commands for the blog aggregator.",
        invoke_without_command=True,
        add_completion=False,
        pretty_exceptions_enable=False,
    )
    app.add_typer(db_app, name="db")
    app.add_typer(users_app, name="users")

    @app.callback()
    def configure(
        ctx: typer.Context,
        config_path: Annotated[
            str | None,
            typer.Option("--config", help="Settings file. Defaults to CONFIG_FILE or local TOML."),
        ] = None,
    ) -> None:
        writer = ConsoleWriter()
        if ctx.invoked_subcommand is None:
            typer.echo(ctx.get_help())
            return
        ctx.obj = CliState(open_container=partial(open_container, config_path), writer=writer)

    return app


@db_app.command("upgrade")
def db_upgrade(
    ctx: typer.Context,
    revision: Annotated[str, typer.Argument(help="Target revision.")] = "head",
) -> None:
    """Apply database migrations up to the target revision."""
    run(ctx, UpgradeDatabase, revision)


@db_app.command("downgrade")
def db_downgrade(
    ctx: typer.Context,
    revision: Annotated[str, typer.Argument(help="Target revision, e.g. base or -- -1.")],
) -> None:
    """Revert database migrations down to the target revision."""
    run(ctx, DowngradeDatabase, revision)


@db_app.command("revision")
def db_revision(
    ctx: typer.Context,
    message: Annotated[str, typer.Option("--message", "-m", help="Revision description.")],
    *,
    empty: Annotated[bool, typer.Option("--empty", help="Skip schema comparison.")] = False,
) -> None:
    """Create a schema revision file."""
    request = CreateRevisionRequest(message=message, autogenerate=not empty)
    run(ctx, CreateRevision, request)


@db_app.command("current")
def db_current(ctx: typer.Context) -> None:
    """Print the current database revision."""
    run(ctx, ShowCurrentRevision, None, _render_current)


@users_app.command("create-admin")
def users_create_admin(ctx: typer.Context, username: Username, password: Password) -> None:
    """Create an administrator account."""
    request = BootstrapAdminRequest(username=username, password=password)
    run(ctx, BootstrapAdmin, request, _render_admin)


@users_app.command("set-password")
def users_set_password(
    ctx: typer.Context,
    username: Username,
    password: Password,
    *,
    unblock: Annotated[bool, typer.Option("--unblock", help="Also unblock the account.")] = False,
) -> None:
    """Replace an account's password and end all of its sessions."""
    request = SetPasswordRequest(username=username, password=password, unblock=unblock)
    run(ctx, SetPassword, request, partial(_render_password_set, username))


def _render_current(writer: ConsoleWriter, revision: str | None) -> None:
    writer.result(revision or "base")


def _render_admin(writer: ConsoleWriter, response: BootstrapAdminResponse) -> None:
    writer.result(f"created administrator {response.user.username} ({response.user.id})")


def _render_password_set(username: str, writer: ConsoleWriter, _: None) -> None:
    writer.result(f"password set for {username}; its sessions were ended")
