"""Run the AI agent tool scenarios and write reviewable evidence."""

import argparse
import hashlib
import json
from http.client import HTTPException
from pathlib import Path

from alcovia.store import source

from .benchmark import run_benchmark
from .probe import evaluate
from .scenarios import SCENARIOS

ROOT = Path(__file__).resolve().parents[1]


def fingerprint():
    digest = hashlib.sha256()
    for pattern in (
        "alcovia/*.py",
        "data/*.json",
        "evaluation/*.py",
        "evaluation/report.html",
        "pyproject.toml",
        "uv.lock",
    ):
        for path in sorted(ROOT.glob(pattern)):
            digest.update(path.relative_to(ROOT).as_posix().encode())
            digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()[:12]


def summary(cases):
    steps = [s for case in cases for s in case["steps"]]
    refusals = [s for s in steps if s["expected"] != "ok"]
    return (
        f"{sum(c['passed'] for c in cases)}/{len(cases)} scenarios passed · "
        f"{len(steps)} calls across {len({s['tool'] for s in steps})} tools · "
        f"{sum(s['matched'] for s in refusals)}/{len(refusals)} expected refusals matched"
    )


def markdown(report):
    """Keep machine-specific timings out of the versioned snapshot."""
    cases = report["cases"]
    rows = []
    for case in cases:
        result = "Pass" if case["passed"] else "**Fail**"
        rows.append(f"| {case['group']} | {case['title']} | {result} | {case['observed']} |")
    table = "\n".join(rows)
    return f"""# {report["title"]}

**{summary(cases)}**

These [scripted scenarios](../evaluation/scenarios.py) exercise the local FastAPI service.
They measure tool behavior. They do not evaluate a language model or Alcovia’s hidden tests.

| Area | Scenario | Result | Observed |
| --- | --- | --- | --- |
{table}

## Reproduce the results

```sh
uv run --locked python -m evaluation --benchmark
```

Open `reports/agent-evaluation.html` locally for the questions, expectations and reasons behind
each decision. The same run writes structured evidence to `reports/agent-evaluation.json`.

Each scenario starts with a reset in a temporary directory. Checks compare the public outcome,
the private decision code and scenario-specific facts. A correct refusal counts as a pass.
A failed check returns a nonzero exit status.

The [decision callback](../alcovia/main.py) receives only the tool name, outcome and reason code.
The public API and the action log omit these diagnostics.

The optional [HTTP benchmark](../evaluation/benchmark.py) compares one client with eight on
one local worker. Each run excludes 40 warmup requests, resets state and measures 1,000 requests.
It checks responses and logged receipts. Timings depend on the machine and appear only in the local reports.

Dataset clock `{report["clock"]}` · Source and data fingerprint `{report["fingerprint"]}`
"""


def write_reports(directory, report):
    directory.mkdir(parents=True, exist_ok=True)
    base = directory / "agent-evaluation"
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    template = (ROOT / "evaluation/report.html").read_text(encoding="utf-8")
    html = template.replace("__REPORT_JSON__", payload.replace("<", r"\u003c"))
    base.with_suffix(".html").write_text(html, encoding="utf-8")
    base.with_suffix(".json").write_text(payload + "\n", encoding="utf-8")
    base.with_suffix(".md").write_text(markdown(report), encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=Path("reports"))
    parser.add_argument(
        "--benchmark", action="store_true", help="Include loopback HTTP measurements."
    )
    args = parser.parse_args(argv)
    cases = evaluate(SCENARIOS)
    benchmark = None
    benchmark_error = None
    if args.benchmark:
        try:
            benchmark = run_benchmark()
        except (OSError, HTTPException, RuntimeError, ValueError, KeyError, TypeError) as exc:
            benchmark_error = f"Local benchmark could not finish ({type(exc).__name__})."
            print("FAIL", benchmark_error)
    passed = (
        bool(cases)
        and all(c["passed"] for c in cases)
        and not benchmark_error
        and (benchmark is None or benchmark["passed"])
    )
    report = {
        "title": "AI agent evaluation",
        "clock": source("meta")["now"],
        "fingerprint": fingerprint(),
        "cases": cases,
        "benchmark": benchmark,
        "benchmark_error": benchmark_error,
        "passed": passed,
    }
    write_reports(args.output_dir, report)
    for case in cases:
        if not case["passed"]:
            print(f"FAIL  {case['title']} — {case['observed']}")
    print(summary(cases))
    if benchmark:
        for run in benchmark["runs"]:
            print(
                "PASS" if run["passed"] else "FAIL",
                f"{run['clients']} client(s) · "
                f"{run['throughput_rps']} req/s · p95 {run['latency_ms']['p95']} ms · "
                f"{run['errors']} errors",
            )
    print(args.output_dir / "agent-evaluation.html")
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
