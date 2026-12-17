"""Verify measurements and isolation without machine-specific speed thresholds."""

import json

import pytest

from evaluation import benchmark


def test_measures_both_phases_in_isolation(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    demo = tmp_path / "actions_log.jsonl"
    demo.write_text("This journal belongs to another service.\n")
    addresses = set()
    real_connection = benchmark.HTTPConnection

    def local_connection(host, port, **kwargs):
        addresses.add((host, port))
        return real_connection(host, port, **kwargs)

    monkeypatch.setattr(benchmark, "HTTPConnection", local_connection)
    path = tmp_path / "reports" / "result.json"
    args = ["--requests", "30", "--warmup", "10", "--clients", "3", "--json", str(path)]
    assert benchmark.main(args) == 0
    assert demo.read_text() == "This journal belongs to another service.\n"
    assert len(addresses) == 1
    host, port = addresses.pop()
    assert host == "127.0.0.1" and port > 0 and port != 8000
    report = json.loads(path.read_text())
    assert report["passed"] is True
    assert report["parameters"] == {"requests": 30, "warmup": 10, "clients": 3, "workers": 1}
    assert all(report["environment"].values())
    assert [run["clients"] for run in report["runs"]] == [1, 3]
    for run in report["runs"]:
        assert run["passed"] and run["errors"] == 0
        assert run["requests"] == 30 and run["reads"] == 18 and run["refusals"] == 6
        assert run["writes"] == run["logged_actions"] == 6
        assert run["throughput_rps"] == pytest.approx(30 / run["elapsed_seconds"], rel=0.001)
        latency = run["latency_ms"]
        assert 0 < latency["p50"] <= latency["p95"] <= latency["p99"]
    output = capsys.readouterr().out + path.read_text()
    for private in (
        "caller_id",
        "student_id",
        "P007",
        "ST012",
        "summary",
        "feedback_id",
        str(tmp_path),
    ):
        assert private not in output


def test_wrong_answer_fails_the_measurement(monkeypatch, tmp_path):
    cycle = benchmark._workload()
    name, body, _ = cycle[0]
    cycle[0] = name, body, {"ok": True, "data": {"students": []}}
    monkeypatch.setattr(benchmark, "_workload", lambda: cycle)
    path = tmp_path / "incorrect.json"
    assert benchmark.main(["--requests", "10", "--warmup", "0", "--json", str(path)]) == 1
    report = json.loads(path.read_text())
    assert report["passed"] is False
    assert all(not r["passed"] and r["errors"] == 1 for r in report["runs"])


def test_nearest_rank_percentiles():
    assert benchmark._percentiles(range(100, 0, -1)) == {"p50": 50, "p95": 95, "p99": 99}


@pytest.mark.parametrize("options", [{"clients": 1}, {"requests": 0}, {"warmup": -1}])
def test_reject_invalid_benchmark_parameters(options):
    with pytest.raises(ValueError):
        benchmark.run_benchmark(**options)


def test_never_write_report_over_demo_log(tmp_path):
    journal = tmp_path / "actions_log.jsonl"
    with pytest.raises(SystemExit) as result:
        benchmark.main(["--json", str(journal)])
    assert result.value.code != 0 and not journal.exists()
