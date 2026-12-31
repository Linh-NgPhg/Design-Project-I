"""Xử lý tiếng Việt, sinh địa chỉ email và mật khẩu tạm của cán bộ."""
import re
import secrets
import unicodedata

from ..config import EMAIL_DOMAIN

_COMBINING = re.compile('[̀-ͯ]')


def strip_accents(s):
    """Bỏ dấu tiếng Việt, chuyển về chữ thường không dấu."""
    s = unicodedata.normalize('NFD', str(s or ''))
    return _COMBINING.sub('', s).replace('đ', 'd').replace('Đ', 'D').lower()


def base_local_part(full_name, academic_year):
    """
    Sinh phần local của email theo quy ước của Trường:
    tên + "." + chữ cái đầu của họ và đệm + 2 số cuối năm nhập học. VD: Nguyễn Văn A, 2024-2030 -> a.nv24.
    """
    parts = [p for p in re.split(r'\s+', re.sub(r'[^a-z\s]', ' ', strip_accents(full_name))) if p]
    if not parts:
        return None
    given = parts[-1]
    initials = ''.join(p[0] for p in parts[:-1])
    m = re.search(r'([0-9]{4})', str(academic_year or ''))
    yy = m.group(1)[2:] if m else ''
    return f"{given}{'.' + initials if initials else ''}{yy}"


def generate_address(full_name, academic_year, is_taken):
    """Trả địa chỉ chưa bị dùng: thêm đuôi số (2, 3, ...) khi trùng. is_taken(address) -> bool."""
    base = base_local_part(full_name, academic_year)
    if not base:
        return None
    for n in range(1, 1000):
        addr = f"{base}{'' if n == 1 else n}{EMAIL_DOMAIN}"
        if not is_taken(addr):
            return addr
    raise RuntimeError('Không sinh được địa chỉ email duy nhất')


def generate_initial_password(length=10):
    """Mật khẩu tạm ngẫu nhiên cho cán bộ, có chữ hoa, chữ thường, chữ số; bỏ ký tự dễ nhầm (0/O, 1/l/I)."""
    upper, lower, digits = 'ABCDEFGHJKLMNPQRSTUVWXYZ', 'abcdefghijkmnopqrstuvwxyz', '23456789'
    chars = [secrets.choice(upper), secrets.choice(lower), secrets.choice(digits)]
    chars += [secrets.choice(upper + lower + digits) for _ in range(length - 3)]
    secrets.SystemRandom().shuffle(chars)
    return ''.join(chars)
