"""Answer only questions whose subject, requested fact and qualifiers fit a visible FAQ."""

import re
from functools import lru_cache
from typing import NamedTuple

from .contracts import ToolError


def normalize(text):
    return " ".join(re.findall(r"[^\W_]+|[₹$€£]", text.casefold()))


# Grammatical words and common ways of asking a question. Keep meaning-bearing
# qualifiers (e.g. "phone", "fee", "due") out of this set.
# Spelled-out quantities count as numbers in questions about ages, limits and times.
GRAMMAR = """
    a an the i we us you me my our your their his her they he she it its this that these those
    is are was were be been being do does did have has had can could may might should would must
    will shall how what which who whom whose where when why whether if as so then and or also
    please tell explain know want need like about more information info details give find out
    s d m re t there any some available allowed possible of in on from at to by with for into
    during after before within per every each once again through between until up get gets got
    provided provide offer offered alcovia program programme child children kid kids
    student students teen teens daughter son much many
    one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen
    sixteen seventeen eighteen nineteen twenty
"""
COMMON = frozenset(GRAMMAR.split())


def phrase(pattern):
    return re.compile(r"\b(?:" + pattern + r")\b")


class Topic(NamedTuple):
    subject: str
    fact: str
    context: str = ""

    def matches(self, text):
        return all(phrase(pattern).search(text) for pattern in (self.subject, self.fact))

    def covers(self, text, row):
        # Both signals are necessary but not sufficient. For example, WhatsApp
        # hours cannot establish phone support hours. Account for extra terms
        # using this policy's own vocabulary and topic-specific paraphrases.
        known = set(normalize(row["question"] + " " + row["answer"]).split())
        known.update(self.context.split())
        for pattern in (self.subject, self.fact):
            for match in phrase(pattern).finditer(text):
                known.update(match.group().split())
        return all(word in COMMON or word in known or word.isdigit() for word in text.split())


# Apply the same signals to published questions and user wording. The third
# column supplies additional vocabulary only. It cannot trigger a match.
TOPICS = (
    Topic(
        r"alcovia|program(?:me)?|ages?|how old|years? old|join|enroll?|who is eligible",
        r"^what (?:is|s) (?:the )?alcovia(?: program(?:me)?)?$|age (?:limit|range|group|\d+)|"
        r"ages|(?:minimum|maximum|what) age|how old (?:must|do|should|can|to)|"
        r"years? old|turn(?:s|ing)?|"
        r"who is eligible|who can join|how long|length|duration|last|year long|"
        r"^(?:tell me )?about (?:the )?(?:alcovia|program(?:me)?)$|"
        r"who is (?:the )?(?:alcovia|program(?:me)?)(?: meant| intended)? for|what does alcovia do|"
        r"for teen(?:agers|s)|how many years",
        "minimum maximum range group limit required eligible eligibility join enrol enroll "
        "second first start take run lasts long suitable intended accept younger older teenagers years",
    ),
    Topic(
        r"sessions?|check ins?",
        r"how long|how much time|duration|length|minutes?",
        "mentor mentoring coach coaching regular typical take last lasts set aside allow book",
    ),
    Topic(
        r"sessions?|class(?:es)?|no show",
        r"miss(?:ed|ing|es)?|skip(?:ped|ping)?|no show|absent|absence|"
        r"(?:doesn t|don t|didn t|can t|not) attend",
        "mentor scheduled happen happens next now without notice count lost used attend fail forget forgot lose unable book",
    ),
    Topic(
        r"coach(?:es)?",
        r"contact|reach|message|speak to|talk to|(?:get )?in touch|reply|replies|respond\w*|"
        r"response time",
        "way best touch send take long soon quickly expect app back hear guidance usually working days wait replies get",
    ),
    Topic(
        r"parents?|progress|monthly",
        r"reports?|reported|updates?|shared with parents?",
        "often frequently frequency shared share sent send receive written given monthly week weekly",
    ),
    Topic(
        r"app",
        r"download\w*|install\w*|link|(?:where|how) (?:do|can) (?:i|we) get|"
        r"is there (?:an? )?(?:mobile )?app",
        "mobile access application sent send receive new another lost again",
    ),
    Topic(
        r"workshops?",
        r"^workshops?$|when|times?|timings?|schedule|often|days?|saturdays?|held",
        "run start end finish happen take place weekend weekends each every month monthly hours scheduled",
    ),
    Topic(
        r"mentors?(?! sessions?)",
        r"change|switch|replace|different|new|request another",
        "long take takes ask request assigned another process arrange changing contact session",
    ),
    Topic(
        r"paus\w*|freeze|break|on hold",
        r"paus\w*|freeze|on hold|exams?|travel\w*|take a break",
        "long often times weeks months maximum length duration year travelling traveling "
        "while put take studies temporary membership",
    ),
    Topic(
        r"road ?maps?",
        r"^road ?maps?$|what (?:is|s) (?:in )?(?:a|the)|include\w*|contain\w*|mean\w*|"
        r"explain|definition|goes into|consist\w*",
        "personal looks look like usually inside",
    ),
    Topic(
        r"progress",
        r"track\w*|measur\w*|monitor\w*|log(?:ged|s|ging)?",
        "coach coaches often record updated check ins",
    ),
    Topic(
        r"payments?|pay|upi|net ?banking|cards?|instal+ments?",
        r"methods?|options?|modes?|types?|how (?:to|(?:can|do) (?:i|we)) pay|quarterly|in full|"
        r"accept\w*|take|using|use|by|with|in instal+ments?|^upi$|^net ?banking$",
        "fees fee credit debit card via supported support ways pay quarterly installments split",
    ),
    Topic(
        r"siblings?|second child|family|^discounts?$|brothers?|sisters?",
        r"discounts?|off|concession\w*|reduction\w*",
        "fee families join both rate percentage percent younger older already attend attends "
        "enrol enrols enroll enrolls enrolled too",
    ),
    Topic(
        r"winter|year end|new year|holidays?|vacations?|december",
        r"break|holidays?|new year",
        "dates start end from run held session closed time off over eve day happen",
    ),
    Topic(
        r"sessions?(?! mentors?)|appointments?|classes|class|reschedul\w*",
        r"reschedul\w*|rebook\w*|mov(?:e|ed|ing)|shift\w*|postpone\w*|change|notice",
        "time times often maximum max limit monthly month long hour hours advance early soon "
        "ahead required rules policy mentor mentoring coach meeting slot date booking twice "
        "thrice same different new another next enough prior minimum period far day days",
    ),
    Topic(
        r"refunds?|refundable|money back",
        r"^refunds?$|refundable|policy|window|period|rules?|deadline|request|eligible|"
        r"money back|(?:get|offer|there) a refund|when can|how many days|how long do|"
        r"how do(?:es)? (?:a |the )?refunds? work",
        "fee fees eligibility long limit time receive join joining full ask entitled part "
        "partial starts start",
    ),
    Topic(
        r"data|privacy|records|progress",
        r"protect\w*|privacy|privat\w*|safe\w*|access|see|visible|view",
        "report reports personal information read parent parents coach coaches mentor mentors else allowed",
    ),
    Topic(
        r"retention|renewals?|coach(?:es)?",
        r"discounts?|off renewal",
        "big maximum max high without approval authorised signs sign percent above below",
    ),
    Topic(
        r"escalations?|sla",
        r"^escalations?$|sla|acknowledg\w*|resolv\w*|how (?:long|soon)|response time",
        "coach coaches quickly take takes time deadline response resolution acknowledgement",
    ),
    Topic(
        r"support|whatsapp",
        r"hours|open\w*|clos\w*|available|timings?|when|what time|days?|work(?:s|ing)?",
        "reach help contact chat team working service times operating start end online "
        "availability weekends sundays saturday sunday",
    ),
    Topic(
        r"certificates?|portfolio",
        r"^certificates?$|get|receive|earn|give|provid\w*|offered|given|issued|completion|"
        r"^is there (?:a|any) certificates?$",
        "end finish finishing completion completing complete year completed participation awarded receive",
    ),
    Topic(
        r"universit\w*|college\w*",
        r"help|support|assist\w*|write|submit|^(?:college|university) applications?$",
        "applying apply coaches coach admissions admission essay essays application profile building guidance",
    ),
)


@lru_cache(maxsize=64)
def policy_topics(question):
    """Cache only normalized titles from the supplied catalogue."""
    return tuple(topic for topic in TOPICS if topic.matches(question))


def candidates(text, current):
    if text in current:
        return {text}
    return {
        title
        for title, row in current.items()
        if any(topic.matches(text) and topic.covers(text, row) for topic in policy_topics(title))
    }


def search(rows, query, role):
    current = {}
    for row in rows:
        if row["audience"] != "all" and not (role == "coach" and row["audience"] == "internal"):
            continue
        question = normalize(row["question"])
        if question not in current or row["updated_at"] > current[question]["updated_at"]:
            current[question] = row

    # Resolve independent requests separately. If one fragment has no subject
    # ("every week or every month"), try the whole question against one policy.
    parts = re.split(r"[?;&]|\b(?:and|or|plus|also)\b", query.casefold())
    choices = [candidates(text, current) for part in parts if (text := normalize(part))]
    matches = set().union(*choices)
    incomplete = False
    if len(choices) > 1 and not all(choices):
        whole = candidates(normalize(query), current)
        matches.update(whole)
        incomplete = not whole
    if not matches:
        raise ToolError("faq_no_answer", "No published answer is available. Do not guess.")
    if len(matches) > 1 or incomplete:
        raise ToolError("faq_ambiguous", "Ask which programme question to answer first.")
    row = current[matches.pop()]
    return [{key: row[key] for key in ("faq_id", "question", "answer", "updated_at")}]
