"""Creating and editing questions, with the forms and with the API."""
import pytest
from bs4 import BeautifulSoup

import ckan.model as model
from ckan.tests import factories

from ckanext.questionnaire.model import Answer, Question, QuestionOption

SELECTS = ["select_one", "select_many"]


@pytest.fixture
def sysadmin(questionnaire_db):
    return factories.SysadminWithToken()


@pytest.fixture
def user(questionnaire_db):
    return factories.UserWithToken()


def auth(user):
    return {"Authorization": user["token"]}


def field_name(page, label):
    """The name of the field with this label, as a browser sends it."""
    form = BeautifulSoup(page.body, "html.parser").select_one(
        "#question_add_form")
    label = next(tag for tag in form.select("label") if label in tag.text)
    return form.select_one(f"[id={label['for']}]")["name"]


def add_with_form(
        app, sysadmin, options="", question_type="text", required="True"):
    page = app.get("/add_questions", headers=auth(sysadmin))
    data = {"question-text": "Colour?", "question-type": question_type,
            "question-option": options,
            field_name(page, "Question required"): required}
    return app.post("/add_questions", data=data, headers=auth(sysadmin))


def add_with_api(app, sysadmin, **data):
    return app.post("/api/3/action/question_create", json=data,
                    headers=auth(sysadmin))


def edit(app, sysadmin, question_id, **data):
    return app.post(f"/{question_id}/edit", data=data,
                    headers=auth(sysadmin))


def question():
    model.Session.expire_all()
    return model.Session.query(Question).one()


def options():
    """The ids of the options by text."""
    model.Session.expire_all()
    return {option.answer_text: option.id
            for option in model.Session.query(QuestionOption)}


class TestRequired:

    @pytest.mark.parametrize("value,required", [
        ("True", True), ("False", False)])
    def test_form(self, app, sysadmin, value, required):
        add_with_form(app, sysadmin, required=value)

        assert question().mandatory is required

    @pytest.mark.parametrize("data,required", [
        ({}, True),
        ({"question-required": True}, True),
        ({"question-required": False}, False),
        ({"question-required": "False"}, False),
    ])
    def test_api(self, app, sysadmin, data, required):
        add_with_api(app, sysadmin, **{
            "question-text": "Colour?", "question-type": "text",
            "question-option": []}, **data)

        assert question().mandatory is required

    def test_optional_question_can_be_skipped(self, app, sysadmin, user):
        add_with_form(app, sysadmin, ["Red", "Blue"], "select_many",
                      required="False")

        page = app.post("/answers", data={}, headers=auth(user))

        assert "Missing value" not in page.body
