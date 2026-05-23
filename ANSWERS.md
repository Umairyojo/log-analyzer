# Assessment Answers

## 1. How to run

From a fresh machine with Python 3.11+:

```bash
python --version
To generate sample logs:
    python scripts/generate_sample_logs.py --output sample_logs/sample.log --lines 10000
To analyze logs:
    python -m log_analyzer sample_logs/sample.log
python -m unittest discover
```

No dependency installation is required because the project uses only the Python standard library.

## 2. Stack choice

I selected a Python 3.11+ CLI because this task is file-processing heavy, easy to evaluate from a terminal, and benefits from standard-library support for `argparse`, `json`, `datetime`, `collections`, and `unittest`. A CLI also avoids unnecessary setup, runs on a fresh machine, and can stream large files line by line.

A worse choice would be a heavy web app. It would add routing, frontend code, browser testing, static assets, and deployment concerns that do not improve the core log-analysis problem. For a 48-hour assessment, that would reduce time spent on parser resilience, correctness, tests, and documentation.

## 3. One real edge case

Edge case: key-value text logs such as:

```text
2026-05-23 12:00:00 level=INFO method=PATCH path=/api/users/42 status=200 response_time=118
```

Handled in `log_analyzer/parser.py` at line 238 and line 271.

Without this handling, the generic request regex can misread `method=PATCH path=/api/users/42` as if the endpoint were `path=/api/users/42`. That would pollute endpoint rankings and slow-endpoint averages with the wrong endpoint value.

## 4. AI usage

I used Codex/ChatGPT during development in these places:

- Planning: asked for a small assessment-ready project plan; it helped break the work into parser, analyzer, reporter, CLI, generator, tests, and docs.
- Scaffolding: asked it to create the requested Python package structure and commit-sized milestones; it produced the initial file layout.
- Parser design: asked for resilient parsing ideas for mixed text logs, JSON logs, timestamps, response times, missing statuses, malformed lines, and stack traces; it helped shape the parser rules.
- Tests: asked for edge-case coverage; it helped create tests for normal lines, JSON lines, blank lines, malformed lines, timestamp variations, response-time variations, missing status, and analyzer summaries.
- Documentation/review: asked it to review the project against the assessment requirements; it helped produce the README, ANSWERS.md, and final verification checklist.

One thing manually changed/improved from the initial output was the key-value text log handling. Tests exposed that `method=PATCH path=/...` could be parsed incorrectly, so I tightened the parser and added a regression test to protect the behavior.

## 5. Honest gap

The main limitation is that text-log parsing is heuristic. It supports common request patterns, key-value fields, multiple timestamp formats, and common response-time formats, but there will always be proprietary log formats that need custom field mapping.

With one more day, I would add an optional configuration file for field aliases and parsing preferences, plus more fixture-based tests from real server formats such as Nginx, Apache, Gunicorn, and application JSON logs.
