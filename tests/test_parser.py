"""Parser tests."""

from __future__ import annotations

import unittest

from log_analyzer.parser import parse_line


class ParseLineTests(unittest.TestCase):
    def test_parses_common_text_log_with_quotes_and_leading_space(self) -> None:
        line = (
            '  127.0.0.1 - - [23/May/2026:12:00:00 +0000] '
            '"GET /api/users HTTP/1.1" 200 512 45ms '
            '"https://example.com" "curl/8.4.0"'
        )

        parsed = parse_line(line, 1)

        self.assertTrue(parsed.parsed)
        self.assertFalse(parsed.is_json)
        self.assertEqual(parsed.method, "GET")
        self.assertEqual(parsed.endpoint, "/api/users")
        self.assertEqual(parsed.status_code, 200)
        self.assertEqual(parsed.response_time_ms, 45.0)
        self.assertIsNotNone(parsed.timestamp)
        self.assertEqual(parsed.anomalies, ())

    def test_parses_json_log_line(self) -> None:
        line = (
            '{"timestamp":1779537600,"method":"POST","path":"/api/orders",'
            '"status":201,"response_time":"0.250s"}'
        )

        parsed = parse_line(line, 2)

        self.assertTrue(parsed.parsed)
        self.assertTrue(parsed.is_json)
        self.assertEqual(parsed.method, "POST")
        self.assertEqual(parsed.endpoint, "/api/orders")
        self.assertEqual(parsed.status_code, 201)
        self.assertEqual(parsed.response_time_ms, 250.0)
        self.assertIsNotNone(parsed.timestamp)

    def test_parses_key_value_text_log_line(self) -> None:
        line = (
            '2026-05-23 12:00:00 level=INFO method=PATCH path=/api/users/42 '
            'status=200 response_time=118'
        )

        parsed = parse_line(line, 3)

        self.assertTrue(parsed.parsed)
        self.assertEqual(parsed.method, "PATCH")
        self.assertEqual(parsed.endpoint, "/api/users/42")
        self.assertEqual(parsed.status_code, 200)
        self.assertEqual(parsed.response_time_ms, 118.0)

    def test_key_value_path_numbers_do_not_become_status_codes(self) -> None:
        line = (
            '2026-05-23 12:00:00 level=INFO method=GET path=/api/orders/123 '
            'status=404 response_time=88ms'
        )

        parsed = parse_line(line, 4)

        self.assertTrue(parsed.parsed)
        self.assertEqual(parsed.endpoint, "/api/orders/123")
        self.assertEqual(parsed.status_code, 404)

    def test_key_value_root_path_is_preserved(self) -> None:
        parsed = parse_line(
            '2026-05-23 12:00:00 level=INFO method=POST path=/ status=204 response_time=12ms',
            5,
        )

        self.assertTrue(parsed.parsed)
        self.assertEqual(parsed.endpoint, "/")
        self.assertEqual(parsed.status_code, 204)

    def test_query_string_endpoint_is_not_treated_as_key_value_log(self) -> None:
        parsed = parse_line(
            '"GET /api/search?q=weekend HTTP/1.1" 200 33ms',
            6,
        )

        self.assertTrue(parsed.parsed)
        self.assertEqual(parsed.endpoint, "/api/search?q=weekend")
        self.assertEqual(parsed.status_code, 200)

    def test_marks_blank_line(self) -> None:
        parsed = parse_line("   \n", 7)

        self.assertFalse(parsed.parsed)
        self.assertTrue(parsed.is_blank)
        self.assertIn("blank_line", parsed.anomalies)

    def test_marks_malformed_line_without_crashing(self) -> None:
        parsed = parse_line("Traceback (most recent call last):", 8)

        self.assertFalse(parsed.parsed)
        self.assertFalse(parsed.is_blank)
        self.assertIn("malformed_line", parsed.anomalies)

    def test_handles_invalid_json_as_malformed(self) -> None:
        parsed = parse_line("{not valid json", 9)

        self.assertFalse(parsed.parsed)
        self.assertIn("json_parse_failure", parsed.anomalies)
        self.assertIn("malformed_line", parsed.anomalies)

    def test_accepts_multiple_timestamp_formats(self) -> None:
        lines = [
            '2026-05-23T12:00:00Z "GET /health HTTP/1.1" 200 50ms',
            '2026-05-23 12:00:00 "GET /health HTTP/1.1" 200 50ms',
            '23/May/2026:12:00:00 +0000 "GET /health HTTP/1.1" 200 50ms',
            '1779537600000 "GET /health HTTP/1.1" 200 50ms',
        ]

        for line in lines:
            with self.subTest(line=line):
                parsed = parse_line(line, 10)
                self.assertTrue(parsed.parsed)
                self.assertIsNotNone(parsed.timestamp)
                self.assertNotIn("timestamp_parse_failure", parsed.anomalies)

    def test_normalizes_response_time_units_to_ms(self) -> None:
        cases = {
            '"GET /x HTTP/1.1" 200 2s': 2000.0,
            '"GET /x HTTP/1.1" 200 125ms': 125.0,
            '"GET /x HTTP/1.1" 200 512 87': 87.0,
        }

        for line, expected_ms in cases.items():
            with self.subTest(line=line):
                parsed = parse_line(line, 11)
                self.assertTrue(parsed.parsed)
                self.assertEqual(parsed.response_time_ms, expected_ms)

    def test_counts_missing_status_without_rejecting_request(self) -> None:
        parsed = parse_line('"GET /missing HTTP/1.1" - 25ms', 12)

        self.assertTrue(parsed.parsed)
        self.assertIsNone(parsed.status_code)
        self.assertIn("missing_status", parsed.anomalies)


if __name__ == "__main__":
    unittest.main()
