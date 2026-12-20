"""Throwaway prototype for #39: run SkillSpector in-process on one file or piece and report its parse-limit diagnostics.

Run with the vetting venv's python: .venv/bin/python -I harness.py ...
"""
import json
import pathlib
import sys
import tempfile
import time

from typer.testing import CliRunner

from skillspector.cli import app

VETTING = pathlib.Path("/Users/callandor/IanDCarroll/skills/skills/engineering/skill-vetting")
sys.path.insert(0, str(VETTING))
import read_in_pieces  # noqa: E402

RUNNER = CliRunner()


def scan_tree(tree):
    started = time.perf_counter()
    result = RUNNER.invoke(app, ["scan", "--format", "json", "--no-llm", "--", str(tree)], catch_exceptions=False)
    seconds = time.perf_counter() - started
    if result.exit_code == 2:
        raise RuntimeError(result.output[-2000:])
    return json.loads(result.stdout), seconds


def scan_text(name, text):
    with tempfile.TemporaryDirectory() as folder:
        (pathlib.Path(folder) / name).write_text(text, encoding="utf-8", newline="")
        return scan_tree(folder)


def skips(report):
    completeness = report["analysis_completeness"]
    return completeness["ledger_exceptions"] + completeness["scope_exclusions"]


class RecordingScanner:
    """The vet's piece scanner, in-process, keeping every piece's report so an unread line's diagnostic can be named."""

    def __init__(self):
        self.pieces = []

    def __call__(self, name, text):
        report, seconds = scan_text(name, text)
        self.pieces.append((text, report, seconds))
        return read_in_pieces.piece_scan(report)


def summary(report):
    return [
        {key: skip.get(key) for key in ("reason_code", "message")} | (skip.get("parser_diagnostic") or {})
        for skip in skips(report)
    ]


def issues(report):
    return [(issue["id"], issue["location"]["start_line"], issue["finding"][:100]) for issue in report["issues"] if issue["id"] != "AE1"]
