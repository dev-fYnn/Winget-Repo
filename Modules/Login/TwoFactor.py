import hashlib
import hmac
import json
import pyotp
import secrets
import time
import segno

from datetime import datetime, timedelta

from Modules.Config import Config
from Modules.Database.Database import SQLiteDatabase
from Modules.Encryption import encrypt_text, decrypt_text
from settings import TOTP_DIGITS, TOTP_PERIOD, TOTP_WINDOW, RECOVERY_CODE_COUNT, _RECOVERY_ALPHABET, MAX_FAILS, LOCK_MINUTES


def match_totp(secret: str, code: str, now: float | None = None) -> int | None:
    code = (code or "").replace(" ", "")
    if len(code) != TOTP_DIGITS or not code.isdigit():
        return None

    totp = pyotp.TOTP(secret, digits=TOTP_DIGITS, interval=TOTP_PERIOD)
    current = int((time.time() if now is None else now) // TOTP_PERIOD)
    matched = None
    for step in range(current - TOTP_WINDOW, current + TOTP_WINDOW + 1):
        if pyotp.utils.strings_equal(totp.generate_otp(step), code):
            matched = step
    return matched


def provisioning_uri(secret: str, username: str, issuer: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=username, issuer_name=issuer)


def qr_svg(uri: str) -> str | None:
    if segno is None:
        return None
    return segno.make(uri, error="m").svg_inline(scale=5, border=2, dark="#000000", light="#ffffff")


def generate_recovery_codes() -> list[str]:
    codes = []
    for _ in range(RECOVERY_CODE_COUNT):
        raw = "".join(secrets.choice(_RECOVERY_ALPHABET) for _ in range(10))
        codes.append(f"{raw[:5]}-{raw[5:]}")
    return codes


def _normalize_recovery(code: str) -> str:
    return (code or "").replace("-", "").replace(" ", "").upper()


def _hash_recovery(code: str) -> str:
    return hashlib.sha256(_normalize_recovery(code).encode()).hexdigest()


def _is_recovery_format(code: str) -> bool:
    norm = _normalize_recovery(code)
    return len(norm) == 10 and all(c in _RECOVERY_ALPHABET for c in norm)


def _encrypt(secret: str) -> str:
    return encrypt_text(Config.ENCRYPTION_KEY, secret)


def _decrypt(value: str) -> str:
    return decrypt_text(Config.ENCRYPTION_KEY, value)


def is_2fa_enabled(user_id: str) -> bool:
    with SQLiteDatabase() as db:
        data = db.get_User_TOTP(user_id)
    return bool(data and data.get('TOTP_ENABLED') == 1)


def get_2fa_status(user_id: str) -> dict:
    with SQLiteDatabase() as db:
        data = db.get_User_TOTP(user_id)

    if not data:
        return {"enabled": False, "pending": False, "recovery_left": 0}

    enabled = data.get('TOTP_ENABLED') == 1
    try:
        recovery_left = len(json.loads(data.get('TOTP_RECOVERY') or "[]"))
    except (ValueError, TypeError):
        recovery_left = 0
    return {"enabled": enabled, "pending": (not enabled and bool(data.get('TOTP_SECRET'))), "recovery_left": recovery_left}


def begin_setup(user_id: str) -> str:
    secret = pyotp.random_base32()
    with SQLiteDatabase() as db:
        db.set_User_TOTP_Secret(user_id, _encrypt(secret))
    return secret


def get_pending_secret(user_id: str) -> str | None:
    with SQLiteDatabase() as db:
        data = db.get_User_TOTP(user_id)
    if data and data.get('TOTP_ENABLED') == 0 and data.get('TOTP_SECRET'):
        return _decrypt(data['TOTP_SECRET'])
    return None


def cancel_setup(user_id: str):
    with SQLiteDatabase() as db:
        data = db.get_User_TOTP(user_id)
        if data and data.get('TOTP_ENABLED') == 0:
            db.clear_User_TOTP(user_id)


def confirm_setup(user_id: str, code: str) -> list[str] | None:
    with SQLiteDatabase() as db:
        data = db.get_User_TOTP(user_id)
        if not data or data.get('TOTP_ENABLED') != 0 or not data.get('TOTP_SECRET'):
            return None

        step = match_totp(_decrypt(data['TOTP_SECRET']), code)
        if step is None:
            return None

        codes = generate_recovery_codes()
        db.enable_User_TOTP(user_id, step, json.dumps([_hash_recovery(c) for c in codes]))
    return codes


def disable_2fa(user_id: str):
    with SQLiteDatabase() as db:
        db.clear_User_TOTP(user_id)


def regenerate_recovery_codes(user_id: str) -> list[str]:
    codes = generate_recovery_codes()
    with SQLiteDatabase() as db:
        db.update_User_TOTP_Recovery(user_id, json.dumps([_hash_recovery(c) for c in codes]))
    return codes


def verify_second_factor(user_id: str, code: str) -> str:
    code = (code or "").strip()

    with SQLiteDatabase() as db:
        data = db.get_User_TOTP(user_id)
        if not data or data.get('TOTP_ENABLED') != 1 or not data.get('TOTP_SECRET'):
            return "disabled"

        locked_until = data.get('TOTP_LOCKED_UNTIL')
        if locked_until:
            try:
                if datetime.now() < datetime.fromisoformat(locked_until):
                    return "locked"
            except ValueError:
                pass

        step = match_totp(_decrypt(data['TOTP_SECRET']), code)
        if step is not None and db.consume_User_TOTP_Step(user_id, step):
            db.reset_User_TOTP_Fails(user_id)
            return "ok"

        if step is None and _is_recovery_format(code):
            try:
                hashes = json.loads(data.get('TOTP_RECOVERY') or "[]")
            except (ValueError, TypeError):
                hashes = []

            candidate = _hash_recovery(code)
            matched = None
            for h in hashes:
                if hmac.compare_digest(h, candidate):
                    matched = h
            if matched is not None:
                hashes.remove(matched)
                db.update_User_TOTP_Recovery(user_id, json.dumps(hashes))
                db.reset_User_TOTP_Fails(user_id)
                return "ok"

        db.register_User_TOTP_Fail(user_id, MAX_FAILS, datetime.now() + timedelta(minutes=LOCK_MINUTES))
    return "invalid"
