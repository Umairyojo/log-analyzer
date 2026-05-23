"""Analyzer tests."""

from __future__ import annotations

import unittest

from log_analyzer.analyzer import LogAnalyzer, analyze_lines
from log_analyzer.parser import parse_line


class AnalyzerTests(unittest.TestCase):
    def test_analyze_lines_counts_core_metrics(self) -> None:
        lines = [
            '2026-05-23T12:00:00Z "GET /health HTTP/1.1" 200 10ms\n',
            '{"timestamp":"2026-05-23T12:00:01Z","method":"POST","path":"/api/orders","status":500,"response_time":"1.5s"}\n',
            '"GET /missing HTTP/1.1" - 20ms\n',
            "Traceback (most recent call last):\n",
            "\n",
            '"GET /bad-time HTTP/1.1" 404 no-duration\n',
        ]

        result = analyze_lines(lines)

        self.assertEqual(result.total_lines, 6)
        self.assertEqual(result.parsed_lines, 4)
        self.assertEqual(result.malformed_lines, 1)
        self.assertEqual(result.blank_lines, 1)
        self.assertEqual(result.json_lines, 1)
        self.assertEqual(result.missing_status_count, 1)
        self.assertEqual(result.timestamp_parse_failure_count, 2)
        self.assertEqual(result.response_time_parse_failure_count, 1)
        self.assertEqual(result.method_distribution["GET"], 3)
        self.assertEqual(result.method_distribution["POST"], 1)
        self.assertEqual(result.status_distribution[200], 1)
        self.assertEqual(result.status_distribution[404], 1)
        self.assertEqual(result.status_distribution[500], 1)
        self.assertEqual(result.error_summary.client_error_count, 1)
        self.assertEqual(result.error_summary.server_error_count, 1)
        self.assertEqual(result.top_requested_endpoints[0], ("/health", 1))
        self.assertEqual(result.slowest_requests[0].endpoint, "/api/orders")
        self.assertEqual(result.slowest_requests[0].response_time_ms, 1500.0)

    def test_analyzer_keeps_only_configured_slowest_requests(self) -> None:
        analyzer = LogAnalyzer(top_n=2)
        for index, response_time in enumerate([10, 500, 100, 900], start=1):
            analyzer.add(
                parse_line(
                    f'"GET /item/{index} HTTP/1.1" 200 {response_time}ms',
                    index,
                )
            )

        result = analyzer.result()

        self.assertEqual(
            [request.response_time_ms for request in result.slowest_requests],
            [900.0, 500.0],
        )
        self.assertEqual(len(result.slowest_endpoints_by_average), 2)

    def test_endpoint_average_uses_available_response_times(self) -> None:
        result = analyze_lines(
            [
                '"GET /same HTTP/1.1" 200 100ms\n',
                '"GET /same HTTP/1.1" 200 300ms\n',
                '"GET /other HTTP/1.1" 200 900ms\n',
            ]
        )

        averages = {
            item.endpoint: item.average_response_time_ms
            for item in result.slowest_endpoints_by_average
        }

        self.assertEqual(averages["/same"], 200.0)
        self.assertEqual(averages["/other"], 900.0)


if __name__ == "__main__":
    unittest.main()
