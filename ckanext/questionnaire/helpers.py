import csv

import ckan.model as model

from ckan.common import g
from ckan.plugins import toolkit

from ckanext.questionnaire.model import Answer, Question, QuestionOption


def get_question_type():
    types = [{'text': 'Text',
            'value': 'text' },
            {'text': 'Select One',
            'value': 'select_one' },
            {'text': 'Select Many',
            'value': 'select_many' },
            ]
    name='question-type'
    label='Question type'
    id='field-question-type'

    return dict(types=types, name=name, label=label, id=id)


def get_question_require():
    types = [{'text': 'Yes',
            'value': True },
            {'text': 'No',
            'value': False },
            ]
    name='question-required'
    label='Question required'
    id='field-question-required'

    return dict(types=types, name=name, label=label, id=id)


def get_question_text():

    name='question-text'
    label='Question text'
    id='field-question-text'

    return dict(name=name, label=label, id=id)


def get_question_option():

    name='question-option'
    label='Question option'
    id='field-question-option'

    return dict(name=name, label=label, id=id)


def option_list(value):
    """The options from a form or the API, without empty ones.

    A form with one option sends a string, with several a list.
    """
    if not isinstance(value, list):
        value = [value]
    return [option for option in value if option]


def check_and_delete_answered(q_list):
    answered = Answer.get(g.userobj.id)
    if not answered:
        return q_list

    new_list = []

    for question in q_list:
        if question.id in [answ.question_id for answ in answered]:
            continue
        else:
            new_list.append(question)

    return new_list


def _validate(data):

    for key, value in data.items():
        question = model.Session.query(Question).get(key)
        if not question:
            raise toolkit.ObjectNotFound('Question not found')
        if question.mandatory and not value:
            return data, 'Missing value'

    return data, {}


def open_questions(user_id):
    """The required questions that the user still has to answer.

    A select question without options can't be answered at all.
    """
    answered = [answer.question_id for answer in Answer.get(user_id)]
    return [question for question in model.Session.query(Question)
            if question.mandatory and question.id not in answered
            and (question.question_type == "text"
                 or QuestionOption.get(question.id))]


def selected_options(question_id, answer_text):
    """The chosen options of a "select many" answer, as a list.

    One option is stored as its text, several as a PostgreSQL array:
    {Red,"Dark Red","Say \\"hi\\""}
    """
    if not answer_text:
        return []

    options = [option.answer_text for option
               in QuestionOption.get(question_id)]
    is_array = answer_text.startswith("{") and answer_text.endswith("}")
    if answer_text in options or not is_array:
        return [answer_text]

    return next(csv.reader(
        [answer_text[1:-1]], escapechar="\\", doublequote=False))


def is_valid_uuid(value):
    import uuid

    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False
