"""Terminal report formatting for analysis results."""

from __future__ import annotations

from collections import Counter

from .analyzer import AnalysisResult, EndpointAverage, SlowRequest


def format_report(result: AnalysisResult) -> str:
    sections = [
        _title("Log Analyzer Report"),
        _summary(result),
        _counter_section("HTTP Method Distribution", result.method_distribution),
        _counter_section("Status Code Distribution", result.status_distribution),
        _error_summary(result),
        _pair_section("Top 10 Requested Endpoints", result.top_requested_endpoints),
        _slow_request_section(result.slowest_requests),
        _slow_endpoint_section(result.slowest_endpoints_by_average),
        _counter_section("Format Anomaly Summary", result.anomaly_summary),
    ]
    return "\n\n".join(section for section in sections if section)


def _title(value: str) -> str:
    return f"{value}\n{'=' * len(value)}"


def _summary(result: AnalysisResult) -> str:
    rows = [
        ("Total lines processed", result.total_lines),
        ("Successfully parsed lines", result.parsed_lines),
        ("Malformed/skipped lines", result.malformed_lines),
        ("Blank lines", result.blank_lines),
        ("JSON lines parsed", result.json_lines),
        ("Missing status count", result.missing_status_count),
        ("Timestamp parse failure count", result.timestamp_parse_failure_count),
        ("Response-time parse failure count", result.response_time_parse_failure_count),
    ]
    return _table("Processing Summary", rows)


def _error_summary(result: AnalysisResult) -> str:
    lines = [
        "4xx and 5xx Error Summary",
        "-" * 26,
        f"4xx client errors: {result.error_summary.client_error_count}",
        f"5xx server errors: {result.error_summary.server_error_count}",
        "",
        "Top 4xx endpoints:",
        *_format_pairs(result.error_summary.top_4xx_endpoints),
        "",
        "Top 5xx endpoints:",
        *_format_pairs(result.error_summary.top_5xx_endpoints),
    ]
    return "\n".join(lines)


def _counter_section(title: str, counter: Counter[object]) -> str:
    if not counter:
        return f"{title}\n{'-' * len(title)}\nNo data"
    return _pair_section(title, counter.most_common())


def _pair_section(title: str, rows: list[tuple[object, int]]) -> str:
    return _table(title, [(str(key), value) for key, value in rows] or [("No data", "")])


def _slow_request_section(rows: list[SlowRequest]) -> str:
    title = "Top 10 Slowest Individual Requests"
    if not rows:
        return f"{title}\n{'-' * len(title)}\nNo response-time data"
    table_rows = [
        (
            f"line {item.line_number}: {item.method} {item.endpoint} "
            f"status={item.status_code if item.status_code is not None else 'missing'}",
            f"{item.response_time_ms:.2f} ms",
        )
        for item in rows
    ]
    return _table(title, table_rows)


def _slow_endpoint_section(rows: list[EndpointAverage]) -> str:
    title = "Top 10 Slowest Endpoints by Average Response Time"
    if not rows:
        return f"{title}\n{'-' * len(title)}\nNo response-time data"
    table_rows = [
        (
            f"{item.endpoint} ({item.count} request{'s' if item.count != 1 else ''})",
            f"{item.average_response_time_ms:.2f} ms avg",
        )
        for item in rows
    ]
    return _table(title, table_rows)


def _table(title: str, rows: list[tuple[object, object]]) -> str:
    label_width = max(len(str(label)) for label, _ in rows)
    lines = [title, "-" * len(title)]
    for label, value in rows:
        lines.append(f"{str(label).ljust(label_width)}  {value}")
    return "\n".join(lines)


def _format_pairs(rows: list[tuple[str, int]]) -> list[str]:
    if not rows:
        return ["  No data"]
    return [f"  {endpoint}: {count}" for endpoint, count in rows]
