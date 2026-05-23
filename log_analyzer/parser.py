"""Parsing utilities for mixed-format server logs.

The parser is intentionally permissive: server logs are often assembled from
multiple services, middleware layers, and exception handlers. A line is
considered useful when at least the HTTP method and endpoint can be recovered.
Everything else is counted as present, missing, or failed by the analyzer.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
import re
from typing import Any


HTTP_METHODS = {
    "GET",
    "POST",
    "PUT",
    "PATCH",
    "DELETE",
    "HEAD",
    "OPTIONS",
    "TRACE",
    "CONNECT",
}

TIMESTAMP_FORMATS = (
    "%Y-%m-%dT%H:%M:%S.%f%z",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S.%fZ",
    "%Y-%m-%dT%H:%M:%SZ",
    "%Y-%m-%d %H:%M:%S,%f",
    "%Y-%m-%d %H:%M:%S.%f",
    "%Y-%m-%d %H:%M:%S",
    "%d/%b/%Y:%H:%M:%S %z",
    "%d/%b/%Y:%H:%M:%S",
    "%b %d %H:%M:%S",
)

REQUEST_RE = re.compile(
    r"\b(?P<method>GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS|TRACE|CONNECT)\s+"
    r"(?P<endpoint>\S+)(?:\s+HTTP/\d(?:\.\d)?)?\b"
)
KEY_VALUE_METHOD_RE = re.compile(
    r"\bmethod\s*[:=]\s*(?P<method>GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS|TRACE|CONNECT)\b",
    re.IGNORECASE,
)
KEY_VALUE_ENDPOINT_RE = re.compile(
    r"\b(?:path|endpoint|url|uri|request_path)\s*[:=]\s*(?P<endpoint>\S+)",
    re.IGNORECASE,
)
STATUS_RE = re.compile(r"\b(?P<status>[1-5]\d{2})\b")
TIMESTAMP_HINT_RE = re.compile(
    r"(?P<iso>\d{4}-\d{2}-\d{2}[T ][^\]\s\"]+(?:[ ]\d{2}:\d{2}:\d{2}(?:[,.]\d+)?)?(?:Z|[+-]\d{2}:?\d{2})?)"
    r"|(?P<apache>\d{2}/[A-Za-z]{3}/\d{4}:\d{2}:\d{2}:\d{2}(?: [+-]\d{4})?)"
    r"|(?P<epoch>\b\d{10}(?:\.\d+)?\b|\b\d{13}\b)"
)
NAMED_RESPONSE_TIME_RE = re.compile(
    r"\b(?:response[_-]?time|duration|elapsed|latency|rt|time)"
    r"\s*[:=]\s*(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>ms|msec|milliseconds|s|sec|secs|second|seconds)?\b",
    re.IGNORECASE,
)
GENERIC_RESPONSE_TIME_RE = re.compile(
    r"\b(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>ms|msec|milliseconds|s|sec|secs|second|seconds)\b",
    re.IGNORECASE,
)
NUMBER_RE = re.compile(r"\b\d+(?:\.\d+)?\b")


@dataclass(frozen=True)
class ParsedLogLine:
    """Structured parser result for a single source line."""

    line_number: int
    raw: str
    parsed: bool
    is_blank: bool = False
    is_json: bool = False
    method: str | None = None
    endpoint: str | None = None
    status_code: int | None = None
    response_time_ms: float | None = None
    timestamp: datetime | None = None
    anomalies: tuple[str, ...] = field(default_factory=tuple)


def parse_line(raw_line: str, line_number: int) -> ParsedLogLine:
    """Parse one log line without raising on malformed input."""

    raw = raw_line.rstrip("\n")
    stripped = raw.strip()
    anomalies: list[str] = []

    if not stripped:
        return ParsedLogLine(
            line_number=line_number,
            raw=raw,
            parsed=False,
            is_blank=True,
            anomalies=("blank_line",),
        )

    if stripped.startswith("{"):
        parsed_json = _try_parse_json(stripped)
        if parsed_json is not None:
            return _parse_json_line(raw, line_number, parsed_json)
        anomalies.append("json_parse_failure")

    parsed_text = _parse_text_line(raw, line_number, anomalies)
    if parsed_text.parsed:
        return parsed_text

    return ParsedLogLine(
        line_number=line_number,
        raw=raw,
        parsed=False,
        anomalies=tuple(dict.fromkeys((*anomalies, "malformed_line"))),
    )


def _try_parse_json(value: str) -> dict[str, Any] | None:
    try:
        decoded = json.loads(value)
    except json.JSONDecodeError:
        return None
    return decoded if isinstance(decoded, dict) else None


def _parse_json_line(raw: str, line_number: int, data: dict[str, Any]) -> ParsedLogLine:
    anomalies: list[str] = []
    method = _first_string(data, "method", "http_method", "request_method")
    endpoint = _first_string(data, "endpoint", "path", "url", "uri", "request_path")

    request = _first_string(data, "request", "message")
    if (method is None or endpoint is None) and request:
        request_match = REQUEST_RE.search(request)
        if request_match:
            method = method or request_match.group("method")
            endpoint = endpoint or request_match.group("endpoint")

    method = method.upper() if method else None
    if method and method not in HTTP_METHODS:
        anomalies.append("unknown_http_method")
        method = None

    status_code, status_anomalies = _parse_status(
        _first_value(data, "status", "status_code", "code", "http_status")
    )
    anomalies.extend(status_anomalies)

    response_time_ms, response_anomalies = _parse_response_time_value(
        _first_value(
            data,
            "response_time_ms",
            "duration_ms",
            "latency_ms",
            "response_time",
            "duration",
            "elapsed",
            "latency",
            "rt",
        )
    )
    anomalies.extend(response_anomalies)

    timestamp, timestamp_anomalies = _parse_timestamp_value(
        _first_value(data, "timestamp", "time", "datetime", "@timestamp", "ts")
    )
    anomalies.extend(timestamp_anomalies)

    if method is None or endpoint is None:
        anomalies.append("malformed_line")

    return ParsedLogLine(
        line_number=line_number,
        raw=raw,
        parsed=method is not None and endpoint is not None,
        is_json=True,
        method=method,
        endpoint=endpoint,
        status_code=status_code,
        response_time_ms=response_time_ms,
        timestamp=timestamp,
        anomalies=tuple(dict.fromkeys(anomalies)),
    )


def _parse_text_line(
    raw: str, line_number: int, existing_anomalies: list[str]
) -> ParsedLogLine:
    anomalies = list(existing_anomalies)
    request_match = REQUEST_RE.search(raw)
    if request_match is None:
        key_value_request = _parse_key_value_request(raw)
        if key_value_request is None:
            return ParsedLogLine(
                line_number=line_number,
                raw=raw.rstrip("\n"),
                parsed=False,
                anomalies=tuple(dict.fromkeys(anomalies)),
            )
        method, endpoint = key_value_request
        search_after_request = raw
    elif "=" in request_match.group("endpoint"):
        key_value_request = _parse_key_value_request(raw)
        if key_value_request is None:
            return ParsedLogLine(
                line_number=line_number,
                raw=raw.rstrip("\n"),
                parsed=False,
                anomalies=tuple(dict.fromkeys(anomalies)),
            )
        method, endpoint = key_value_request
        search_after_request = raw
    else:
        method = request_match.group("method")
        endpoint = request_match.group("endpoint")
        search_after_request = raw[request_match.end() :]

    status_code, status_anomalies = _parse_text_status(search_after_request)
    anomalies.extend(status_anomalies)

    response_time_ms, response_anomalies = _parse_text_response_time(search_after_request)
    anomalies.extend(response_anomalies)

    timestamp, timestamp_anomalies = _parse_text_timestamp(raw)
    anomalies.extend(timestamp_anomalies)

    return ParsedLogLine(
        line_number=line_number,
        raw=raw.rstrip("\n"),
        parsed=True,
        method=method,
        endpoint=endpoint,
        status_code=status_code,
        response_time_ms=response_time_ms,
        timestamp=timestamp,
        anomalies=tuple(dict.fromkeys(anomalies)),
    )


def _parse_key_value_request(raw: str) -> tuple[str, str] | None:
    method_match = KEY_VALUE_METHOD_RE.search(raw)
    endpoint_match = KEY_VALUE_ENDPOINT_RE.search(raw)
    if method_match is None or endpoint_match is None:
        return None
    return method_match.group("method").upper(), endpoint_match.group("endpoint")


def _first_value(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return None


def _first_string(data: dict[str, Any], *keys: str) -> str | None:
    value = _first_value(data, *keys)
    return str(value).strip() if value is not None else None


def _parse_status(value: Any) -> tuple[int | None, list[str]]:
    if value in (None, "", "-"):
        return None, ["missing_status"]
    try:
        status = int(value)
    except (TypeError, ValueError):
        return None, ["missing_status"]
    if 100 <= status <= 599:
        return status, []
    return None, ["invalid_status"]


def _parse_text_status(text_after_request: str) -> tuple[int | None, list[str]]:
    replaced_status_match = re.match(r"[\s\"-]+(?P<missing>-)(?:\s|$)", text_after_request)
    if replaced_status_match:
        return None, ["missing_status"]

    status_match = STATUS_RE.search(text_after_request)
    if status_match is None:
        return None, ["missing_status"]
    return int(status_match.group("status")), []


def _parse_response_time_value(value: Any) -> tuple[float | None, list[str]]:
    if value in (None, ""):
        return None, ["response_time_parse_failure"]

    if isinstance(value, (int, float)):
        return float(value), []

    text = str(value).strip()
    match = re.fullmatch(
        r"(?P<value>\d+(?:\.\d+)?)\s*(?P<unit>ms|msec|milliseconds|s|sec|secs|second|seconds)?",
        text,
        flags=re.IGNORECASE,
    )
    if match is None:
        return None, ["response_time_parse_failure"]
    return _normalize_response_time(match.group("value"), match.group("unit")), []


def _parse_text_response_time(text_after_request: str) -> tuple[float | None, list[str]]:
    for pattern in (NAMED_RESPONSE_TIME_RE, GENERIC_RESPONSE_TIME_RE):
        match = pattern.search(text_after_request)
        if match:
            return _normalize_response_time(match.group("value"), match.group("unit")), []

    status_match = STATUS_RE.search(text_after_request)
    if status_match:
        numeric_values = NUMBER_RE.findall(text_after_request[status_match.end() :])
        if numeric_values:
            # Bare response times are accepted as milliseconds. In plain text logs
            # the last numeric field is commonly latency after status/bytes fields.
            return float(numeric_values[-1]), []

    return None, ["response_time_parse_failure"]


def _normalize_response_time(value: str, unit: str | None) -> float:
    number = float(value)
    if unit and unit.lower() in {"s", "sec", "secs", "second", "seconds"}:
        return number * 1000.0
    return number


def _parse_timestamp_value(value: Any) -> tuple[datetime | None, list[str]]:
    if value in (None, ""):
        return None, ["timestamp_parse_failure"]

    if isinstance(value, (int, float)):
        return _datetime_from_epoch(float(value)), []

    text = str(value).strip().strip("[]")
    if re.fullmatch(r"\d{10}(?:\.\d+)?|\d{13}", text):
        return _datetime_from_epoch(float(text)), []

    parsed = _parse_datetime_string(text)
    if parsed is None:
        return None, ["timestamp_parse_failure"]
    return parsed, []


def _parse_text_timestamp(raw: str) -> tuple[datetime | None, list[str]]:
    for match in TIMESTAMP_HINT_RE.finditer(raw):
        value = next(group for group in match.groups() if group is not None)
        timestamp, anomalies = _parse_timestamp_value(value)
        if timestamp is not None:
            return timestamp, []
        if "timestamp_parse_failure" not in anomalies:
            return None, anomalies
    return None, ["timestamp_parse_failure"]


def _parse_datetime_string(value: str) -> datetime | None:
    normalized = value
    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+0000"
    normalized = re.sub(r"([+-]\d{2}):(\d{2})$", r"\1\2", normalized)
    normalized = normalized.replace(",", ".")

    for fmt in TIMESTAMP_FORMATS:
        try:
            parsed = datetime.strptime(normalized, fmt)
        except ValueError:
            continue
        if parsed.tzinfo is None:
            return parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    return None


def _datetime_from_epoch(value: float) -> datetime:
    if value > 9_999_999_999:
        value = value / 1000.0
    return datetime.fromtimestamp(value, tz=timezone.utc)
