"""Logged-in users answer each question once."""
import pytest

import ckan.model as model
from ckan.tests import factories

from ckanext.questionnaire.model import Answer

ALREADY_ANSWERED = "already answered"


@pytest.fixture
def user(questionnaire_db):
    return factories.UserWithToken()


@pytest.fixture
def other_user(questionnaire_db):
    return factories.UserWithToken()


def auth(user):
    return {"Authorization": user["token"]}


def answers():
    model.Session.expire_all()
    return sorted((answer.user_id, answer.question_id, answer.answer_text)
                  for answer in model.Session.query(Answer))


def call(app, data, headers=None):
    return app.post("/api/3/action/answer_create", json=data, headers=headers)


class TestAccess:

    def test_anonymous_is_refused(self, app, add_question):
        response = call(app, {add_question(): "Red"})

        assert response.status_code == 403
        assert answers() == []

    def test_user(self, app, user, add_question):
        question = add_question()

        response = call(app, {question: "Red"}, auth(user))

        assert response.status_code == 200
        assert answers() == [(user["id"], question, "Red")]


class TestAnswerTwice:

    # On CKAN 2.12 the cookies are for test.ckan.net, but the message needs them
    @pytest.mark.ckan_config("SESSION_COOKIE_DOMAIN", None)
    def test_page(self, app, user, add_question):
        question = add_question()
        first = app.post("/answers", data={question: "Red"},
                         headers=auth(user))
        assert ALREADY_ANSWERED not in first.body

        second = app.post("/answers", data={question: "Blue"},
                          headers=auth(user))

        assert answers() == [(user["id"], question, "Red")]
        assert ALREADY_ANSWERED in second.body
        answer = model.Session.query(Answer).one()
        assert f"/answered/{answer.id}/edit" in second.body

    def test_api(self, app, user, add_question):
        question = add_question()
        call(app, {question: "Red"}, auth(user))

        response = call(app, {question: "Blue"}, auth(user))

        assert response.status_code == 409
        assert ALREADY_ANSWERED in response.json["error"]["message"]
        assert answers() == [(user["id"], question, "Red")]

    def test_nothing_is_saved_if_one_is_answered(
            self, app, user, add_question):
        old, new = add_question(), add_question()
        call(app, {old: "Red"}, auth(user))

        response = call(app, {new: "Blue", old: "Blue"}, auth(user))

        assert response.status_code == 409
        assert answers() == [(user["id"], old, "Red")]

    def test_other_questions_and_users(
            self, app, user, other_user, add_question):
        first, second = add_question(), add_question()

        for person, question in (
                (user, first), (user, second), (other_user, first)):
            response = call(app, {question: "Red"}, auth(person))
            assert response.status_code == 200

        assert len(answers()) == 3
