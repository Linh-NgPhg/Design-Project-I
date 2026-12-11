"""Điểm duy nhất ghi log lỗi và chuyển ngoại lệ thành phản hồi JSON { error: { code, message } }."""
from flask import jsonify, request
from werkzeug.exceptions import HTTPException, RequestEntityTooLarge

from ..errors import AppError


def register_error_handlers(app, log):
    def to_response(e):
        return jsonify({'error': e.to_json()}), e.status

    @app.errorhandler(AppError)
    def app_error(e):
        return to_response(e)

    @app.errorhandler(RequestEntityTooLarge)
    def too_large(e):
        return to_response(AppError('E-FILE-SIZE'))

    @app.errorhandler(HTTPException)
    def http_error(e):
        return e  # 404/405 của định tuyến: giữ phản hồi mặc định

    @app.errorhandler(Exception)
    def unhandled(e):
        log('error', {'event': 'unhandled', 'reason': str(e), 'path': request.path})
        return to_response(AppError('E-INTERNAL'))
