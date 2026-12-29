"""After login, users with open required questions go to the answers page."""
from urllib.parse import urlsplit

import pytest
from flask import redirect

import ckan.model as model
from ckan.tests import factories

from ckanext.questionnaire.model import Question, answer_table
from ckanext.questionnaire.views import ask_after_login

PASSWORD = "Correct-Password-123"
REMEMBER = "63072000"


@pytest.fixture
def user(questionnaire_db):
    return factories.User(password=PASSWORD)


def login(client, user, url="/user/login", password=PASSWORD, **data):
    data.update({"login": user["name"], "password": password})
    return client.post(url, data=data, follow_redirects=False)


def target(response):
    """The path a login redirects to."""
    assert response.status_code == 302
    return urlsplit(response.headers["Location"]).path


def answer(question_id, user):
    # The model sets the id from the logged-in user, there is none here
    model.Session.execute(answer_table.insert().values(
        id=f"answer-{question_id}", question_id=question_id,
        user_id=user["id"], answer_text="Red"))
    model.Session.commit()


def make_optional(question_id):
    model.Session.query(Question).get(question_id).mandatory = False
    model.Session.commit()


class TestOpenQuestion:

    @pytest.mark.parametrize("question_type,options", [
        ("text", []), ("select_one", ["Red"]), ("select_many", ["Red"])])
    def test_question_types(
            self, app, user, add_question, question_type, options):
        add_question(question_type, options)

        assert target(login(app.test_client(), user)) == "/answers"

    @pytest.mark.parametrize("query", ["next=/about", "came_from=/about"])
    def test_goes_before_other_links(self, app, user, add_question, query):
        add_question()

        response = login(app.test_client(), user, f"/user/login?{query}")

        assert target(response) == "/answers"

    def test_remember_me(self, app, user, add_question):
        add_question()

        response = login(app.test_client(), user, remember=REMEMBER)

        assert target(response) == "/answers"
        assert any(cookie.startswith("remember_token=") for cookie
                   in response.headers.getlist("Set-Cookie"))

    def test_other_language(self, app, user, add_question):
        add_question()

        response = login(app.test_client(), user, "/ro/user/login")

        assert target(response) == "/ro/answers"

    @pytest.mark.ckan_config("ckan.root_path", "/data/{{LANG}}")
    @pytest.mark.parametrize("url,page", [
        ("/user/login", "/data/answers"),
        ("/ro/user/login", "/data/ro/answers")])
    def test_root_path(self, app, user, add_question, url, page):
        """The web server removes /data before CKAN sees the address."""
        add_question()

        assert target(login(app.test_client(), user, url)) == page

    def test_answered_by_another_user(self, app, user, add_question):
        answer(add_question(), factories.User())

        assert target(login(app.test_client(), user)) == "/answers"

    def test_wrong_password(self, app, user, add_question):
        add_question()

        response = login(app.test_client(), user, password="wrong")

        assert response.status_code == 200
        assert "Bad username or password" in response.get_data(as_text=True)

    def test_redirect_without_a_login(self, app, user, add_question):
        """For example a plugin that sends users to another login site."""
        add_question()

        with app.flask_app.test_request_context(
                "/user/login", method="POST"):
            response = ask_after_login(redirect("/other-site"))

        assert target(response) == "/other-site"

    def test_other_pages_stay_reachable(self, app, user, add_question):
        add_question()
        client = app.test_client()
        login(client, user)

        assert client.get("/about").status_code == 200
        response = client.get("/user/me", follow_redirects=False)
        assert target(response).startswith("/dashboard")


@pytest.mark.parametrize("query,page", [
    ("next=/about", "/about"), ("came_from=/about", "/about"),
    ("", "/dashboard/datasets")])
class TestNothingOpen:

    def check(self, app, user, query, page):
        response = login(app.test_client(), user, f"/user/login?{query}")
        assert target(response).rstrip("/") == page

    def test_no_questions(self, app, user, query, page):
        self.check(app, user, query, page)

    def test_all_answered(self, app, user, add_question, query, page):
        answer(add_question(), user)
        self.check(app, user, query, page)

    def test_only_optional(self, app, user, add_question, query, page):
        answer(add_question(), user)
        make_optional(add_question("select_many", ["Red"]))
        self.check(app, user, query, page)

    def test_select_without_options(
            self, app, user, add_question, query, page):
        add_question("select_many")
        self.check(app, user, query, page)

    def test_sysadmin(self, app, add_question, query, page):
        add_question()
        self.check(app, factories.Sysadmin(password=PASSWORD), query, page)


@pytest.mark.ckan_config("beaker.session.type", "memory")  # CKAN 2.10
@pytest.mark.ckan_config("SESSION_TYPE", "redis")  # CKAN 2.11 and later
def test_session_from_before_the_login_is_worthless(app, user, add_question):
    """Otherwise somebody who knows its id is logged in too."""
    def cookies(response):
        return [cookie.split(";")[0].strip() for cookie
                in response.headers.getlist("Set-Cookie")]

    def user_page(cookie):
        return app.test_client(use_cookies=False).get(
            "/answered", headers={"Cookie": cookie}).status_code

    add_question()
    client = app.test_client()
    # The error message starts a session
    before = cookies(login(client, user, password="wrong"))[-1]
    after = cookies(login(client, user))[-1]

    assert user_page(after) == 200
    assert user_page(before) == 404
