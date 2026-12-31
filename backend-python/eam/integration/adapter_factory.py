"""Chọn bản cài đặt theo EMAIL_MODE (mock | school); mã nghiệp vụ không đổi khi chuyển (QS-01)."""
from .email_system_adapter import EmailSystemAdapter
from .email_system_gateway import assert_gateway
from .mail_senders import MockMailSender, SchoolApiMailSender, SmtpMailSender
from .mock_email_system_adapter import MockEmailSystemAdapter


def create_gateway(config):
    if config.email_mode == 'school':
        return assert_gateway(EmailSystemAdapter(config.school.api_url, config.school.api_token))
    return assert_gateway(MockEmailSystemAdapter())


def create_mail_sender(config):
    s = config.smtp
    if s.host:
        return SmtpMailSender(s.host, s.port, s.user, s.password, s.sender)
    if config.email_mode == 'school':
        return SchoolApiMailSender(config.school.api_url, config.school.api_token, s.sender)
    return MockMailSender()
