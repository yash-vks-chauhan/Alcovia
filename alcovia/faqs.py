"""Conservative question matching for a small, versioned FAQ catalogue."""

import re

from .contracts import ToolError

# Each rule requires both a subject and a fact covered by its answer. Apply the
# same rules to the catalogue questions and paraphrases, never to hidden answers.
# Keeping these independent allows two genuine questions to trigger clarification.
RULES = {
    "programme": (
        r"alcovia|program(?:me)?|ages?|how old|who (?:can join|is eligible)",
        (
            r"^what (?:is|s) (?:the )?alcovia(?: program(?:me)?)?$|age (?:range|group|limit)|ages|how old|who is eligible|"
            r"who can join|how long (?:is|does) (?:the )?(?:alcovia )?program(?:me)?|"
            r"program(?:me)? (?:length|duration|last)|year long"
        ),
    ),
    "duration": (
        r"sessions?|check ins?",
        r"how long (?:is|are|does|do|will)(?! (?:i|we|you) )|duration|length|how many minutes",
    ),
    "absence": (r"sessions?", r"miss(?:ed|ing|es)?|skip\w*|no show"),
    "contact": (r"coach(?:es)?", r"contact|reach|message|speak to|talk to|repl\w+|respond\w*"),
    "reports": (r"parents?|progress|monthly", r"reports?|reported|updates?|shared with parents?"),
    "download": (r"app", r"download\w*|install\w*|link"),
    "workshops": (
        r"workshops?",
        r"^workshops?$|when|time\w*|timings?|schedule|often|days?|saturdays?|held",
    ),
    "mentor": (
        r"mentors?(?! (?:sessions?|appointments?|meetings?|s ))",
        r"change|switch|replace|different|new",
    ),
    "pause": (r"paus\w*|break|on hold", r"paus\w*|on hold|exams?|travel|take a break"),
    "roadmap": (
        r"road ?maps?",
        r"^road ?maps?$|what (?:is|s) (?:a|the)|include|contain|mean|explain|definition",
    ),
    "progress": (r"progress", r"track\w*|measur\w*|monitor\w*"),
    "payment": (
        r"payments?|pay|upi|net ?banking|cards?|instal+ments?",
        (
            r"methods?|options?|modes?|types?|how (?:to|(?:can|do) (?:i|we)) pay|quarterly|in full|"
            r"instal+ments?|upi|net ?banking|(?:credit|debit) cards?|(?:by|with|accept|use|using) (?:a )?cards?|cards? accepted"
        ),
    ),
    "sibling": (r"siblings?|second child|family|^discounts?$", r"discounts?|offers?|second child"),
    "break": (r"winter|year end", r"break|holidays?"),
    "reschedule": (
        r"sessions?|appointments?|class|reschedul\w*(?: policy| rules?| limit| (?:per|a|each) month)?$",
        r"reschedul\w*|rebook\w*|mov(?:e|ed|ing)|shift\w*|postpone\w*|change .*\b(?:time|slot|date)\b|notice",
    ),
    "refund": (
        r"refunds?|money back",
        (
            r"refunds|^refund$|refund (?:policy|window|period|rules?|deadline|request)|eligible|"
            r"money back|(?:get|request|offer|there) a refund|when can|how many days"
        ),
    ),
    "privacy": (r"data|privacy|records|progress", r"protect\w*|privacy|safe\w*|access|see|visible"),
    "retention": (r"retention|renewals?|coach(?:es)?", r"discounts?|off renewal"),
    "escalation": (
        r"escalations?|sla",
        r"^escalations?$|sla|acknowledg\w*|resolv\w*|how (?:long|soon)|response time",
    ),
    "support": (r"support|whatsapp", r"hours|open\w*|clos\w*|available|timings?|when|what time"),
    "certificate": (
        r"certificates?|portfolio",
        r"^certificates?$|get|receive|earn|provide|offered|given",
    ),
    "university": (
        r"universit\w*|college\w*",
        r"help|support|assist\w*|write|submit|^(?:college|university) applications?$",
    ),
}


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def topics(text):
    def has(pattern):
        return re.search(r"\b(?:" + pattern + r")\b", text)

    # Prices, personal transactions and direct contact details are
    # not covered, even if the query also names an otherwise supported topic.
    if has(
        r"price\w*|cost\w*|(?:application|certificate|workshop) fees?|status|balance|transactions?|my refund|"
        r"upi id|scholarships?|tuition|processing|to process|password|date of birth|email address|phone number"
    ):
        return set()
    found = {name for name, (subject, fact) in RULES.items() if has(subject) and has(fact)}
    if has(r"refunds? (?:policy )?(?:on|for|of) (?!the program|my program|program|joining)"):
        found.discard("refund")
    if has(r"my certificate|replacement|reissue|workshops?|internships?|birth certificate"):
        found.discard("certificate")
    if has(r"emi|payment|instal+ments?|loan|video|music|timer"):
        found.discard("pause")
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
