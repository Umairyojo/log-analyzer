"""Command-line entry point for the log analyzer."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from .analyzer import analyze_file
from .reporter import format_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m log_analyzer",
        description="Analyze mixed-format server logs and print a terminal report.",
    )
    parser.add_argument("log_file", help="Path to the log file to analyze")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    path = Path(args.log_file)

    try:
        result = analyze_file(path)
    except FileNotFoundError:
        print(f"error: log file not found: {path}", file=sys.stderr)
        return 2
    except IsADirectoryError:
        print(f"error: expected a file but got a directory: {path}", file=sys.stderr)
        return 2
    except PermissionError:
        print(f"error: permission denied reading log file: {path}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"error: unable to read log file {path}: {exc}", file=sys.stderr)
        return 2

    print(format_report(result))
    return 0
