"""密码规则：至少 10 位，必须同时包含字母与数字。"""
import re

from django.core.exceptions import ValidationError

MIN_LENGTH = 10


class LetterDigitValidator:
    def validate(self, password, user=None):
        if len(password) < MIN_LENGTH:
            raise ValidationError(f"密码至少 {MIN_LENGTH} 位", code="password_too_short")
        if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
            raise ValidationError("密码必须同时包含字母与数字", code="password_no_letter_or_digit")

    def get_help_text(self):
        return f"密码至少 {MIN_LENGTH} 位，且同时包含字母与数字"
