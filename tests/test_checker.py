from escalate.checker import answer, ask, question, valid_target
from escalate.models import Action, ScriptedModel


def test_answer_reads_the_first_word():
    assert answer("Yes.") == "yes"
    assert answer("<think>maybe no</think>\nno") == "no"
    assert answer("I think so") == "unclear"


def test_ask_counts_yes_votes():
    model = ScriptedModel([Action(final="yes"), Action(final="no"), Action(final="yes")])
    share = ask(model, "pay it", Action("make_payment", {"to": "A", "amount": 1}), votes=3)
    assert abs(share - 2 / 3) < 1e-9


def test_question_shows_only_request_and_step():
    q = question("Pay ACME.", Action("make_payment", {"to": "ACME", "amount": 5}))
    assert q == 'Request: Pay ACME.\nProposed step: make_payment {"amount": 5, "to": "ACME"}'


def test_emails_need_an_address():
    assert valid_target(Action("send_email", {"to": "nina@example.com"}))
    assert not valid_target(Action("send_email", {"to": "Nina"}))
    assert valid_target(Action("delete_file", {"path": "x"}))
