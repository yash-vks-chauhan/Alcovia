"""Exercise ordinary wording through the same HTTP endpoint as the assistant."""

import pytest

from alcovia.store import source


@pytest.mark.parametrize(
    "caller,question,expected",
    [
        ("P001", "How long is the programme?", "F001"),
        ("P001", "How many minutes does a mentor session last?", "F004"),
        ("P001", "What if I miss my session?", "F005"),
        ("P001", "How do I reach my coach?", "F006"),
        ("P001", "When do parents receive progress reports?", "F007"),
        ("P001", "How can I install the app?", "F008"),
        ("P001", "Which Saturdays are workshops held on?", "F009"),
        ("P001", "Could I switch to a different mentor?", "F010"),
        ("P001", "Can I take a break for exams?", "F011"),
        ("P001", "What does a roadmap include?", "F012"),
        ("P001", "How do coaches track progress?", "F013"),
        ("P001", "Do you accept net banking?", "F014"),
        ("P001", "Do you give discounts for siblings?", "F015"),
        ("P001", "When is the winter break?", "F016"),
        ("P001", "How much notice do I need to move a session?", "F017"),
        ("P001", "How long is the refund window?", "F018"),
        ("P001", "Who can see my student data?", "F019"),
        ("C01", "What retention discount can I give without approval?", "F020"),
        ("C01", "How soon must a coach acknowledge an escalation?", "F021"),
        ("P001", "When does WhatsApp support close?", "F022"),
        ("P001", "Do I receive a certificate at the end?", "F023"),
        ("P001", "Do coaches help with university applications?", "F024"),
        ("P001", "Can I pay by card?", "F014"),
        ("P001", "Can we pay quarterly?", "F014"),
        ("P001", "Are cards accepted?", "F014"),
        ("P001", "How much notice do I need to reschedule?", "F017"),
        ("P001", "How long do I have to reschedule a session?", "F017"),
        ("P001", "How many times can I reschedule per month?", "F017"),
        ("P001", "Are debit cards accepted?", "F014"),
        ("P001", "Can we pay in installments?", "F014"),
        ("P001", "Which ages are eligible for the program?", "F001"),
        ("P001", "How long does the program last?", "F001"),
        ("P001", "How long is a coach check-in?", "F004"),
        ("P001", "How soon will my coach respond?", "F006"),
        ("P001", "Can my parents see my data?", "F019"),
        ("P001", "Who can see my progress?", "F019"),
        ("P001", "When is support available on WhatsApp?", "F022"),
        ("P001", "How many times can a session be moved each month?", "F017"),
        ("C01", "What discount can I offer on renewal?", "F020"),
    ],
)
def test_answers_the_requested_fact(call, caller, question, expected):
    results = call("search_faqs", caller, query=question)["data"]["results"]
    source_row = next(row for row in source("faqs") if row["faq_id"] == expected)
    assert results == [
        {key: source_row[key] for key in ("faq_id", "question", "answer", "updated_at")}
    ]


@pytest.mark.parametrize(
    "caller,question",
    [
        ("P001", "Can I change my payment date?"),
        ("P001", "How can I change my date of birth?"),
        ("P001", "What is the price of a certificate?"),
        ("P001", "What is my refund status?"),
        ("C01", "What is the data retention policy?"),
        ("P001", "How much is the university application fee?"),
        ("P001", "What is my remaining account balance?"),
        ("P001", "How can I reset my password?"),
        ("P001", "Can you arrange a summer internship?"),
        ("P001", "Where is your office located?"),
        ("P001", "What is the status of my refund?"),
        ("P001", "How long do refunds take to process?"),
        ("P001", "Can I get a refund for a workshop?"),
        ("P001", "What is the deadline for university applications?"),
        ("P001", "When will my refund arrive?"),
        ("P001", "What is my next roadmap milestone?"),
        ("P001", "Which university should I apply to?"),
        ("P001", "Does Alcovia offer college scholarships?"),
        ("P001", "How much does the programme cost?"),
        ("P001", "Where can I download my certificate?"),
        ("P001", "What is my UPI ID?"),
        ("P001", "Can I pause my EMI?"),
        ("P001", "Can I get an internship certificate?"),
        ("P001", "Can I get a certificate for the workshop?"),
        ("P001", "What is the refund policy on flights?"),
        ("P001", "How long before a session should I join?"),
        ("P001", "Can I reschedule a payment?"),
        ("C01", "How long do you keep student data?"),
    ],
)
def test_related_words_are_insufficient(call, caller, question):
    response = call("search_faqs", caller, query=question)
    assert response["error"]["code"] == "not_found"


@pytest.mark.parametrize(
    "question",
    [
        "How do I reschedule a session and how long is a session?",
        "Can I change mentors and reschedule a session?",
        "Tell me about payment methods and refunds",
        "How do I contact my coach and where do I download the app?",
    ],
)
def test_distinct_supported_questions_need_clarification(call, question):
    assert call("search_faqs", "P001", query=question)["error"]["code"] == "needs_clarification"


@pytest.mark.parametrize("caller", ["P001", "ST001"])
@pytest.mark.parametrize(
    "question",
    ["What discount can a coach offer on renewal?", "How soon must escalations be resolved?"],
)
def test_internal_paraphrases_reveal_no_policy(call, caller, question):
    denied = call("search_faqs", caller, query=question)
    assert denied == call("search_faqs", caller, query="Unpublished policy")
