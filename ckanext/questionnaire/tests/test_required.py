"""Required questions can't be skipped, and their answers not emptied."""
import pytest

import ckan.model as model
from ckan.tests import factories

from ckanext.questionnaire.model import Answer, Question

MISSING = "Missing value"
TYPES = ["text", "select_one", "select_many"]


@pytest.fixture
def user(questionnaire_db):
    return factories.UserWithToken()


def auth(user):
    return {"Authorization": user["token"]}


def answers():
    model.Session.expire_all()
    return {answer.question_id: answer.answer_text
            for answer in model.Session.query(Answer)}


def make_optional(question_id):
    model.Session.query(Question).get(question_id).mandatory = False
    model.Session.commit()


class TestAnswer:

    @pytest.mark.parametrize("question_type", TYPES)
    def test_skipped(self, app, user, add_question, question_type):
        """A browser doesn't send checkboxes that aren't ticked."""
        add_question(question_type, ["Red", "Blue"])

        page = app.post("/answers", data={}, headers=auth(user))

        assert MISSING in page.body
        assert answers() == {}

    def test_nothing_is_saved_if_one_is_skipped(
            self, app, user, add_question):
        text = add_question()
        add_question("select_many", ["Red", "Blue"])

        page = app.post("/answers", data={text: "Red"}, headers=auth(user))

        assert MISSING in page.body
        assert answers() == {}

    def test_optional_can_be_skipped(self, app, user, add_question):
        text = add_question()
        make_optional(add_question("select_many", ["Red", "Blue"]))

        page = app.post("/answers", data={text: "Red"}, headers=auth(user))

        assert MISSING not in page.body
        assert answers() == {text: "Red"}

    def test_answered_before(self, app, user, add_question):
        """Only questions without an answer have to be in the form."""
        first = add_question("select_many", ["Red", "Blue"])
        app.post("/answers", data={first: "Red"}, headers=auth(user))
        second = add_question("select_many", ["Red", "Blue"])

        page = app.post("/answers", data={second: "Blue"},
                        headers=auth(user))

        assert MISSING not in page.body
        assert answers() == {first: "Red", second: "Blue"}

    def test_page_without_errors(self, app, user, add_question):
        add_question("select_many", ["Red", "Blue"])

        assert MISSING not in app.get("/answers", headers=auth(user)).body


class TestEdit:

    @pytest.fixture
    def answered(self, app, user, add_question):
        """A function that answers a question and returns both ids."""
        def answer(question_type):
            question = add_question(question_type, ["Red", "Blue"])
            app.post("/answers", data={question: "Red"}, headers=auth(user))
            return question, model.Session.query(Answer).one().id
        return answer

    @pytest.mark.parametrize("question_type,data", [
        ("text", {"answered-text": ""}), ("select_many", {})])
    def test_emptied(self, app, user, answered, question_type, data):
        question, answer = answered(question_type)

        page = app.post(f"/answered/{answer}/edit", data=data,
                        headers=auth(user))

        assert page.status_code == 200
        assert MISSING in page.body
        assert answers() == {question: "Red"}

    def test_emptied_with_the_api(self, app, user, answered):
        question, answer = answered("select_many")

        response = app.post(
            "/api/3/action/answered_question_update", headers=auth(user),
            json={"answered_id": answer, "updated_answer": []})

        assert response.status_code == 409
        assert answers() == {question: "Red"}

    def test_optional_can_be_emptied(self, app, user, answered):
        question, answer = answered("select_many")
        make_optional(question)

        page = app.post(f"/answered/{answer}/edit", data={},
                        headers=auth(user))

        assert MISSING not in page.body
        assert not answers()[question]

    def test_changed(self, app, user, answered):
        question, answer = answered("select_many")

        page = app.post(f"/answered/{answer}/edit", headers=auth(user),
                        data={"question-type": ["Red", "Blue"]})

        assert MISSING not in page.body
        assert answers() == {question: "{Red,Blue}"}
