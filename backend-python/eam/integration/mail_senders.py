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
