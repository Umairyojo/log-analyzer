# Log Analyzer

Dev Weekends Fellowship 2026 technical assessment project.

`log_analyzer` is a Python CLI tool that reads a server log file path, streams the file line by line, and prints a practical terminal report for on-call debugging.

## Why This Is Useful

During an incident, logs are often messy: mixed timestamp formats, JSON lines beside text logs, missing status codes, stack traces, blank lines, and inconsistent response-time fields. This tool gives a fast summary of what matters:

- how much of the file was parseable
- which methods, statuses, and endpoints appear most often
- where 4xx and 5xx errors are concentrated
- which individual requests and endpoints are slowest
- which format issues may make the log unreliable

The analyzer does not load the whole file into memory, so it remains suitable for large logs.

## Fresh Machine Setup

Requirements:

- Python 3.11 or newer
- No third-party packages

Check Python:

```bash
python --version
```

## Generate Sample Logs

```bash
python scripts/generate_sample_logs.py --output sample.log --lines 10000
```

The generated file includes normal text logs, JSON logs, leading whitespace, multiple timestamp formats, epoch timestamps, response times in milliseconds/seconds/bare numbers, missing status codes, quoted user agents/referrers, blank lines, malformed lines, and stack trace-like noise.

## Run Analyzer

```bash
python -m log_analyzer sample.log
```

You can pass any log file path:

```bash
python -m log_analyzer path/to/server.log
```

## Run Tests

```bash
python -m unittest discover
```

## Example Output

```text
Log Analyzer Report
===================

Processing Summary
------------------
Total lines processed                 10000
Successfully parsed lines             8694
Malformed/skipped lines               895
Blank lines                           411
JSON lines parsed                     1786
Missing status count                  824
Timestamp parse failure count         431
Response-time parse failure count     111

HTTP Method Distribution
------------------------
GET     1812
POST    1744
PUT     1731
PATCH   1716
DELETE  1691

4xx and 5xx Error Summary
--------------------------
4xx client errors: 2477
5xx server errors: 1801
```

The exact numbers depend on the generated sample data and input file.

## Malformed Input Handling

The parser never raises for a bad line. Each line becomes one of:

- parsed request data
- blank line
- malformed/skipped line

Missing or invalid fields are counted as anomalies instead of being silently ignored. Examples include `missing_status`, `timestamp_parse_failure`, `response_time_parse_failure`, `json_parse_failure`, and `malformed_line`.

## Project Structure

```text
log_analyzer/
  __init__.py
  __main__.py
  cli.py
  parser.py
  analyzer.py
  reporter.py

scripts/
  generate_sample_logs.py

tests/
  __init__.py
  test_parser.py
  test_analyzer.py
```
