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
        ("P009", "Can children join the programme once they turn eleven?", "F001"),
        ("ST006", "How much time should I set aside for a one-on-one mentor session?", "F004"),
        ("ST009", "I forgot to tell my mentor I'd be absent. Do I lose that session?", "F005"),
        ("ST003", "How long should I wait for a reply from my coach?", "F006"),
        ("P004", "Do parents get a written update every week or every month?", "F007"),
        ("P008", "Is there a workshop every Saturday?", "F009"),
        ("ST014", "Who should I ask if I want to change my mentor?", "F010"),
        ("P002", "How many weeks can my child pause the programme for exams?", "F011"),
        ("P001", "Can I split the programme fee into quarterly payments?", "F014"),
        (
            "P004",
            "My daughter already attends. Is there a discount if her brother enrols too?",
            "F015",
        ),
        ("ST005", "Do we have sessions on New Year's Eve?", "F016"),
        ("P005", "Is six hours' notice enough to reschedule a session?", "F017"),
        ("P013", "Does the refund window start when we join or when the programme starts?", "F018"),
        ("ST011", "Can my mentor view my progress?", "F019"),
        ("C02", "Who signs off on a renewal discount above ten percent?", "F020"),
        ("C03", "How much time do we have to resolve an escalation?", "F021"),
        ("P012", "Does the WhatsApp support team work on Sunday?", "F022"),
        ("ST014", "Can a coach write my university application for me?", "F024"),
        ("P001", "Who can see my progress report?", "F019"),
        ("P001", "Can I change my session mentor?", "F010"),
        ("P001", "Who do I contact to change mentors?", "F010"),
        ("P001", "Can I freeze my programme for exams?", "F011"),
        ("P001", "Can I pay by card or UPI?", "F014"),
        # Ordinary wording that a strict matcher once declined.
        ("P001", "Tell me about the programme", "F001"),
        ("P001", "Who is the programme for?", "F001"),
        ("P001", "Is Alcovia for teenagers?", "F001"),
        ("P001", "What if my son misses a class?", "F005"),
        ("P001", "Does a no-show count?", "F005"),
        ("P001", "What happens when a student doesn't attend a session?", "F005"),
        ("P001", "My child missed a session, what now?", "F005"),
        ("P001", "How do I get in touch with my coach?", "F006"),
        ("P001", "What's the best way to contact my coach?", "F006"),
        ("P001", "Where do I get the app?", "F008"),
        ("P001", "Is there a mobile app?", "F008"),
        ("P001", "What is in a roadmap?", "F012"),
        ("P001", "Do you take credit cards?", "F014"),
        ("P001", "Is there a discount for brothers and sisters?", "F015"),
        ("P001", "holidays", "F016"),
        ("P001", "Is there a break in December?", "F016"),
        ("P001", "notice period for rescheduling", "F017"),
        ("P001", "How far in advance must I reschedule?", "F017"),
        ("P001", "How do I move a session to another day?", "F017"),
        ("P001", "How do refunds work?", "F018"),
        ("P001", "Is student data private?", "F019"),
        ("P001", "do you give certificates", "F023"),
        ("P001", "Is there a certificate?", "F023"),
        ("P001", "Will you write my college essay?", "F024"),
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
        ("P009", "Does the programme fee cover transport to the workshops?"),
        ("ST006", "Can I invite a friend to sit in on my mentor session?"),
        ("P004", "Can both children use the same login for the app?"),
        ("P008", "Can you send the progress report in Hindi?"),
        ("P002", "Does my child keep the same coach after a programme pause?"),
        ("P001", "Is there any interest on quarterly payments?"),
        ("P005", "If the mentor cancels, does that count towards my monthly rescheduling limit?"),
        ("P013", "Can I transfer the refund to my spouse's bank account?"),
        ("ST011", "Can I turn off WhatsApp reminders for sessions?"),
        ("ST003", "Will my certificate show my final school grade?"),
        ("ST005", "Who signs off on a renewal discount above ten percent?"),
        ("P006", "How much time do we have to resolve an escalation?"),
        ("P001", "How old is my child?"),
        ("P001", "Can I turn it on?"),
        ("P001", "Can I pay a fee to switch mentors?"),
        ("P001", "Can my second child share an account?"),
        ("P001", "How many reschedules do I have left?"),
        # Words added for the paraphrases above must not answer personal questions.
        ("P001", "When is my December session?"),
        ("P001", "What holidays does my school have?"),
        ("P001", "Is there a break between sessions?"),
        ("P001", "Is my payment private?"),
        ("P001", "Is there an app for workshops?"),
        ("P001", "Where do I get a certificate printed?"),
        ("P001", "What is in my roadmap?"),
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
        "How much is the sibling discount, and can I pay in instalments?",
        "Can I change my mentor, and how do I download the app?",
        "How long does a mentor session last, and who can see my child's data?",
        "Can I reschedule a session and how much is the fee?",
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
