"""The forms must work with CSRF protection.

CKAN's test ini switches CSRF protection off, so it is switched on here. CKAN
2.10 and 2.11 skip extensions by default, CKAN 2.12 always checks them.
"""
import pytest
from bs4 import BeautifulSoup

import ckan.model as model
from ckan.tests import factories

from ckanext.questionnaire.model import Answer, Question, QuestionOption

PASSWORD = "Correct-Password-123"

pytestmark = [
    pytest.mark.ckan_config("WTF_CSRF_ENABLED", True),
    pytest.mark.ckan_config("ckan.csrf_protection.ignore_extensions", False),
    pytest.mark.ckan_config("SESSION_COOKIE_DOMAIN", None),
    pytest.mark.usefixtures("questionnaire_db"),
]


def read(response):
    assert response.status_code == 200
    return BeautifulSoup(response.data, "html.parser")


def send(browser, url, form, **data):
    """Open a page and send its form with the hidden fields, as a browser."""
    hidden = read(browser.get(url)).select(f"{form} input[type=hidden][name]")
    data.update({field["name"]: field["value"] for field in hidden})
    return browser.post(url, data=data, follow_redirects=False)


def saved(cls):
    model.Session.expire_all()
    return model.Session.query(cls).all()


@pytest.fixture
def browser(app, questionnaire_db, monkeypatch):
    """A client with cookies, logged in as a sysadmin."""
    from ckan.config.middleware.flask_app import csrf

    # CKAN 2.10 and 2.11 remember the extensions they skipped in other tests
    monkeypatch.setattr(csrf, "_exempt_blueprints", set())
    user = factories.Sysadmin(password=PASSWORD)
    client = app.test_client()
    response = send(client, "/user/login", "form:has([name=password])",
                    login=user["name"], password=PASSWORD)
    assert response.status_code == 302
    return client


def test_add_question(browser):
    response = send(browser, "/add_questions", "#question_add_form", **{
        "question-text": "Colour?", "question-type": "text"})

    assert response.status_code == 302
    assert [q.question_text for q in saved(Question)] == ["Colour?"]


def test_edit_question(browser, add_question):
    question_id = add_question("select_one", ["Red"])
    [option] = saved(QuestionOption)

    response = send(browser, f"/{question_id}/edit", "#question_edit_form", **{
        "question-text": "Colour?", option.id: "Blue"})

    assert response.status_code == 302
    assert [q.question_text for q in saved(Question)] == ["Colour?"]
    assert [o.answer_text for o in saved(QuestionOption)] == ["Blue"]


def test_delete_question(browser, add_question):
    response = send(browser, f"/{add_question()}/delete",
                    "#confirm-question-delete-form")

    assert response.status_code == 302
    assert saved(Question) == []


def test_delete_button_in_the_list(browser, add_question):
    """CKAN's script sends the token from the head of the page."""
    question_id = add_question()
    page = read(browser.get("/questions"))
    assert page.select_one("[data-module=confirm-action]")["href"].endswith(
        f"/{question_id}/delete")
    name = page.select_one("meta[name=csrf_field_name]")["content"]
    token = page.select_one(f"meta[name={name}]")["content"]

    response = browser.post(f"/{question_id}/delete", data={name: token},
                            follow_redirects=False)

    assert response.status_code == 302
    assert saved(Question) == []


def test_answers_page_ignores_the_token(browser, add_question):
    question_id = add_question()

    response = send(browser, "/answers", "#answers_add_form",
                    **{question_id: "Red"})

    assert response.status_code == 302
    assert [(a.question_id, a.answer_text) for a in saved(Answer)] == [
        (question_id, "Red")]


@pytest.mark.parametrize("question_type,options,field", [
    ("text", [], "answered-text"),
    ("select_one", ["Red", "Blue"], "question-type"),
    ("select_many", ["Red", "Blue"], "question-type"),
])
def test_edit_answer(browser, add_question, question_type, options, field):
    question_id = add_question(question_type, options)
    send(browser, "/answers", "#answers_add_form", **{question_id: "Red"})
    [answer] = saved(Answer)

    response = send(browser, f"/answered/{answer.id}/edit",
                    "#question_edit_form", **{field: "Blue"})

    assert response.status_code == 302
    assert [a.answer_text for a in saved(Answer)] == ["Blue"]


def test_forms_without_the_token_are_refused(browser, add_question):
    question_id = add_question()
    send(browser, "/answers", "#answers_add_form", **{question_id: "Red"})
    [answer] = saved(Answer)

    for url, data in {
        "/add_questions": {"question-text": "New", "question-type": "text"},
        "/answers": {question_id: "Blue"},
        f"/answered/{answer.id}/edit": {"answered-text": "Blue"},
        f"/{question_id}/edit": {"question-text": "New"},
        f"/{question_id}/delete": {},
    }.items():
        assert browser.post(url, data=data).status_code == 400, url

    assert [q.question_text for q in saved(Question)] == ["Favourite colour?"]
    assert [a.answer_text for a in saved(Answer)] == ["Red"]
