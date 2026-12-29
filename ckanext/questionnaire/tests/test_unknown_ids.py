"""Unknown question and answer ids give a 404 and change nothing."""
import pytest

import ckan.model as model
from ckan.tests import factories

from ckanext.questionnaire.model import Answer, Question

UNKNOWN = "11111111-2222-3333-4444-555555555555"


@pytest.fixture
def sysadmin(questionnaire_db):
    return factories.SysadminWithToken()


@pytest.fixture
def user(questionnaire_db):
    return factories.UserWithToken()


@pytest.fixture
def answer(app, user, add_question):
    """The id of an existing answer."""
    app.post("/answers", data={add_question(): "Red"}, headers=auth(user))
    return model.Session.query(Answer).one().id


def auth(user):
    return {"Authorization": user["token"]}


def answers():
    model.Session.expire_all()
    return [answer.answer_text for answer in model.Session.query(Answer)]


def call(app, action, user, **data):
    return app.post(
        f"/api/3/action/{action}", json=data, headers=auth(user))


class TestQuestion:

    def test_answer_page(self, app, user):
        response = app.post("/answers", data={UNKNOWN: "Red"},
                            headers=auth(user))

        assert response.status_code == 404
        assert answers() == []

    def test_answer_api(self, app, user, add_question):
        response = call(app, "answer_create", user,
                        **{add_question(): "Red", UNKNOWN: "Red"})

        assert response.status_code == 404
        assert answers() == []

    @pytest.mark.parametrize("method", ["get", "post"])
    @pytest.mark.parametrize("page", ["edit", "delete"])
    def test_sysadmin_pages(self, app, sysadmin, add_question, page, method):
        add_question()

        response = getattr(app, method)(
            f"/{UNKNOWN}/{page}", headers=auth(sysadmin))

        assert response.status_code == 404
        assert model.Session.query(Question).count() == 1


class TestAnswer:

    @pytest.mark.parametrize("method", ["get", "post"])
    def test_edit_page_without_answers(self, app, user, method):
        response = getattr(app, method)(
            f"/answered/{UNKNOWN}/edit", headers=auth(user))

        assert response.status_code == 404

    @pytest.mark.parametrize("own_id", [False, True])
    @pytest.mark.parametrize("method", ["get", "post"])
    def test_edit_page(self, app, user, answer, method, own_id):
        """The id of the user isn't the id of an answer either."""
        answer_id = user["id"] if own_id else UNKNOWN
        data = {"data": {"answered-text": "Blue"}} if method == "post" else {}

        response = getattr(app, method)(
            f"/answered/{answer_id}/edit", headers=auth(user), **data)

        assert response.status_code == 404
        assert answers() == ["Red"]

    @pytest.mark.parametrize("own_id", [False, True])
    def test_api(self, app, user, answer, own_id):
        answer_id = user["id"] if own_id else UNKNOWN

        response = call(app, "answered_question", user, answered_id=answer_id)
        assert response.status_code == 404

        response = call(app, "answered_question_update", user,
                        answered_id=answer_id, updated_answer="Blue")
        assert response.status_code == 404
        assert answers() == ["Red"]

    def test_api_without_an_id(self, app, user, answer):
        """Without an id, all answers of the user are returned."""
        response = call(app, "answered_question", user)

        assert [row["id"] for row in response.json["result"]] == [answer]

    def test_answer_of_another_user(self, app, sysadmin, answer):
        url = f"/answered/{answer}/edit"

        assert app.get(url, headers=auth(sysadmin)).status_code == 404
        response = app.post(url, headers=auth(sysadmin),
                            data={"answered-text": "Blue"})
        assert response.status_code == 404
        assert answers() == ["Red"]
