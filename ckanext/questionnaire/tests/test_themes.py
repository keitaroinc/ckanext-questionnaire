"""The templates must work in both themes of CKAN 2.12."""
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

import ckan.model as model
import ckan.plugins.toolkit as tk
from ckan.tests import factories

import ckanext.questionnaire
from ckanext.questionnaire.model import answer_table

# Classes and attributes of Bootstrap 2 and 3. CKAN's Bootstrap 5 ignores them.
OLD_NAMES = re.compile(
    r"(?<![\w-])(control-label|table-condensed|pull-(left|right)|btn-(default|"
    r"xs)|img-responsive|sr-only|help-block|input-group-addon|glyphicon|panel|"
    r"well|(label|badge)-\w+|col-\w\w-(offset|push|pull)-\d+|"
    r"data-(toggle|dismiss|target))(?![\w-])"
    r"|class(es)?_?\s*=[^=>]*[\"'\s]hidden[\"'\s]")

THEMES = [
    pytest.param("templates", id="classic"),
    pytest.param("templates-midnight-blue", id="midnight-blue",
                 marks=pytest.mark.skipif(
                     not tk.check_ckan_version(min_version="2.12"),
                     reason="Midnight Blue is new in CKAN 2.12")),
]


@pytest.fixture(params=THEMES)
def theme(request, ckan_config, monkeypatch):
    public = request.param.replace("templates", "public")
    monkeypatch.setitem(
        ckan_config, "ckan.base_templates_folder", request.param)
    monkeypatch.setitem(ckan_config, "ckan.base_public_folder", public)
    return request.param


@pytest.fixture
def open_page(theme, questionnaire_db, app):
    """Open a page as a sysadmin.

    CKAN reads the theme when the plugins are loaded, so the order of the
    fixtures matters: theme, plugins, app.
    """
    user = factories.SysadminWithToken()

    def open_url(url):
        response = app.get(url, headers={"Authorization": user["token"]})
        assert response.status_code == 200
        # Be sure that the page really uses the theme (page.html is also ours)
        template = app.flask_app.jinja_env.get_template("footer.html")
        assert Path(template.filename).parent.name == theme
        return BeautifulSoup(response.data, "html.parser")

    open_url.user = user
    return open_url


def add_answer(user, question_id, text):
    model.Session.execute(answer_table.insert().values(
        id="answer-1", question_id=question_id, user_id=user["id"],
        answer_text=text))
    model.Session.commit()


@pytest.mark.parametrize("url,active", [
    ("/dashboard/datasets", "/dashboard/datasets"),
    ("/answers", "/answers"),
    ("/answered", "/answered"),
])
def test_dashboard_links(open_page, theme, add_question, url, active):
    add_question()

    page = open_page(url)

    # In one menu: tabs in the classic theme, the sidebar in Midnight Blue
    menu = page.select_one("#content a[href='/dashboard/groups']").find_parent(
        "ul")
    links = [link["href"] for link in menu.select("a")]
    assert links == ["/dashboard/datasets", "/dashboard/organizations",
                     "/dashboard/groups", "/answers", "/answered"]
    assert [link["href"] for link in menu.select("li.active a")] == [active]
    assert len(page.select("#content a[href='/answers'] .fa")) == 1
    in_sidebar = menu.find_parent("aside") is not None
    assert in_sidebar == (theme == "templates-midnight-blue")


@pytest.mark.parametrize("question_type,options", [
    ("text", []), ("select_one", ["Red"]), ("select_many", ["Red"])])
def test_labels_and_fields_have_the_style_of_the_theme(
        open_page, add_question, question_type, options):
    question_id = add_question(question_type, options)

    page = open_page("/answers")
    label = page.find("label", string="Favourite colour?")
    assert "form-label" in label["class"]

    add_answer(open_page.user, question_id, "Red")
    page = open_page("/answered/answer-1/edit")
    assert "form-control" in page.select_one("[name=question-text]")["class"]
    if question_type == "select_many":
        label = page.find("label", string="Favourite colour?")
        assert "form-label" in label["class"]


def test_sysadmin_pages(open_page, add_question):
    question_id = add_question("select_one", ["Red"])

    for url in ("/add_questions", "/questions"):
        page = open_page(url)
        assert page.select_one(".account a[href='/add_questions']")
        # The themes style tabs only inside a page header
        tabs = page.select("#content .page-header .nav-tabs li")
        assert [tab.a["href"] for tab in tabs] == [
            "/add_questions", "/questions"]
        assert [tab.a["href"] for tab in tabs if "active" in tab.get(
            "class", [])] == [url]
    assert "table-sm" in page.find("table")["class"]

    page = open_page(f"/{question_id}/edit")
    assert page.select_one("#question_edit_form [name=question-text]")

    page = open_page(f"/{question_id}/delete")
    box = page.select_one("#confirm-question-delete-form").find_parent("section")
    assert {"col-md-6", "offset-md-3"} <= set(box["class"])

    assert open_page("/user/").select_one("a[href='/download_answers']")


def test_no_old_bootstrap_names():
    folder = Path(ckanext.questionnaire.__file__).parent
    files = [*folder.glob("templates/**/*.html"), *folder.glob("assets/js/*.js")]
    assert len(files) > 5

    found = {(path.name, match.group()) for path in files
             for match in OLD_NAMES.finditer(path.read_text())}

    assert not found
