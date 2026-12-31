"""Bảng định tuyến theo hợp đồng REST của báo cáo (mục 3.2.2)."""
from flask import Blueprint, jsonify

from ..middleware.auth import require_auth


def routes(services, c, sessions):
    r = Blueprint('api', __name__)
    guards = {True: require_auth(services.repos, sessions), 'admin': require_auth(services.repos, sessions, admin=True),
              'temporary': require_auth(services.repos, sessions, allow_temporary_password=True), False: lambda view: view}

    def add(rule, method, name, protected=True):
        r.add_url_rule(rule, endpoint=name, view_func=guards[protected](c[name]), methods=[method])

    r.add_url_rule('/health', endpoint='health', view_func=lambda: jsonify({'status': 'ok'}), methods=['GET'])
    add('/auth/login', 'POST', 'login', protected=False)
    add('/auth/logout', 'POST', 'logout', protected=False)
    add('/auth/me', 'GET', 'me', protected='temporary')
    add('/auth/change-password', 'POST', 'change_password', protected='temporary')

    add('/staff', 'GET', 'staff_list', protected='admin')
    add('/staff', 'POST', 'staff_create', protected='admin')
    add('/staff/<staff_id>', 'PATCH', 'staff_update', protected='admin')
    add('/staff/<staff_id>/reset-password', 'POST', 'staff_reset_password', protected='admin')

    add('/dashboard', 'GET', 'dashboard')
    add('/templates/<type>', 'GET', 'template')
    add('/imports', 'POST', 'upload')
    add('/imports/<batch_id>', 'GET', 'preview')
    add('/imports/<batch_id>/confirm', 'POST', 'confirm')
    add('/imports/<batch_id>/credentials', 'GET', 'credentials')

    add('/revocations', 'GET', 'revocations')
    add('/revocations/<batch_id>', 'GET', 'revocation')
    add('/revocations/<batch_id>/notifications', 'POST', 'send_notices')
    add('/revocations/<batch_id>/notifications/retry', 'POST', 'retry_notices')

    add('/jobs/<job_id>', 'GET', 'job')
    add('/accounts', 'GET', 'accounts')
    add('/accounts/<email_id>', 'GET', 'account')

    add('/work-records', 'GET', 'records')
    add('/work-records/<record_id>', 'GET', 'record')
    add('/work-records/<record_id>/export', 'GET', 'export_record')
    add('/work-records/<record_id>/decision', 'GET', 'decision')
    add('/metrics', 'GET', 'metrics')
    return r
