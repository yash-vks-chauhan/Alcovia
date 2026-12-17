"""Conservative question matching for a small, versioned FAQ catalogue."""

import re

from .contracts import ToolError

# Match the intent of a question, not incidental words like "session" or "coach".
# Each pattern applies to both stored questions and user paraphrases.
TOPICS = {
    "overview": r"^what (?:is|s) (?:the )?alcovia(?: program(?:me)?)?$|age (?:range|group|limit)|who (?:can join|is eligible)",
    "reschedule": r"reschedul\w*|rebook\w*|(?:move|shift|postpone)\b.*(?:sessions?|class)|change .*\b(?:time|slot|date)\b|notice period",
    "refund": r"refund\w*|money back",
    "duration": r"how long.*(?:session|check in)\w*|session (?:duration|length)|how many minutes.*session|duration of .*session",
    "absence": r"miss(?:ed|ing|es)?\b.*session\w*|no show",
    "contact": r"(?:contact|reach|message|speak to|talk to)\b.*coach|coach repl\w*",
    "reports": r"(?:progress|monthly|parent) reports?|parents?\b.*(?:updates?|reports?|progress)",
    "download": r"(?:download|install)\w*.*app|app (?:link|download)",
    "workshops": r"^workshops?$|(?:when|time|schedule|often|days?)\b.*workshops?|workshops? (?:held|times?|timings?|schedule|date\w*|days?)",
    "mentor": r"(?:switch|change|replace)\b.*mentors?|(?:different|new) mentor",
    "pause": r"paus\w*|put .*on hold|exam break|take a break",
    "roadmap": r"road ?maps?",
    "progress": r"progress\b.*(?:track\w*|measur\w*)|(?:track\w*|measur\w*)\b.*progress",
    "payment": r"payment (?:methods?|options?|modes?)|how (?:to|(?:can|do) (?:i|we)) pay|instal+ments?|upi|credit cards?",
    "sibling": r"siblings? (?:discounts?|offers?)|second child|family discount|discount\w*\b.*siblings?|^discounts?$",
    "break": r"winter break|winter holidays?|year end break",
    "privacy": r"(?:student )?data (?:protect\w*|privacy|safe\w*)|privacy|who (?:can see|can access|has access)",
    "retention": r"retention|renewal discounts?|discount\b.*(?:renewal|coach)",
    "escalation": r"escalation\w*|sla",
    "support": r"support hours|whatsapp\b.*(?:hours|time|open|available)|support\b.*(?:open|available)",
    "certificate": r"certificat\w*|portfolio",
    "university": r"universit\w*|college\w*|admissions?",
}


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def topics(text):
    found = {
        name for name, pattern in TOPICS.items() if re.search(r"\b(?:" + pattern + r")\b", text)
    }
    # "Change my mentor session time" is a move, not a request for a new mentor.
    if "reschedule" in found:
        found -= {"mentor", "duration"}
    return found


def search(rows, query, role):
    current = {}
    for row in rows:
        if row["audience"] != "all" and not (role == "coach" and row["audience"] == "internal"):
            continue
        question = normalize(row["question"])
        if question not in current or row["updated_at"] > current[question]["updated_at"]:
            current[question] = row

    text = normalize(query)
    if text in current:
        matches = [current[text]]
    else:
        requested = topics(text)
        matches = [row for question, row in current.items() if requested & topics(question)]
        if len(matches) > 1:
            raise ToolError("needs_clarification", "Ask which programme question to answer first.")
    if not matches:
        raise ToolError("not_found", "No published answer is available. Do not guess.")
    return [
        {
            "faq_id": row["faq_id"],
            "question": row["question"],
            "answer": row["answer"],
            "updated_at": row["updated_at"],
        }
        for row in matches
    ]
