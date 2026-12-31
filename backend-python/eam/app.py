from datetime import date, datetime
from pathlib import Path

from flask import Flask, abort, g, request, send_from_directory
from flask.json.provider import DefaultJSONProvider

from . import correlation
from .controllers import controllers
from .errors import AppError
from .logger import noop_log
from .middleware.error_handler import register_error_handlers
from .middleware.session_store import SessionStore
from .middleware.upload import max_request_bytes
from .routes import routes
from .util.dates import iso

FRONTEND_DIST = Path(__file__).resolve().parents[2] / 'frontend' / 'dist'


def _json_default(o):
    if isinstance(o, datetime):
        return iso(o)
    if isinstance(o, date):
        return o.isoformat()
    return DefaultJSONProvider.default(o)


class JSONProvider(DefaultJSONProvider):
    """JSON: giữ tiếng Việt, giữ thứ tự khóa, thời điểm dạng ISO 8601 (…Z)."""
    ensure_ascii = False
    sort_keys = False
    default = staticmethod(_json_default)


def register_correlation(app):
    """Mỗi yêu cầu có một mã tương quan (X-Request-Id), đi vào log, job và phản hồi."""
    @app.before_request
    def start_correlation():
        incoming = request.headers.get('X-Request-Id', '')
        cid = incoming if 0 < len(incoming) <= 64 and incoming.replace('-', '').isalnum() else correlation.new_id()
        g.correlation_id = cid
        g.correlation_token = correlation.set_id(cid)

    @app.after_request
    def expose_correlation(res):
        res.headers['X-Request-Id'] = g.get('correlation_id', '')
        return res

    @app.teardown_request
    def end_correlation(_exc):
        token = g.pop('correlation_token', None)
        if token is not None:
            correlation.reset(token)


def create_app(services, log=noop_log, secure_cookies=False, frontend_dist=FRONTEND_DIST):
    app = Flask(__name__, static_folder=None)
    app.json = JSONProvider(app)
    app.config['MAX_CONTENT_LENGTH'] = max_request_bytes(services.config)
    sessions = SessionStore()
    app.extensions['eam'] = {'services': services, 'sessions': sessions}

    register_correlation(app)

    @app.before_request
    def reject_bad_json():
        if request.is_json and request.get_data() and request.get_json(silent=True) is None:
            raise AppError('E-ROW', 'Nội dung yêu cầu không hợp lệ.')

    app.register_blueprint(routes(services, controllers(services, sessions, secure_cookies), sessions), url_prefix='/api/v1')

    dist = Path(frontend_dist)
    if dist.is_dir():
        @app.get('/', defaults={'path': ''})
        @app.get('/<path:path>')
        def spa(path):
            if path.startswith('api/'):
                abort(404)
            if path and (dist / path).is_file():
                return send_from_directory(dist, path)
            return send_from_directory(dist, 'index.html')

    register_error_handlers(app, log)
    return app
