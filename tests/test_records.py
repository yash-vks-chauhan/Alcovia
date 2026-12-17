import pytest

from alcovia.store import source


def test_missing_plan_and_empty_progress_are_distinct(call):
    assert call("get_roadmap", "P015", student_id="ST015")["error"]["code"] == "not_found"
    assert call("get_progress", "P015", student_id="ST015")["data"]["entries"] == []


def test_preserve_conflicting_sources_as_dated_evidence(call):
    plan = call("get_roadmap", "P002", student_id="ST002")["data"]
    progress = call("get_progress", "P002", student_id="ST002")["data"]["entries"]
    assert plan["goals"][0]["milestones"][1]["status"] == "done"
    assert progress[-1]["date"] > plan["updated_at"]
    assert "pending" in progress[-1]["text"]


@pytest.mark.parametrize(
    "sid,day,log_id",
    [
        ("ST002", "2026-12-17", "L006"),
        ("ST003", "2026-11-02", "L010"),
        ("ST006", "2026-12-07", "L023"),
        ("ST011", "2026-11-09", "L042"),
    ],
)
def test_known_storage_irregularities_and_inclusive_range(call, sid, day, log_id):
    entries = call("get_progress", sid, student_id=sid, **{"from": day, "to": day})["data"][
        "entries"
    ]
    assert log_id in {row["log_id"] for row in entries}
    for row in entries:
        assert row["date"] == day and row["student_id"] == sid
        assert "logged_by" not in row


@pytest.mark.parametrize(
    "bounds",
    [
        {"from": "2026-12-19", "to": "2026-12-01"},
        {"to": "2026-02-30"},
        {"from": "03/04/2026"},
    ],
)
def test_bad_ranges(call, bounds):
    assert (
        call("get_progress", "P001", student_id="ST001", **bounds)["error"]["code"]
        == "invalid_request"
    )


def test_real_time_beats_stale_status_and_duplicates(call):
    def ids(sid, status):
        rows = call("list_sessions", sid, student_id=sid, status=status)["data"]["sessions"]
        assert [row["start"] for row in rows] == sorted(row["start"] for row in rows)
        return [row["session_id"] for row in rows]

    assert "S006" in ids("ST002", "past")
    assert "S006" not in ids("ST002", "upcoming")
    assert "S009" not in ids("ST004", "upcoming")
    assert ids("ST012", "past").count("S057") == 1
    assert ids("ST007", "upcoming")[0] == "S007"


@pytest.mark.parametrize(
    "query,expected",
    [
        ("How many times can I move a session?", "F017"),
        ("RESCHEDULING", "F017"),
        ("refund policy", "F018"),
        ("Can I get my money back?", "F018"),
        ("How can I switch mentors?", "F010"),
        ("workshop timings", "F009"),
        ("what is the sibling discount", "F015"),
        ("winter break", "F016"),
        ("how do I pay?", "F014"),
        ("support hours", "F022"),
    ],
)
def test_latest_relevant_policy(call, query, expected):
    results = call("search_faqs", "ST003", query=query)["data"]["results"]
    assert results[0]["faq_id"] == expected
    assert not {"F002", "F003", "F020", "F021"}.intersection(row["faq_id"] for row in results)


def test_all_published_questions_use_newest_visible_answer(call):
    for item in source("faqs"):
        matches = call("search_faqs", "C03", query=item["question"])["data"]["results"]
        assert len(matches) == 1
        assert matches[0]["updated_at"] >= item["updated_at"]
        assert matches[0]["question"] == item["question"]


@pytest.mark.parametrize("caller", ["P008", "ST007"])
@pytest.mark.parametrize(
    "query",
    ["What is the escalation SLA?", "retention discount", "pizza delivery", "programme cost"],
)
def test_never_guess_an_unavailable_answer(call, caller, query):
    response = call("search_faqs", caller, query=query)
    assert response["error"]["code"] == "not_found"
    assert "internal" not in str(response)


@pytest.mark.parametrize(
    "query,expected",
    [
        ("What is Alcovia's refund policy?", "F018"),
        ("Change my mentor session time", "F017"),
        ("How often do parents get reports?", "F007"),
        ("How long before a session can I reschedule?", "F017"),
        ("What is Alcovia's escalation SLA?", None),
        ("What is Alcovia's price?", None),
        ("What is the price of workshops?", None),
        ("Are siblings allowed to meet my coach?", None),
    ],
)
def test_context_words_do_not_substitute_for_intent(call, query, expected):
    answer = call("search_faqs", "P009", query=query)
    if expected:
        assert [faq["faq_id"] for faq in answer["data"]["results"]] == [expected]
    else:
        assert answer["error"]["code"] == "not_found"


def test_ask_which_policy_instead_of_guessing(call):
    result = call("search_faqs", "P009", query="Tell me about payment methods and refunds")
    assert result["error"]["code"] == "needs_clarification"
