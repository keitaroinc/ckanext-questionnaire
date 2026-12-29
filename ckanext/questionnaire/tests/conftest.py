import pytest


@pytest.fixture
def questionnaire_db(with_plugins, clean_db):
    """A clean database with empty tables of the extension."""
    from ckanext.questionnaire.utils import drop_db, init_db

    drop_db()
    init_db()


@pytest.fixture
def add_question(questionnaire_db):
    """A function that saves a question with options and returns its id."""
    import ckan.model as model
    from ckanext.questionnaire.model import Question, QuestionOption

    def add(question_type="text", options=()):
        question = Question()
        question.question_text = "Favourite colour?"
        question.question_type = question_type
        model.Session.add(question)
        model.Session.commit()
        for text in options:
            option = QuestionOption()
            option.question_id = question.id
            option.answer_text = text
            model.Session.add(option)
        model.Session.commit()
        return question.id

    return add
