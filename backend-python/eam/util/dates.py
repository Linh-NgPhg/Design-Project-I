from datetime import date, datetime, timedelta, timezone

from ..config import NOTICE_TO_DELETION_DAYS, RETENTION_YEARS

UTC = timezone.utc


def utcnow():
    return datetime.now(UTC)


def to_utc(d):
    """Chuẩn hóa về datetime UTC: nhận datetime (không múi giờ được coi là UTC), date hoặc chuỗi ISO."""
    if isinstance(d, str):
        d = datetime.fromisoformat(d)
    elif isinstance(d, date) and not isinstance(d, datetime):
        d = datetime(d.year, d.month, d.day)
    if d.tzinfo is None:
        return d.replace(tzinfo=UTC)
    return d.astimezone(UTC)


def ymd(d):


def iso(d):
    """Dạng ISO 8601 như Date.toISOString() của JavaScript: 2026-12-01T09:00:00.000Z."""
    return to_utc(d).isoformat(timespec='milliseconds').replace('+00:00', 'Z')


def compute_deletion_date(sent_at):
    """Ngày dự kiến xóa = ngày gửi PL.01 cộng 30 ngày (SR-F04)."""
    return ymd(to_utc(sent_at) + timedelta(days=NOTICE_TO_DELETION_DAYS))


def compute_retention_until(archived_at):
    """Hạn lưu hồ sơ = ngày lập hồ sơ cộng 5 năm (DR-04). 29/02 rơi vào năm không nhuận thì thành 01/03."""
    try:
        d = d.replace(year=d.year + RETENTION_YEARS)
    except ValueError:
        d = d.replace(year=d.year + RETENTION_YEARS, month=3, day=1)
    return ymd(d)
