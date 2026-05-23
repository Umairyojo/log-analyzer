"""Generate mixed-format sample logs for local testing."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import random


METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE"]
ENDPOINTS = [
    "/",
    "/health",
    "/api/users",
    "/api/users/42",
    "/api/orders",
    "/api/orders/123",
    "/api/payments",
    "/api/search?q=weekend",
    "/login",
    "/logout",
    "/assets/app.css",
]
STATUSES = [200, 200, 200, 201, 204, 301, 302, 400, 401, 403, 404, 429, 500, 502, 503]
USER_AGENTS = [
    "Mozilla/5.0",
    "curl/8.4.0",
    "PostmanRuntime/7.37.0",
    "DevWeekendBot/1.0",
]
REFERRERS = ["-", "https://example.com", "https://devweekends.org/fellowship"]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate mixed-format sample logs.")
    parser.add_argument("--output", default="sample.log", help="Output log file path")
    parser.add_argument("--lines", type=int, default=1000, help="Number of lines to write")
    parser.add_argument("--seed", type=int, default=2026, help="Random seed")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    if args.lines < 0:
        raise SystemExit("--lines must be zero or greater")

    rng = random.Random(args.seed)
    output = Path(args.output)
    base_time = datetime(2026, 5, 23, 12, 0, tzinfo=timezone.utc)

    with output.open("w", encoding="utf-8", newline="\n") as handle:
        for index in range(args.lines):
            current_time = base_time + timedelta(seconds=index * rng.randint(1, 4))
            handle.write(generate_line(rng, current_time, index))
            handle.write("\n")

    print(f"Wrote {args.lines} lines to {output}")
    return 0


def generate_line(rng: random.Random, current_time: datetime, index: int) -> str:
    line_type = rng.choices(
        population=[
            "common_text",
            "key_value_text",
            "json",
            "missing_status",
            "blank",
            "malformed",
            "stack_trace",
        ],
        weights=[44, 18, 18, 7, 4, 5, 4],
        k=1,
    )[0]

    if line_type == "blank":
        return ""
    if line_type == "malformed":
        return rng.choice(
            [
                "this is not a request line",
                "INFO cache warmed successfully",
                f"{_timestamp(rng, current_time)} worker=3 finished background job",
                "{not valid json",
            ]
        )
    if line_type == "stack_trace":
        return rng.choice(
            [
                '    at app.handlers.orders (orders.py:42)',
                'Traceback (most recent call last):',
                'ValueError: invalid literal for int() with base 10: "abc"',
                '    raise RuntimeError("database timeout")',
            ]
        )

    method = rng.choice(METHODS)
    endpoint = rng.choice(ENDPOINTS)
    status = rng.choice(STATUSES)
    response_time = _response_time(rng)
    timestamp = _timestamp(rng, current_time)

    if line_type == "json":
        return _json_line(rng, current_time, method, endpoint, status, response_time)
    if line_type == "key_value_text":
        return (
            f"{_leading_space(rng)}{timestamp} level=INFO method={method} path={endpoint} "
            f"status={status} response_time={response_time} "
            f'"{rng.choice(USER_AGENTS)}" "{rng.choice(REFERRERS)}"'
        )
    if line_type == "missing_status":
        return (
            f'{_leading_space(rng)}{timestamp} "{method} {endpoint} HTTP/1.1" - '
            f"{response_time} \"{rng.choice(USER_AGENTS)}\""
        )

    bytes_sent = rng.randint(128, 8192)
    return (
        f'{_leading_space(rng)}127.0.0.{rng.randint(1, 254)} - - [{timestamp}] '
        f'"{method} {endpoint} HTTP/1.1" {status} {bytes_sent} {response_time} '
        f'"{rng.choice(REFERRERS)}" "{rng.choice(USER_AGENTS)}"'
    )


def _json_line(
    rng: random.Random,
    current_time: datetime,
    method: str,
    endpoint: str,
    status: int,
    response_time: str,
) -> str:
    payload: dict[str, object] = {
        "timestamp": rng.choice(
            [
                current_time.isoformat().replace("+00:00", "Z"),
                int(current_time.timestamp()),
                int(current_time.timestamp() * 1000),
            ]
        ),
        "method": method,
        "path": endpoint,
        "status": status if rng.random() > 0.08 else "-",
        "response_time": response_time,
        "user_agent": rng.choice(USER_AGENTS),
        "referrer": rng.choice(REFERRERS),
    }
    if rng.random() < 0.1:
        payload.pop("status")
    if rng.random() < 0.06:
        payload["response_time"] = "not-a-duration"
    return json.dumps(payload, separators=(",", ":"))


def _timestamp(rng: random.Random, value: datetime) -> str:
    return rng.choice(
        [
            value.isoformat().replace("+00:00", "Z"),
            value.strftime("%Y-%m-%d %H:%M:%S"),
            value.strftime("%Y-%m-%d %H:%M:%S,%f")[:-3],
            value.strftime("%d/%b/%Y:%H:%M:%S +0000"),
            str(int(value.timestamp())),
            str(int(value.timestamp() * 1000)),
        ]
    )


def _response_time(rng: random.Random) -> str:
    value_ms = rng.choice(
        [
            rng.uniform(5, 250),
            rng.uniform(250, 1500),
            rng.uniform(1500, 8000),
        ]
    )
    style = rng.choice(["ms", "s", "bare"])
    if style == "s":
        return f"{value_ms / 1000:.3f}s"
    if style == "bare":
        return f"{value_ms:.0f}"
    return f"{value_ms:.1f}ms"


def _leading_space(rng: random.Random) -> str:
    return rng.choice(["", "", "", "  ", "\t"])


if __name__ == "__main__":
    raise SystemExit(main())
