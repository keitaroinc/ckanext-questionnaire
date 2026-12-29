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


class TestOptions:

    @pytest.mark.parametrize("sent,saved", [
        ("Red", {"Red"}),
        (["Red", "Dark Red"], {"Red", "Dark Red"}),
        (["Red", "", "Blue"], {"Red", "Blue"}),
    ])
    @pytest.mark.parametrize("question_type", SELECTS)
    def test_form(self, app, sysadmin, question_type, sent, saved):
        add_with_form(app, sysadmin, sent, question_type)

        assert set(options()) == saved
        assert question().question_type == question_type

    def test_text_question_without_options(self, app, sysadmin):
        response = add_with_api(app, sysadmin, **{
            "question-text": "Colour?", "question-type": "text"})

        assert response.status_code == 200
        assert question().question_text == "Colour?"
        assert options() == {}

    @pytest.mark.parametrize("sent", [
        {}, {"question-option": []}, {"question-option": ["", ""]}])
    @pytest.mark.parametrize("question_type", SELECTS)
    def test_select_needs_an_option(
            self, app, sysadmin, question_type, sent):
        response = add_with_api(app, sysadmin, **{
            "question-text": "Colour?", "question-type": question_type},
            **sent)

        assert response.status_code == 409
        assert "option" in response.json["error"]["message"]
        assert model.Session.query(Question).count() == 0

    def test_select_needs_an_option_in_the_form(self, app, sysadmin):
        page = add_with_form(app, sysadmin, "", "select_many")

        assert "at least one option" in page.body
        assert model.Session.query(Question).count() == 0

    @pytest.mark.parametrize("question_type", SELECTS)
    def test_old_question_without_options_blocks_nobody(
            self, app, user, add_question, question_type):
        add_question(question_type)
        text = add_question()

        page = app.post("/answers", data={text: "Red"}, headers=auth(user))

        assert "Missing value" not in page.body
        assert model.Session.query(Answer).one().question_id == text

    @pytest.mark.parametrize("sent,saved", [
        ("Blue", {"Red", "Blue"}),
        (["Blue", "", "Green"], {"Red", "Blue", "Green"}),
        ("", {"Red"}),
    ])
    def test_add_on_the_edit_page(
            self, app, sysadmin, add_question, sent, saved):
        question_id = add_question("select_many", ["Red"])

        edit(app, sysadmin, question_id, **{
            options()["Red"]: "Red", "question-option": sent})

        assert set(options()) == saved


class TestEdit:

    @pytest.mark.parametrize("text", ["Favourite", "Favourite colour?!", "New"])
    def test_question_text(self, app, sysadmin, add_question, text):
        """The text was "Favourite colour?"."""
        edit(app, sysadmin, add_question(), **{"question-text": text})

        assert question().question_text == text

    @pytest.mark.parametrize("text", ["Red", "Very Dark Red", "Blue"])
    def test_option(self, app, sysadmin, add_question, text):
        question_id = add_question("select_many", ["Dark Red"])
        option_id = options()["Dark Red"]

        edit(app, sysadmin, question_id, **{option_id: text})

        assert options() == {text: option_id}

    def test_empty_fields_change_nothing(self, app, sysadmin, add_question):
        question_id = add_question("select_many", ["Red"])

        edit(app, sysadmin, question_id, **{
            "question-text": "", options()["Red"]: ""})

        assert question().question_text == "Favourite colour?"
        assert set(options()) == {"Red"}


class TestFormButtons:

    def test_hidden_until_a_select_type_is_chosen(self, app, sysadmin):
        """repeater.js shows and hides the fields with this class."""
        page = BeautifulSoup(app.get(
            "/add_questions", headers=auth(sysadmin)).body, "html.parser")

        fields = page.select("#question_add_form .question_options")
        assert [field.name for field in fields] == ["div", "button"]
        assert fields[0].select_one("[name=question-option]")
        assert all("d-none" in field["class"] for field in fields)

    def test_enter_submits_the_form(self, app, sysadmin, add_question):
        """Enter in a text field presses the first submit button."""
        question_id = add_question("select_many", ["Red"])

        for url, form, text in (
                ("/add_questions", "#question_add_form", "Add Question"),
                (f"/{question_id}/edit", "#question_edit_form",
                 "Update Question")):
            page = BeautifulSoup(
                app.get(url, headers=auth(sysadmin)).body, "html.parser")
            button = page.select_one(f"{form} button:not([type=button])")
            assert button.text.strip() == text


def test_empty_answer_is_shown_empty(app, user, add_question):
    question_id = add_question()
    question().mandatory = False
    model.Session.commit()
    app.post("/answers", data={question_id: "Red"}, headers=auth(user))
    answer = model.Session.query(Answer).one().id

    app.post(f"/answered/{answer}/edit", data={"answered-text": ""},
             headers=auth(user))

    page = app.get("/answered", headers=auth(user))
    cells = BeautifulSoup(page.body, "html.parser").select("tbody td")
    assert cells[2].text.strip() == ""
