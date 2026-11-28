"""Collect backend quality metrics for the current revision after a test run."""

import json
import subprocess
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree

REPORTS = Path("reports")


def main() -> None:
    """Write the metrics gathered from local tools, test reports and Git."""
    coverage = ElementTree.parse(REPORTS / "coverage.xml").getroot()
    suite = ElementTree.parse(REPORTS / "junit.xml").find("testsuite")
    if suite is None:
        msg = "Expected a pytest testsuite in reports/junit.xml"
        raise ValueError(msg)

    tests = int(suite.attrib["tests"])
    failures = int(suite.attrib["failures"])
    errors = int(suite.attrib["errors"])
    skipped = int(suite.attrib["skipped"])
    findings = json.loads(_run("ruff", "check", "--exit-zero", "--output-format=json", "."))
    complexity: dict[str, list[dict[str, str | int]]] = json.loads(
        _run("radon", "cc", "--json", "src")
    )
    scores = [
        int(block["complexity"])
        for blocks in complexity.values()
        for block in blocks
        if block["type"] in {"function", "method"}
    ]
    commit_dates = _run("git", "log", "--no-merges", "--format=%aI", "HEAD").splitlines()
    active_weeks = {datetime.fromisoformat(date).isocalendar()[:2] for date in commit_dates}

    metrics = {
        "revision": _run("git", "rev-parse", "HEAD").strip(),
        "lint_findings": len(findings),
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
        "commits": {
            "count": len(commit_dates),
            "per_active_week": round(len(commit_dates) / len(active_weeks), 2),
        },
    }
    (REPORTS / "metrics.json").write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")


def _run(*command: str) -> str:
    return subprocess.check_output(command, encoding="utf-8")


if __name__ == "__main__":
    main()
