# --- Backend metrics collector -----------------------------------------------
#
# Collects quality and Git metrics from the current checkout after pytest.
#
# Related files
#   - reports/junit.xml and reports/coverage.xml come from `just test-report`.
#   - .github/workflows/metrics.yml adds CI context for named snapshots.
#
# Recipes
#   `just metrics` refreshes reports. `just metrics-report` reuses them.

"""Collect backend quality metrics for the current revision after a test run."""

import argparse
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import re
import subprocess
from xml.etree import ElementTree as ET


# --- Report paths ------------------------------------------------------------


REPORTS = Path("reports")
SNAPSHOTS = Path("docs/metrics")


# --- Command line ------------------------------------------------------------


def main() -> None:
    """Write the metrics gathered from local tools, test reports and Git."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("label", nargs="?", help="Release or stage name for docs/metrics")
    parser.add_argument("--previous", help="Baseline revision for Git statistics")
    args = parser.parse_args()
    label: str | None = args.label
    if label and not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._-]*", label):
        parser.error("the label must contain only letters, numbers, dots, underscores or hyphens")

    revision = _run("git", "rev-parse", "HEAD").strip()
    previous = _previous_revision(args.previous, revision)
    metrics = _collect(revision, previous)
    output = json.dumps(metrics, indent=2) + "\n"
    (REPORTS / "metrics.json").write_text(output, encoding="utf-8")
    if label:
        SNAPSHOTS.mkdir(parents=True, exist_ok=True)
        (SNAPSHOTS / f"{label}.json").write_text(output, encoding="utf-8")
        _write_summary()


# --- Quality and test metrics ------------------------------------------------


def _collect(revision: str, previous: str | None) -> dict[str, object]:
    coverage = ET.parse(REPORTS / "coverage.xml").getroot()
    suite = ET.parse(REPORTS / "junit.xml").find("testsuite")
    if suite is None:
        msg = "Expected a pytest testsuite in reports/junit.xml"
        raise ValueError(msg)

    tests = int(suite.attrib["tests"])
    failures = int(suite.attrib["failures"])
    errors = int(suite.attrib["errors"])
    skipped = int(suite.attrib["skipped"])
    findings: list[dict[str, str]] = json.loads(
        _run("ruff", "check", "--exit-zero", "--output-format=json", ".")
    )
    by_rule = Counter(item["code"] for item in findings)
    complexity: dict[str, list[dict[str, str | int]]] = json.loads(
        _run("radon", "cc", "--json", "src")
    )
    scores = [
        int(block["complexity"])
        for blocks in complexity.values()
        for block in blocks
        if block["type"] in {"function", "method"}
    ]
    return {
        "revision": revision,
        "previous": previous,
        "lint_findings": len(findings),
        "lint_by_rule": dict(sorted(by_rule.items())),
        "cyclomatic_complexity": {
            "functions_and_methods": len(scores),
            "mean": round(sum(scores) / len(scores), 2) if scores else None,
            "max": max(scores, default=None),
        },
        "coverage": {
            "line_percent": round(float(coverage.attrib["line-rate"]) * 100, 2),
            "branch_percent": (
                round(float(coverage.attrib["branch-rate"]) * 100, 2)
                if int(coverage.attrib["branches-valid"])
                else None
            ),
        },
        "tests": {
            "passed": tests - failures - errors - skipped,
            "failed": failures,
            "errors": errors,
            "skipped": skipped,
            "duration_seconds": float(suite.attrib["time"]),
        },
        "commits": _commit_metrics(revision, previous),
        "size": _size_metrics(),
        "pipeline": _pipeline_metrics(revision),
    }


# --- Git history and source size ---------------------------------------------


def _previous_revision(previous: str | None, revision: str) -> str | None:
    if previous:
        target = _run("git", "rev-parse", "--verify", "--end-of-options", f"{previous}^{{commit}}")
        return target.strip()
    tags = _run("git", "tag", "--merged", revision, "--sort=-v:refname", "--list", "backend-v*")
    for tag in tags.splitlines():
        target = _run("git", "rev-list", "-1", tag).strip()
        if target != revision:
            return target
    return None


def _commit_metrics(revision: str, previous: str | None) -> dict[str, int | float | None]:
    revision_range = f"{previous}..{revision}" if previous else revision
    dates = _run("git", "log", "--no-merges", "--format=%aI", revision_range).splitlines()
    weeks = {datetime.fromisoformat(date).isocalendar()[:2] for date in dates}
    changes = _run("git", "log", "--no-merges", "--format=", "--numstat", revision_range)
    insertions = deletions = 0
    for row in changes.splitlines():
        columns = row.split("\t", 2)
        if len(columns) == 3 and columns[0].isdigit() and columns[1].isdigit():
            insertions += int(columns[0])
            deletions += int(columns[1])
    return {
        "count": len(dates),
        "per_active_week": round(len(dates) / len(weeks), 2) if weeks else None,
        "insertions": insertions,
        "deletions": deletions,
        "average_size": round((insertions + deletions) / len(dates), 2) if dates else None,
    }


def _size_metrics() -> dict[str, int]:
    paths = _run("git", "ls-files", "-z").split("\0")
    files = lines = python_files = python_lines = 0
    comments = suppressions = 0
    for name in paths:
        path = Path(name)
        if name in {"uv.lock", "package-lock.json"} or not path.is_file():
            continue
        try:
            all_lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        files += 1
        lines += len(all_lines)
        if path.suffix == ".py":
            python_files += 1
            python_lines += len(all_lines)
            comments += sum(line.lstrip().startswith("#") for line in all_lines)
            suppressions += sum("# noqa" in line or "# type: ignore" in line for line in all_lines)
    return {
        "text_files": files,
        "text_lines": lines,
        "python_files": python_files,
        "python_lines": python_lines,
        "python_comment_lines": comments,
        "python_suppressions": suppressions,
    }


# --- CI metrics --------------------------------------------------------------


def _pipeline_metrics(revision: str) -> dict[str, int | float | None] | None:
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    if not os.environ.get("GH_TOKEN") or not re.fullmatch(r"[\w.-]+/[\w.-]+", repository):
        return None
    cutoff = _run("git", "show", "-s", "--format=%cI", revision).strip()
    try:
        response = _run(
            "gh",
            "api",
            f"repos/{repository}/actions/workflows/backend.yml/runs",
            "--method",
            "GET",
            "--paginate",
            "--slurp",
            "-f",
            "status=completed",
            "-f",
            f"created=<={cutoff}",
            "-F",
            "per_page=100",
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    pages: list[dict[str, list[dict[str, str]]]] = json.loads(response)
    runs = [run for page in pages for run in page["workflow_runs"]]
    finished = [run for run in runs if run["conclusion"] in {"success", "failure"}]
    passed = sum(run["conclusion"] == "success" for run in finished)
    durations = [
        (
            datetime.fromisoformat(run["updated_at"])
            - datetime.fromisoformat(run["run_started_at"])
        ).total_seconds()
        for run in finished
    ]
    return {
        "runs": len(runs),
        "success_percent": round(100 * passed / len(finished), 2) if finished else None,
        "mean_duration_seconds": round(sum(durations) / len(durations), 2) if durations else None,
    }


# --- Snapshot index ----------------------------------------------------------


def _write_summary() -> None:
    rows = [
        "# Метрики backend\n",
        "| Этап или релиз | Ревизия | Замечания | Покрытие строк, % | Тесты | Строки Python |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for file in sorted(SNAPSHOTS.glob("*.json")):
        data = json.loads(file.read_text(encoding="utf-8"))
        rows.append(
            f"| [{file.stem}]({file.name}) | `{data['revision'][:12]}` | "
            f"{data['lint_findings']} | {data['coverage']['line_percent']} | "
            f"{data['tests']['passed']} | {data['size']['python_lines']} |"
        )
    (SNAPSHOTS / "README.md").write_text("\n".join(rows) + "\n", encoding="utf-8")


def _run(*command: str) -> str:
    return subprocess.check_output(command, encoding="utf-8")


# --- Entry point -------------------------------------------------------------


if __name__ == "__main__":
    main()
