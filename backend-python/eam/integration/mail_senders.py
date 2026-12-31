"""Bộ gửi thư: MockMailSender (giả lập), SmtpMailSender (SMTP thật), SchoolApiMailSender (gửi qua API của hệ thống email Trường)."""
import json
import smtplib
from email.message import EmailMessage


class MockMailSender:
    def __init__(self):
        self.sent = []
        self.fail_for = set()

    def send(self, to, subject, text):
        if to in self.fail_for:
            raise RuntimeError('smtp_error')
        self.sent.append({'to': to, 'subject': subject, 'text': text})


class SmtpMailSender:
    def __init__(self, host, port, user, password, sender, timeout=30):
        self.host, self.port, self.user, self.password, self.sender, self.timeout = host, port, user, password, sender, timeout

    def send(self, to, subject, text):
        msg = EmailMessage()
        msg['From'] = self.sender
        msg['To'] = to
        msg['Subject'] = subject
        msg.set_content(text)
        if self.port == 465:
            smtp = smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout)
        else:
            smtp = smtplib.SMTP(self.host, self.port, timeout=self.timeout)
        with smtp:
            if self.port != 465:
                smtp.ehlo()
                if smtp.has_extn('starttls'):
                    smtp.starttls()
                    smtp.ehlo()
            if self.user:
                smtp.login(self.user, self.password)
            smtp.send_message(msg)


class SchoolApiMailSender:
    """Gửi thư qua API của hệ thống email Trường (Microsoft 365: Graph sendMail). Webmail mô phỏng cài đặt POST /messages."""

    def __init__(self, api_url, api_token, sender, fetch_impl=None):
        from .email_system_adapter import urllib_fetch
        self.base, self.token, self.sender = api_url.rstrip('/'), api_token, sender
        self.fetch = fetch_impl or urllib_fetch

    def send(self, to, subject, text):
        body = json.dumps({'from': self.sender, 'to': to, 'subject': subject, 'text': text}).encode('utf-8')
        status = self.fetch(self.base + '/messages', 'POST', {'Content-Type': 'application/json', 'Authorization': f'Bearer {self.token}'}, body)
        if status not in (200, 201, 202):
            reason = 'không tìm thấy hộp thư người nhận' if status == 404 else 'hệ thống email từ chối yêu cầu'
            raise RuntimeError(f'Gửi thư thất bại: {reason} (HTTP {status})')
