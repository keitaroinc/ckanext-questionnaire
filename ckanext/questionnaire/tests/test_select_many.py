"""Reading "select many" answers as they are stored in the database.

One chosen option is stored as its text, several as a PostgreSQL array.
"""
import pytest
from bs4 import BeautifulSoup

import ckan.model as model
from ckan.tests import factories

from ckanext.questionnaire.model import Answer, answer_table

OPTIONS = ["Red", "Dark Red", "Red, dark", 'Say "hi"', "back\\slash",
           "{braces}", "NULL", "it's", "Črna"]

# Rows as version 1.2.0 saves them.
ROWS = [
    ("Red", ["Red"]),
    ("Dark Red", ["Dark Red"]),
    ("Red, dark", ["Red, dark"]),
    ('Say "hi"', ['Say "hi"']),
    ("{braces}", ["{braces}"]),
    ('{Red,"Dark Red"}', ["Red", "Dark Red"]),
    ('{"Dark Red","Red, dark"}', ["Dark Red", "Red, dark"]),
    ('{Red,"Dark Red","Red, dark","Say \\"hi\\"","back\\\\slash",'
     '"{braces}","NULL",it\'s,Črna}', OPTIONS),
    (None, []),
]


@pytest.fixture
def user(questionnaire_db):
    return factories.UserWithToken()


@pytest.fixture
def question(add_question):
    return add_question("select_many", OPTIONS)


def auth(user):
    return {"Authorization": user["token"]}


def add_row(question, user, text):
    """An answer row as an older version saved it. Returns its id."""
    answer_id = "old-answer"
    model.Session.execute(answer_table.insert().values(
        id=answer_id, question_id=question, user_id=user["id"],
        answer_text=text))
    model.Session.commit()
    return answer_id


def stored():
    model.Session.expire_all()
    return model.Session.query(Answer).one().answer_text


def ticked(page):
    return [box["value"] for box in BeautifulSoup(page.body, "html.parser")
            .select("input[type=checkbox][checked]")]


@pytest.mark.parametrize("text,chosen", ROWS)
def test_edit_page_ticks_the_chosen_options(app, user, question, text, chosen):
    answer_id = add_row(question, user, text)

    page = app.get(f"/answered/{answer_id}/edit", headers=auth(user))

    assert page.status_code == 200
    assert ticked(page) == chosen


@pytest.mark.parametrize("text,chosen", ROWS)
def test_answered_page_shows_the_chosen_options(
        app, user, question, text, chosen):
    add_row(question, user, text)

    page = app.get("/answered", headers=auth(user))

    cell = BeautifulSoup(page.body, "html.parser").select("tbody td")[2]
    assert list(cell.stripped_strings) == chosen


@pytest.mark.parametrize("text,chosen", [row for row in ROWS if row[1]])
def test_saving_the_edit_page_keeps_the_answer(
        app, user, question, text, chosen):
    answer_id = add_row(question, user, text)
    url = f"/answered/{answer_id}/edit"

    page = app.get(url, headers=auth(user))
    app.post(url, data={"question-type": ticked(page)}, headers=auth(user))

    assert stored() == text


@pytest.mark.parametrize("text,chosen", [row for row in ROWS if row[1]])
def test_answers_are_stored_as_before(app, user, question, text, chosen):
    app.post("/answers", data={question: chosen}, headers=auth(user))

    assert stored() == text


def test_option_that_was_removed_later(app, user, add_question):
    question = add_question("select_many", ["Red", "Blue"])
    add_row(question, user, '{Red,"Dark Red"}')

    page = app.get("/answered/old-answer/edit", headers=auth(user))
    assert ticked(page) == ["Red"]

    page = app.get("/answered", headers=auth(user))
    cell = BeautifulSoup(page.body, "html.parser").select("tbody td")[2]
    assert list(cell.stripped_strings) == ["Red", "Dark Red"]
