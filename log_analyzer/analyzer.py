"""Aggregation logic for parsed log records."""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
import heapq
from pathlib import Path
from typing import Iterable

from .parser import ParsedLogLine, parse_line


TOP_N = 10


@dataclass(frozen=True)
class SlowRequest:
    line_number: int
    method: str
    endpoint: str
    status_code: int | None
    response_time_ms: float


@dataclass(frozen=True)
class EndpointAverage:
    endpoint: str
    count: int
    average_response_time_ms: float


@dataclass(frozen=True)
class ErrorSummary:
    client_error_count: int
    server_error_count: int
    top_4xx_endpoints: list[tuple[str, int]]
    top_5xx_endpoints: list[tuple[str, int]]


@dataclass(frozen=True)
class AnalysisResult:
    total_lines: int
    parsed_lines: int
    malformed_lines: int
    blank_lines: int
    json_lines: int
    missing_status_count: int
    timestamp_parse_failure_count: int
    response_time_parse_failure_count: int
    method_distribution: Counter[str]
    status_distribution: Counter[int]
    error_summary: ErrorSummary
    top_requested_endpoints: list[tuple[str, int]]
    slowest_requests: list[SlowRequest]
    slowest_endpoints_by_average: list[EndpointAverage]
    anomaly_summary: Counter[str]


@dataclass
class _EndpointTiming:
    count: int = 0
    total_ms: float = 0.0

    def add(self, value_ms: float) -> None:
        self.count += 1
        self.total_ms += value_ms

    @property
    def average_ms(self) -> float:
        return self.total_ms / self.count if self.count else 0.0


@dataclass(order=True)
class _HeapItem:
    response_time_ms: float
    line_number: int
    request: SlowRequest = field(compare=False)


class LogAnalyzer:
    """Streaming aggregator for parsed log lines."""

    def __init__(self, top_n: int = TOP_N) -> None:
        self.top_n = top_n
        self.total_lines = 0
        self.parsed_lines = 0
        self.malformed_lines = 0
        self.blank_lines = 0
        self.json_lines = 0
        self.missing_status_count = 0
        self.timestamp_parse_failure_count = 0
        self.response_time_parse_failure_count = 0
        self.method_distribution: Counter[str] = Counter()
        self.status_distribution: Counter[int] = Counter()
        self.endpoint_distribution: Counter[str] = Counter()
        self.client_error_endpoints: Counter[str] = Counter()
        self.server_error_endpoints: Counter[str] = Counter()
        self.endpoint_timings: dict[str, _EndpointTiming] = defaultdict(_EndpointTiming)
        self.anomaly_summary: Counter[str] = Counter()
        self._slowest_heap: list[_HeapItem] = []

    def add(self, parsed_line: ParsedLogLine) -> None:
        self.total_lines += 1
        self.anomaly_summary.update(parsed_line.anomalies)

        if parsed_line.is_blank:
            self.blank_lines += 1
            return

        if parsed_line.is_json:
            self.json_lines += 1

        if not parsed_line.parsed:
            self.malformed_lines += 1
            return

        self.parsed_lines += 1
        method = parsed_line.method or "UNKNOWN"
        endpoint = parsed_line.endpoint or "UNKNOWN"

        self.method_distribution[method] += 1
        self.endpoint_distribution[endpoint] += 1

        if "missing_status" in parsed_line.anomalies:
            self.missing_status_count += 1
        if "timestamp_parse_failure" in parsed_line.anomalies:
            self.timestamp_parse_failure_count += 1
        if "response_time_parse_failure" in parsed_line.anomalies:
            self.response_time_parse_failure_count += 1

        if parsed_line.status_code is not None:
            self.status_distribution[parsed_line.status_code] += 1
            if 400 <= parsed_line.status_code <= 499:
                self.client_error_endpoints[endpoint] += 1
            elif 500 <= parsed_line.status_code <= 599:
                self.server_error_endpoints[endpoint] += 1

        if parsed_line.response_time_ms is not None:
            self.endpoint_timings[endpoint].add(parsed_line.response_time_ms)
            self._push_slow_request(parsed_line, method, endpoint)

    def result(self) -> AnalysisResult:
        return AnalysisResult(
            total_lines=self.total_lines,
            parsed_lines=self.parsed_lines,
            malformed_lines=self.malformed_lines,
            blank_lines=self.blank_lines,
            json_lines=self.json_lines,
            missing_status_count=self.missing_status_count,
            timestamp_parse_failure_count=self.timestamp_parse_failure_count,
            response_time_parse_failure_count=self.response_time_parse_failure_count,
            method_distribution=self.method_distribution.copy(),
            status_distribution=self.status_distribution.copy(),
            error_summary=ErrorSummary(
                client_error_count=sum(self.client_error_endpoints.values()),
                server_error_count=sum(self.server_error_endpoints.values()),
                top_4xx_endpoints=self.client_error_endpoints.most_common(self.top_n),
                top_5xx_endpoints=self.server_error_endpoints.most_common(self.top_n),
            ),
            top_requested_endpoints=self.endpoint_distribution.most_common(self.top_n),
            slowest_requests=self._slowest_requests(),
            slowest_endpoints_by_average=self._slowest_endpoint_averages(),
            anomaly_summary=self.anomaly_summary.copy(),
        )

    def _push_slow_request(
        self, parsed_line: ParsedLogLine, method: str, endpoint: str
    ) -> None:
        if parsed_line.response_time_ms is None:
            return
        request = SlowRequest(
            line_number=parsed_line.line_number,
            method=method,
            endpoint=endpoint,
            status_code=parsed_line.status_code,
            response_time_ms=parsed_line.response_time_ms,
        )
        item = _HeapItem(parsed_line.response_time_ms, parsed_line.line_number, request)
        if len(self._slowest_heap) < self.top_n:
            heapq.heappush(self._slowest_heap, item)
        else:
            heapq.heappushpop(self._slowest_heap, item)

    def _slowest_requests(self) -> list[SlowRequest]:
        return [
            item.request
            for item in sorted(
                self._slowest_heap,
                key=lambda item: (item.response_time_ms, item.line_number),
                reverse=True,
            )
        ]

    def _slowest_endpoint_averages(self) -> list[EndpointAverage]:
        averages = [
            EndpointAverage(endpoint, timing.count, timing.average_ms)
            for endpoint, timing in self.endpoint_timings.items()
            if timing.count
        ]
        return sorted(
            averages,
            key=lambda item: (item.average_response_time_ms, item.count),
            reverse=True,
        )[: self.top_n]


def analyze_lines(lines: Iterable[str]) -> AnalysisResult:
    analyzer = LogAnalyzer()
    for line_number, line in enumerate(lines, start=1):
        analyzer.add(parse_line(line, line_number))
    return analyzer.result()


def analyze_file(path: str | Path) -> AnalysisResult:
    with Path(path).open("r", encoding="utf-8", errors="replace") as handle:
        return analyze_lines(handle)
