"""Conservative question matching for a small, versioned FAQ catalogue."""

import re

from .contracts import ToolError

# Match the intent of a question, not incidental words like "session" or "coach".
# Each pattern applies to both stored questions and user paraphrases.
TOPICS = (
    r"what (?:is|s) (?:the )?alcovia|age (?:range|group|limit)|who (?:can join|is eligible)",
    r"reschedul\w*|rebook\w*|(?:move|shift|postpone)\b.*session\w*|change .*\b(?:time|slot|date)\b|notice",
    r"refund\w*|money back",
    r"how long.*(?:session|check in)\w*|duration|session length|how many minutes",
    r"miss(?:ed|ing|es)?\b.*session\w*|no show",
    r"(?:contact|reach|message|speak to|talk to)\b.*coach|coach repl\w*",
    r"(?:progress|monthly|parent) reports?\b|parents?\b.*(?:updates?|progress)",
    r"download\w*|install\w*|app link",
    r"workshops?",
    r"(?:switch|change|replace)\b.*mentors?|(?:different|new) mentor",
    r"paus\w*|put .*on hold|exam break",
    r"road ?maps?",
    r"progress\b.*(?:track\w*|measur\w*)|(?:track\w*|measur\w*)\b.*progress",
    r"payment (?:methods?|options?|modes?)|how (?:can|do) (?:i|we) pay|instal+ments?|upi|credit cards?",
    r"siblings?|second child|family discount",
    r"winter break|winter holidays?|year end break",
    r"(?:student )?data (?:protect\w*|privacy|safe\w*)|privacy|who (?:can see|can access|has access)",
    r"retention|renewal discounts?|discount\b.*(?:renewal|coach)",
    r"escalation\w*|sla",
    r"support hours|whatsapp|support\b.*(?:open|available)",
    r"certificat\w*|portfolio",
    r"universit\w*|college\w*|admissions?",
)


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def topics(text):
    return {pattern for pattern in TOPICS if re.search(r"\b(?:" + pattern + r")\b", text)}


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
