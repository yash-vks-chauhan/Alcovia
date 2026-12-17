"""Measure one local Uvicorn worker through persistent loopback HTTP connections."""

import argparse
import json
import os
import platform
import socket
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing, contextmanager
from http.client import HTTPConnection, HTTPException
from math import ceil
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from time import perf_counter, sleep

import fastapi
import uvicorn

from alcovia.main import create_app
from alcovia.store import source

HOST = "127.0.0.1"
RECEIPTS = {"log_feedback": ("feedback", "feedback_id"), "escalate_to_coach": ("task", "task_id")}


@contextmanager
def _server(journal):
    # Bind once and hand the same socket to Uvicorn. No configurable or reused target.
    with socket.socket() as listener:
        listener.bind((HOST, 0))
        config = uvicorn.Config(
            create_app(journal), log_config=None, ws="none", http="h11", loop="asyncio", workers=1
        )
        server = uvicorn.Server(config)
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            deadline = perf_counter() + 10
            while not server.started:
                if not thread.is_alive() or perf_counter() >= deadline:
                    raise RuntimeError("Local worker did not start.")
                sleep(0.01)
            yield listener.getsockname()[1]
        finally:
            server.should_exit = True
            thread.join(timeout=10)
            if thread.is_alive():
                raise RuntimeError("Local worker did not stop.")


def _workload():
    samples = {s["tool"]: s for s in source("sample_calls")}

    def case(tool, request=None, expected=None):
        sample = samples[tool]
        body = json.dumps(request or sample["request"]).encode()
        return tool, body, expected or sample["response"]

    family = {**samples["list_sessions"]["request"], "role": "parent", "caller_id": "P001"}
    unrelated = {**family, "caller_id": "P007", "args": {"student_id": "ST012"}}
    cancelled = {
        "caller_id": "P005",
        "role": "parent",
        "args": {"session_id": "S009", "new_datetime": "2026-12-28T17:30:00+05:30"},
    }
    # The same ten calls repeat in each phase. Successful writes leave the read fixtures stable.
    return [
        case("list_students"),
        case("get_roadmap"),
        case("list_sessions"),
        case("list_sessions", unrelated, "forbidden"),
        case("log_feedback"),
        case("get_progress"),
        case("search_faqs"),
        case("list_sessions", family),
        case("reschedule_session", cancelled, "invalid_request"),
        case("escalate_to_coach"),
    ]


def _check(tool, expected, actual):
    if isinstance(expected, str):
        message = actual["error"]["message"]
        refusal = {"ok": False, "error": {"code": expected, "message": message}}
        if isinstance(message, str) and message.strip() and actual == refusal:
            return "refusals", None
    elif tool in RECEIPTS:
        group, field = RECEIPTS[tool]
        receipt = actual["data"][group][field]
        template = {**expected["data"][group], field: receipt}
        if (
            isinstance(receipt, str)
            and receipt
            and actual == {"ok": True, "data": {group: template}}
        ):
            return "writes", receipt
    elif actual == expected:
        return "reads", None
    return "errors", None


def _send(connection, case):
    tool, body, expected = case
    start = perf_counter()
    try:
        connection.request("POST", "/tools/" + tool, body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        raw = response.read()
        # Time through the last byte, excluding local validation.
        ms = (perf_counter() - start) * 1000
        if response.status == 200:
            return ms, *_check(tool, expected, json.loads(raw))
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        connection.close()
    return (perf_counter() - start) * 1000, "errors", None


def _percentiles(durations):
    values = sorted(durations)
    return {f"p{p}": round(values[ceil(len(values) * p / 100) - 1], 3) for p in (50, 95, 99)}


def _phase(port, journal, clients, requests, warmup):
    cycle = _workload()
    with ExitStack() as stack:
        connections = [
            stack.enter_context(closing(HTTPConnection(HOST, port, timeout=10)))
            for _ in range(clients)
        ]
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=clients))

        def batch(count):
            barrier = Barrier(clients, timeout=10)

            def worker(index):
                barrier.wait()
                indices = range(index * count // clients, (index + 1) * count // clients)
                return [_send(connections[index], cycle[i % len(cycle)]) for i in indices]

            return [item for group in pool.map(worker, range(clients)) for item in group]

        if any(kind == "errors" for _, kind, _ in batch(warmup)):
            raise RuntimeError("Warmup returned unexpected results.")
        connections[0].request("POST", "/reset")
        reset = connections[0].getresponse()
        if (
            reset.status != 200
            or json.loads(reset.read()) != {"ok": True, "data": {}}
            or journal.read_bytes()
        ):
            raise RuntimeError("Local reset failed.")
        start = perf_counter()
        results = batch(requests)
        elapsed = perf_counter() - start

    timings, kinds, receipts = zip(*results, strict=True)
    counts = Counter(kinds)
    events = [json.loads(line) for line in journal.read_text(encoding="utf-8").splitlines()]
    logged = set()
    for event in events:
        group, field = RECEIPTS[event["tool"]]
        logged.add(event["result"][group][field])
    consistent = len(events) == len(logged) == counts["writes"] and logged == set(receipts) - {None}
    return {
        "clients": clients,
        "requests": len(results),
        "reads": counts["reads"],
        "refusals": counts["refusals"],
        "writes": counts["writes"],
        "errors": counts["errors"],
        "logged_actions": len(events),
        "elapsed_seconds": round(elapsed, 6),
        "throughput_rps": round(requests / elapsed, 2),
        "latency_ms": _percentiles(timings),
        "passed": counts["errors"] == 0 and consistent,
    }


def run_benchmark(requests=1000, warmup=40, clients=8):
    """Run a sequential baseline, then the same mix from concurrent clients."""
    if not 2 <= clients <= 64 or requests < max(10, clients) or warmup < 0:
        raise ValueError(
            "Use 2–64 clients, at least 10 requests and one per client, and nonnegative warmup."
        )
    with TemporaryDirectory() as tmp:
        journal = Path(tmp) / "actions_log.jsonl"
        with _server(journal) as port:
            runs = [_phase(port, journal, n, requests, warmup) for n in (1, clients)]
    return {
        "environment": {
            "python": platform.python_version(),
            "os": f"{platform.system()} {platform.release()}",
            "machine": platform.machine(),
            "cpu_count": os.cpu_count() or 1,
            "fastapi": fastapi.__version__,
            "uvicorn": uvicorn.__version__,
        },
        "parameters": {"requests": requests, "warmup": warmup, "clients": clients, "workers": 1},
        "runs": runs,
        "passed": all(r["passed"] for r in runs),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=int, default=1000, help="Measured requests per phase.")
    parser.add_argument("--warmup", type=int, default=40, help="Discarded requests per phase.")
    parser.add_argument("--clients", type=int, default=8, help="Concurrent clients in phase two.")
    parser.add_argument("--json", type=Path, help="Save aggregate measurements as JSON.")
    args = parser.parse_args(argv)
    if args.json and args.json.resolve().name == "actions_log.jsonl":
        parser.error("Choose a report file separate from the service journal.")
    try:
        report = run_benchmark(args.requests, args.warmup, args.clients)
        if args.json:
            args.json.parent.mkdir(parents=True, exist_ok=True)
            args.json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    except (ValueError, OSError, RuntimeError, HTTPException, KeyError, TypeError) as exc:
        parser.exit(
            1, f"Benchmark failed ({type(exc).__name__}). Check arguments and local resources.\n"
        )
    print("Loopback HTTP | one worker |", args.warmup, "warmup calls excluded per phase")
    print("  ".join(f"{k}={v}" for k, v in report["environment"].items()))
    for row in report["runs"]:
        status = "PASS" if row["passed"] else "FAIL"
        print(
            f"{status}  {row['clients']} client(s) | {row['requests']} requests | "
            f"{row['reads']} reads | {row['refusals']} expected refusals | "
            f"{row['writes']} writes | {row['logged_actions']} logged | {row['errors']} errors"
        )
        print(
            f"  {row['throughput_rps']} req/s over {row['elapsed_seconds']} s | "
            + "  ".join(f"{k}={v} ms" for k, v in row["latency_ms"].items())
        )
    return int(not report["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
