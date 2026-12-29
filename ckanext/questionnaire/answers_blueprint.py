import csv
import io

from flask import Response

import ckan.model as model
from ckan.common import g

from ckanext.questionnaire.helpers import selected_options
from ckanext.questionnaire.model import Answer, Question

HEADER = ["Username", "User Fullname", "User email", "Question", "Answer ",
          "Date answered"]


def safe_cell(value):
    """A text that Excel and LibreOffice don't run as a formula."""
    if isinstance(value, str) and value.startswith(
            ("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def answer_row(answer):
    question = Question.get(answer.question_id)
    user = model.User.get(answer.user_id)

    text = answer.answer_text
    if question.question_type == "select_many":
        text = "; ".join(selected_options(question.id, text))

    # A purged user only has an id left
    person = ([user.name, user.fullname, user.email] if user
              else [answer.user_id, "", ""])
    return person + [question.question_text, text, answer.date_answered]


def download_answers():
    if not (g.userobj and g.userobj.sysadmin):
        return Response("Page Not Found", status=400)

    # In memory: a file would leave names and emails on the server
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(HEADER)
    for answer in model.Session.query(Answer):
        writer.writerow([safe_cell(cell) for cell in answer_row(answer)])

    return Response(stream.getvalue(), mimetype="text/csv", headers={
        "Content-Disposition": "attachment; filename=answers.csv"})
