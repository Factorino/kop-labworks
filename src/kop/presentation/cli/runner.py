from __future__ import annotations

import asyncio
from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING, cast

from dishka.async_container import AsyncContainer
import typer

from kop.domain.errors.base import AppError
from kop.presentation.cli.commands.base import CliCommand


if TYPE_CHECKING:
    from collections.abc import Callable

    from dishka import AsyncContainer

    from kop.presentation.cli.commands.base import CliCommand
    from kop.presentation.cli.console import ConsoleWriter


type ContainerFactory = Callable[[], AsyncContainer]
type Renderer[Response] = Callable[[ConsoleWriter, Response], None]


class ExitCode(IntEnum):
    FAILURE = 1
    CONFIG = 2
    UNEXPECTED = 70
    INTERRUPTED = 130


class CliConfigurationError(Exception):
    """The operator command could not load its runtime settings."""


@dataclass(frozen=True, slots=True)
class CliState:
    open_container: ContainerFactory
    writer: ConsoleWriter


def run[Request, Response](
    ctx: typer.Context,
    command: type[CliCommand[Request, Response]],
    request: Request,
    render: Renderer[Response] | None = None,
) -> None:
    """Execute the command and write its result after resources have closed."""
    state: CliState = cast("CliState", ctx.obj)
    try:
        response: Response = asyncio.run(_execute(state, command, request))
    except KeyboardInterrupt as error:
        state.writer.failure("Interrupted")
        raise typer.Exit(ExitCode.INTERRUPTED) from error
    except CliConfigurationError as error:
        state.writer.failure(str(error))
        raise typer.Exit(ExitCode.CONFIG) from error
    except AppError as error:
        state.writer.failure(str(error))
        raise typer.Exit(ExitCode.FAILURE) from error
    except ValueError as error:
        state.writer.failure(str(error))
        raise typer.Exit(ExitCode.CONFIG) from error
    except Exception as error:
        state.writer.failure(f"Unexpected failure ({type(error).__name__})")
        raise typer.Exit(ExitCode.UNEXPECTED) from error

    if render is not None:
        render(state.writer, response)


async def _execute[Request, Response](
    state: CliState,
    command: type[CliCommand[Request, Response]],
    request: Request,
) -> Response:
    container: AsyncContainer = state.open_container()
    try:
        async with container() as scope:
            resolved: CliCommand[Request, Response] = await scope.get(command)
            return await resolved.execute(request)
    finally:
        await container.close()
