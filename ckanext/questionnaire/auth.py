import ckan.plugins.toolkit as toolkit


def answer_create(context, data_dict):
    # For anonymous API calls auth_user_obj is an object too, without a name.
    if not context.get('user'):
        raise toolkit.NotAuthorized
    return {'success': True}


def question_edit(context, data_dict):
    return {'success': False}


def question_delete(context, data_dict):
    return {'success': False}


def question_create(context, data_dict):
    return {'success': False}


def question_list(context, data_dict):
    return {'success': False}