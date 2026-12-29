import pytest


@pytest.fixture
def questionnaire_db(with_plugins, clean_db):
    """A clean database with empty tables of the extension."""
    from ckanext.questionnaire.utils import drop_db, init_db

    drop_db()
    init_db()
