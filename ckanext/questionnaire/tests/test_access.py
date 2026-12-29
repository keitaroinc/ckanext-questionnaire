"""Only sysadmins can create, change and delete questions."""
import pytest

import ckan.model as model
from ckan.tests import factories

from ckanext.questionnaire.model import Answer, Question, QuestionOption

NOT_SYSADMINS = ["anonymous", "user"]


@pytest.fixture
def users(questionnaire_db):
    return {
        "sysadmin": factories.SysadminWithToken(),
        "user": factories.UserWithToken(),
        "anonymous": None,
    }


@pytest.fixture
def question(app, users):
    """The id of a question with two options and one answer."""
    question = Question()
    question.question_text = "Favourite colour?"
    question.question_type = "select_one"
    model.Session.add(question)
    model.Session.commit()
    for text in ("Red", "Blue"):
        option = QuestionOption()
        option.question_id = question.id
        option.answer_text = text
        model.Session.add(option)
    model.Session.commit()
    app.post("/answers", data={question.id: "Red"},
             headers=auth(users["user"]))
    assert counts() == (1, 2, 1)
    return question.id


def auth(user):
    return {"Authorization": user["token"]} if user else {}


def counts():
    """The number of questions, options and answers."""
    model.Session.expire_all()
    return tuple(model.Session.query(table).count()
                 for table in (Question, QuestionOption, Answer))


def texts():
    model.Session.expire_all()
    return [question.question_text for question
            in model.Session.query(Question)]


def call(app, action, user, **data):
    return app.post(
        f"/api/3/action/{action}", json=data, headers=auth(user))


class TestDelete:

    @pytest.mark.parametrize("role", NOT_SYSADMINS)
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_refused(self, app, users, question, role, method):
        response = getattr(app, method)(
            f"/{question}/delete", headers=auth(users[role]))

        assert response.status_code == 404
        assert counts() == (1, 2, 1)

    def test_sysadmin(self, app, users, question):
        url = f"/{question}/delete"
        headers = auth(users["sysadmin"])

        assert "Confirm Delete" in app.get(url, headers=headers).body
        assert counts() == (1, 2, 1)
        assert app.post(url, headers=headers).status_code == 200
        assert counts() == (0, 0, 0)


class TestApi:

    @pytest.mark.parametrize("role", NOT_SYSADMINS)
    def test_create_is_refused(self, app, users, role):
        response = call(app, "question_create", users[role], **{
            "question-text": "New?", "question-type": "text",
            "question-option": []})

        assert response.status_code == 403
        assert texts() == []

    @pytest.mark.parametrize("role", NOT_SYSADMINS)
    def test_update_is_refused(self, app, users, question, role):
        response = call(app, "question_update", users[role], **{
            "id": question, "question-text": "Changed?"})

        assert response.status_code == 403
        assert texts() == ["Favourite colour?"]
        assert counts() == (1, 2, 1)

    def test_sysadmin(self, app, users):
        response = call(app, "question_create", users["sysadmin"], **{
            "question-text": "New?", "question-type": "text",
            "question-option": []})
        assert response.status_code == 200
        assert texts() == ["New?"]

        question_id = model.Session.query(Question).one().id
        response = call(app, "question_update", users["sysadmin"], **{
            "id": question_id, "question-text": "Changed?"})
        assert response.status_code == 200
        assert texts() == ["Changed?"]


class TestForms:

    def test_sysadmin(self, app, users):
        headers = auth(users["sysadmin"])

        app.post("/add_questions", headers=headers, data={
            "question-text": "New?", "question-type": "text",
            "question-option": ""})
        assert texts() == ["New?"]

        question_id = model.Session.query(Question).one().id
        app.post(f"/{question_id}/edit", headers=headers,
                 data={"question-text": "Changed?"})
        assert texts() == ["Changed?"]
