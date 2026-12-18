"""The website's own routes. Everything else it does goes through the eight tools."""

import gzip
import posixpath
import re
import shutil
import subprocess
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from alcovia import website
from alcovia.main import create_app

ROOT = Path(__file__).parent.parent
SITE = ROOT / "web"
LANDS = ("north", "south", "west", "range")
SNEHA = "S032"  # Kabir's session on Friday 25 December, visible to P004, ST005 and C01.


@pytest.fixture
def times(client):
    def post(caller, **args):
        role = {"S": "teen", "C": "coach", "P": "parent"}[caller[0]]
        body = {"caller_id": caller, "role": role, "args": args}
        response = client.post("/site/open-times", json=body)
        assert response.status_code == 200
        return response.json()

    return post


def test_page_and_every_file_it_names_are_served(client):
    page = client.get("/")
    assert page.headers["content-type"].startswith("text/html")
    assert "<title>Alcovia</title>" in page.text
    assert client.head("/").headers["content-length"] == str(len(page.content))
    named = set(re.findall(r'(?:href|src)="([^"#][^"]*)"', page.text))
    assert named
    for path in (SITE / "assets").rglob("*"):
        if path.suffix not in {".js", ".css"} or path.parent.name == "vendor":
            continue
        folder = path.parent.relative_to(SITE).as_posix()
        refers = r"""from '([^']+)'""" if path.suffix == ".js" else r"url\(([^)]+)\)"
        for target in re.findall(refers, path.read_text(encoding="utf-8")):
            named.add(posixpath.normpath(posixpath.join(folder, target)))
    # Spellings must match exactly. A Mac forgives a wrong capital letter; the Linux container won't.
    assert named <= {path.relative_to(SITE).as_posix() for path in SITE.rglob("*")}
    for url in named:
        assert client.get(f"/{url}").status_code == 200, url


def test_page_runs_only_its_own_files(client):
    page = client.get("/")
    assert page.headers["content-security-policy"] == website.POLICY
    assert "unsafe" not in website.POLICY
    assert not re.search(r"<style|<script(?![^>]*\ssrc=)|\sstyle=|\son\w+=", page.text)


def test_each_landscape_is_complete(client):
    endings = (".json", ".webp", "-small.webp", "-snow.jpg")
    on_disk = {path.name for path in (SITE / "assets/land").iterdir()}
    assert on_disk == {f"{name}{ending}" for name in LANDS for ending in endings}
    for name in LANDS:
        land = client.get(f"/assets/land/{name}.json").json()
        assert len(land["trails"]) == (5 if name == "range" else 2)
        for ending in endings:
            assert client.get(f"/assets/land/{name}{ending}").status_code == 200


def test_files_are_sent_as_what_they_are(client):
    for url, kind in {
        "main.js": "text/javascript",
        "style.css": "text/css",
        "fonts/mona-sans.woff2": "font/woff2",
        "land/north.webp": "image/webp",
        "stills/icon.svg": "image/svg+xml",
    }.items():
        headers = client.get(f"/assets/{url}").headers
        assert headers["content-type"].startswith(kind), url
        assert headers["x-content-type-options"] == "nosniff"


def test_text_is_compressed_and_pictures_are_left_alone(client):
    script = client.get("/assets/main.js")
    assert script.headers["content-encoding"] == "gzip"
    assert script.headers["cache-control"] == "no-cache"
    picture = client.get("/assets/stills/mountain.jpg")
    assert "content-encoding" not in picture.headers
    with client.stream("GET", "/assets/vendor/three.module.min.js") as reply:
        sent = b"".join(reply.iter_raw())
    original = (SITE / "assets/vendor/three.module.min.js").read_bytes()
    assert gzip.decompress(sent) == original
    assert len(sent) < len(original) / 2


def test_unchanged_files_are_not_sent_twice(client):
    for url in ("/", "/assets/style.css"):
        first = client.get(url)
        again = client.get(url, headers={"If-None-Match": first.headers["etag"]})
        assert again.status_code == 304
        assert again.headers["cache-control"] == "no-cache"


def test_files_outside_the_site_stay_private(client):
    for url in ("/assets/../index.html", "/assets/%2e%2e/%2e%2e/pyproject.toml", "/data/meta.json"):
        assert client.get(url).status_code == 404


def test_published_tool_schema_is_unchanged(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert set(paths) == {"/tools", "/tools/{tool_name}", "/reset"}


def test_service_runs_without_the_website(journal, monkeypatch, tmp_path):
    monkeypatch.setattr(website, "SITE", tmp_path / "missing")
    with TestClient(create_app(journal)) as client:
        assert client.get("/").status_code == 404
        assert len(client.get("/tools").json()) == 8


def test_view_as_lists_all_identities_without_contact_details(client, call):
    data = client.get("/site/people").json()["data"]
    assert data["now"] == "2026-12-21T10:00:00+05:30"
    assert len(data["people"]) == 33
    for person in data["people"]:
        assert set(person) == {"id", "role", "name"}
        assert person["name"] == " ".join(person["name"].split())
        assert call("list_students", person["id"])["ok"]


def test_offered_times_are_exactly_those_the_tool_accepts(client, call, times):
    offered = times("P004", session_id=SNEHA)["data"]
    assert offered["moves_left"] == 3
    slots = {(day["date"], time) for day in offered["days"] for time in day["times"]}
    assert slots
    for ahead in range(website.DAYS_AHEAD + 1):
        day = (date(2026, 12, 21) + timedelta(days=ahead)).isoformat()
        for time in website.STARTS:
            args = {"session_id": SNEHA, "new_datetime": f"{day}T{time}:00+05:30"}
            accepted = call("reschedule_session", "P004", **args)["ok"]
            assert accepted == ((day, time) in slots), (day, time)
            if accepted:
                client.post("/reset")


def test_moves_left_counts_down_to_a_refusal(call, times):
    for day, left in (("27", 2), ("28", 1), ("24", 0)):
        moved = call(
            "reschedule_session",
            "P004",
            session_id=SNEHA,
            new_datetime=f"2026-12-{day}T18:00:00+05:30",
        )
        assert moved["ok"]
        answer = times("P004", session_id=SNEHA)
        if left:
            assert answer["data"]["moves_left"] == left
    assert answer["error"]["code"] == "invalid_request"
    assert "three moves" in answer["error"]["message"]


def test_unknown_and_inaccessible_sessions_look_the_same(times):
    unknown, foreign = times("P004", session_id="S999"), times("P004", session_id="S001")
    assert unknown == foreign
    assert unknown["error"]["code"] == "forbidden"
    assert times("P999", session_id=SNEHA)["error"]["code"] == "forbidden"


def test_open_times_rejects_bad_arguments(client, times):
    for args in ({}, {"session_id": 32}, {"session_id": SNEHA, "date": "2026-12-25"}):
        assert times("P004", **args)["error"]["code"] == "invalid_request"
    assert client.post("/site/open-times", json={}).json()["error"]["code"] == "invalid_request"


def test_sessions_that_start_too_soon_offer_nothing(call, times):
    soon = [
        (coach, session["session_id"])
        for coach in ("C01", "C02", "C03")
        for student in call("list_students", coach)["data"]["students"]
        for session in call(
            "list_sessions", coach, student_id=student["student_id"], status="upcoming"
        )["data"]["sessions"]
        if session["start"] < "2026-12-21T22:00"
    ]
    assert soon
    for coach, session_id in soon:
        assert "12 hours" in times(coach, session_id=session_id)["error"]["message"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not installed")
@pytest.mark.parametrize("zone", ["Asia/Kolkata", "America/Los_Angeles", "Pacific/Auckland"])
def test_sentences_read_the_same_in_every_time_zone(zone):
    run = subprocess.run(
        ["node", "--test", "tests/website.test.mjs"],
        check=False,
        cwd=ROOT,
        env={"PATH": str(Path(shutil.which("node")).parent), "TZ": zone},
        capture_output=True,
        text=True,
    )
    assert run.returncode == 0, run.stdout + run.stderr
