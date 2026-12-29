"""The plugin starts, and its tables and models work.

On CKAN 2.12 (SQLAlchemy 2.0) not even the import worked at first.
"""
import pytest
import sqlalchemy as sa

import ckan.model as model
import ckan.plugins as plugins
from ckan.tests import factories

from ckanext.questionnaire.cli import questionnaire
from ckanext.questionnaire.model import Answer, QuestionOption, answer_table

TABLES = {"question", "question_option", "answer"}


def table_names():
    return set(sa.inspect(model.meta.engine).get_table_names())


@pytest.mark.usefixtures("with_plugins")
def test_plugin_is_loaded():
    assert plugins.plugin_loaded("questionnaire")


def test_commands_create_and_delete_only_our_tables(questionnaire_db, cli):
    model.Session.remove()

    result = cli.invoke(questionnaire, ["delete-db"])
    assert not result.exception
    ckan_tables = table_names()
    assert not TABLES & ckan_tables
    assert {"user", "package"} <= ckan_tables

    result = cli.invoke(questionnaire, ["init-db"])
    assert not result.exception
    assert table_names() == ckan_tables | TABLES


def test_options_and_answers_know_their_question(add_question):
    question_id = add_question("select_one", ["Red"])
    model.Session.execute(answer_table.insert().values(
        id="answer-1", question_id=question_id,
        user_id=factories.User()["id"], answer_text="Red"))
    model.Session.commit()

    [option] = QuestionOption.get(question_id)
    assert option.question.id == question_id
    assert Answer.get_by_id("answer-1").question.id == question_id
