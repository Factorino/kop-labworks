# --- UNIT: Backend logging configuration ------------------------------------

from __future__ import annotations

import json
import subprocess
import sys
from typing import TYPE_CHECKING, Any, Final


if TYPE_CHECKING:
    from pathlib import Path


_EMIT_LOGS: Final[str] = """
import logging
from pathlib import Path
import sys

from sqlalchemy import create_engine, text
import structlog

from kop.main.config.logging import LoggingConfig
from kop.main.config.service import Environment, ServiceConfig
from kop.main.logging import configure_logging

file_path = Path(sys.argv[2]) if len(sys.argv) > 2 else None
configure_logging(
    LoggingConfig(level="DEBUG", json_format=sys.argv[1] == "json", file_path=file_path),
    ServiceConfig(name="blog-preview", version="1.2.3", environment=Environment.TESTING),
)
logging.getLogger("httpx").info("suppressed HTTP request")
with structlog.contextvars.bound_contextvars(trace_id="request-id"):
    structlog.stdlib.get_logger("kop").info("processed %s", "post", count=1)
    try:
        local_value = "private-local-value"
        raise ValueError("invalid post")
    except ValueError:
        logging.getLogger("uvicorn.error").exception("standard failure")

if file_path is not None:
    engine = create_engine("sqlite://", echo=True, hide_parameters=True)
    with engine.connect() as connection:
        connection.execute(text("SELECT :value"), {"value": "private-sql-value"})
    engine.dispose()
"""


# UNIT-116
def test_json_logging_combines_structured_and_standard_records() -> None:
    result: subprocess.CompletedProcess[str] = subprocess.run(  # noqa: S603 — Run a fixed test program with the active Python.
        [sys.executable, "-c", _EMIT_LOGS, "json"],
        capture_output=True,
        check=True,
        text=True,
    )

    structured: dict[str, Any]
    standard: dict[str, Any]
    structured, standard = (json.loads(line) for line in result.stderr.splitlines())

    assert (structured["event"], structured["logger"], structured["level"]) == (
        "processed post",
        "kop",
        "info",
    )
    assert structured["count"] == 1
    assert (standard["event"], standard["logger"], standard["level"]) == (
        "standard failure",
        "uvicorn.error",
        "error",
    )
    assert structured["trace_id"] == standard["trace_id"] == "request-id"
    assert structured["timestamp"]
    assert standard["timestamp"]

    for record in (structured, standard):
        assert record["service"] == "blog-preview"
        assert record["environment"] == "testing"
        assert record["version"] == "1.2.3"

    assert standard["exception"][0]["exc_type"] == "ValueError"
    assert "private-local-value" not in result.stderr
    assert result.stdout == ""


# UNIT-117
def test_console_logging_and_optional_file_with_sql_echo(tmp_path: Path) -> None:
    log_path: Path = tmp_path / "logs" / "backend.jsonl"
    result: subprocess.CompletedProcess[str] = subprocess.run(  # noqa: S603 — Run a fixed test program with the active Python.
        [sys.executable, "-c", _EMIT_LOGS, "console", str(log_path)],
        capture_output=True,
        check=True,
        text=True,
    )

    assert "processed post" in result.stderr
    assert "standard failure" in result.stderr
    assert "ValueError: invalid post" in result.stderr
    assert "suppressed HTTP request" not in result.stderr
    assert "private-local-value" not in result.stderr
    assert result.stdout == ""

    log_content: str = log_path.read_text(encoding="utf-8")
    records: list[dict[str, Any]] = [json.loads(line) for line in log_content.splitlines()]
    assert [record["event"] for record in records[:2]] == ["processed post", "standard failure"]

    statements: list[str] = [
        record["event"] for record in records if record["logger"].startswith("sqlalchemy")
    ]
    assert "SELECT ?" in statements
    assert "private-sql-value" not in log_content
