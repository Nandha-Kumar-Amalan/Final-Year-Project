from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from twilio.base.exceptions import TwilioException
from twilio.rest import Client

DOTENV_PATH = Path(__file__).resolve().parent / ".env"
load_dotenv(dotenv_path=DOTENV_PATH)


def _env(name: str, default: str = "") -> str:
    # Some editors save .env with UTF-8 BOM, which can prefix the first key.
    # Accept both normal and BOM-prefixed key names to avoid silent mock mode.
    return os.getenv(name, os.getenv(f"\ufeff{name}", default))


TWILIO_SID = _env("TWILIO_SID", "")
TWILIO_TOKEN = _env("TWILIO_TOKEN", "")
TWILIO_FROM = _env("TWILIO_FROM", "")
ALERT_TO = _env("ALERT_TO", "")
ALERT_TO_LIST = _env("ALERT_TO_LIST", "")

PHONE_RE = re.compile(r"^\+[1-9]\d{7,14}$")
E164_RE = re.compile(r"\+[1-9]\d{7,14}")
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


class DeliveryError(Exception):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


def _refresh_twilio_config() -> None:
    # Reload .env so a rotated token starts working immediately without server restart.
    load_dotenv(dotenv_path=DOTENV_PATH, override=True)
    global TWILIO_SID, TWILIO_TOKEN, TWILIO_FROM, ALERT_TO, ALERT_TO_LIST
    TWILIO_SID = (_env("TWILIO_SID", "") or _env("TWILIO_ACCOUNT_SID", "")).strip()
    TWILIO_TOKEN = (_env("TWILIO_TOKEN", "") or _env("TWILIO_AUTH_TOKEN", "")).strip()
    TWILIO_FROM = _env("TWILIO_FROM", "").strip()
    ALERT_TO = _env("ALERT_TO", "").strip()
    ALERT_TO_LIST = _env("ALERT_TO_LIST", "").strip()


def _split_recipients(raw: str) -> list[str]:
    # Normalize common formatting mistakes like spaces/newlines/semicolon.
    cleaned = raw.replace("\n", ",").replace(";", ",").strip()
    if not cleaned:
        return []
    # If two E.164 numbers are accidentally concatenated, keep as invalid token.
    return [x.strip() for x in cleaned.split(",") if x.strip()]


def _normalize_phone_token(raw: str) -> str:
    token = str(raw or "").strip()
    if not token:
        return ""
    token = token.replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if token.startswith("00"):
        token = f"+{token[2:]}"
    return token


def _is_valid_recipient(number: str) -> bool:
    if not PHONE_RE.match(number):
        return False

    digits = number[1:]
    # India mobile numbers should be +91 followed by a 10-digit mobile number
    # starting with 6-9. This catches common accidental extra-digit mistakes.
    if digits.startswith("91"):
        return len(digits) == 12 and digits[2] in {"6", "7", "8", "9"}
    return True


def _parse_recipients() -> tuple[list[str], list[str]]:
    _refresh_twilio_config()
    values = []
    if ALERT_TO_LIST.strip():
        values.extend(_split_recipients(ALERT_TO_LIST))
    if ALERT_TO.strip():
        values.append(ALERT_TO.strip())

    seen: set[str] = set()
    valid: list[str] = []
    invalid: list[str] = []
    for n in values:
        normalized = _normalize_phone_token(n)
        if not _is_valid_recipient(normalized):
            invalid.append(n)
            continue
        if normalized in seen:
            continue
        seen.add(normalized)
        valid.append(normalized)
    return valid, invalid


def configured_recipients() -> list[str]:
    valid, _ = _parse_recipients()
    return valid


def recipient_validation() -> dict[str, Any]:
    valid, invalid = _parse_recipients()
    warnings: list[str] = []
    raw_list = _split_recipients(ALERT_TO_LIST)
    if ALERT_TO_LIST and "+" in ALERT_TO_LIST and "," not in ALERT_TO_LIST and len(raw_list) > 1:
        warnings.append("ALERT_TO_LIST appears to contain concatenated numbers; use comma-separated E.164 values.")
    if invalid:
        warnings.append("Some recipient numbers are invalid or not supported by the configured numbering rules.")
    if not valid:
        warnings.append("No valid recipient numbers configured.")
    return {
        "valid_recipients": valid,
        "invalid_recipients": invalid,
        "warnings": warnings,
        "recipient_count": len(valid),
    }


def twilio_ready() -> bool:
    _refresh_twilio_config()
    return bool(TWILIO_SID and TWILIO_TOKEN and TWILIO_FROM)


def _mask_phone(number: str) -> str:
    digits = "".join(ch for ch in str(number) if ch.isdigit())
    if len(digits) <= 4:
        return f"+{'x' * len(digits)}" if digits else "unknown"
    return f"+{digits[:4]}{'x' * max(0, len(digits) - 8)}{digits[-4:]}"


def _sanitize_twilio_error(exc: Exception, to_number: str | None = None) -> str:
    code = getattr(exc, "code", None)
    if code == 20003:
        return "Twilio authentication failed (code 20003). Check TWILIO_SID/TWILIO_TOKEN."
    if code == 21211:
        target = _mask_phone(to_number or "")
        return f"Invalid destination number: {target}"

    text = str(getattr(exc, "msg", "") or str(exc)).strip()
    if not text:
        return "SMS delivery failed"

    text = ANSI_RE.sub("", text)
    text = E164_RE.sub(lambda m: _mask_phone(m.group(0)), text)
    text = " ".join(text.split())
    first_sentence = text.split(". ", 1)[0].strip()
    if code and f"(code {code})" not in first_sentence:
        first_sentence = f"{first_sentence} (code {code})".strip()
    if len(first_sentence) > 160:
        first_sentence = first_sentence[:157].rstrip() + "..."
    return first_sentence or "SMS delivery failed"


def _compact_sms_message(message: str) -> str:
    lines = [line.strip() for line in str(message or "").splitlines() if line.strip()]
    if not lines:
        return "Wildlife alert. Stay safe."

    def _pick(prefixes: list[str]) -> str:
        for line in lines:
            lower = line.lower()
            for p in prefixes:
                if lower.startswith(p):
                    return line
        return ""

    headline = _pick(["wildlife alert"])
    if not headline:
        headline = re.sub(r"\s*\([^)]*(?:error|exception|http|timeout)[^)]*\)\s*$", "", lines[0], flags=re.IGNORECASE)
        headline = headline or lines[0]

    compact_parts = [headline]
    for prefixes in (
        ["animal:"],
        ["location:"],
        ["time:"],
        ["risk level:"],
        ["ai advisory:"],
        ["forest ranger contact:"],
        ["live map:"],
        ["image:"],
        ["ref:"],
    ):
        line = _pick(prefixes)
        if line:
            compact_parts.append(line)
    compact = " | ".join(compact_parts)

    # Trial accounts prepend a fixed prefix, so keep the application payload short.
    if len(compact) > 350:
        compact = compact[:347].rstrip() + "..."
    return compact


def _send_and_confirm(
    client: Client, *, body: str, to_number: str, media_url: str | None = None
) -> tuple[bool, Exception | None]:
    kwargs: dict[str, Any] = {"body": body, "from_": TWILIO_FROM, "to": to_number}
    if media_url:
        kwargs["media_url"] = [media_url]

    try:
        resp = client.messages.create(**kwargs)
    except TwilioException as exc:
        return False, exc

    sid = getattr(resp, "sid", "")
    if not sid:
        return True, None

    for _ in range(3):
        time.sleep(1)
        refreshed = client.messages(sid).fetch()
        if getattr(refreshed, "status", "") != "failed":
            continue

        error_code = getattr(refreshed, "error_code", None)
        if error_code:
            message = getattr(refreshed, "error_message", None) or f"Twilio delivery failed ({error_code})"
            return False, DeliveryError(message, code=error_code)
        return False, DeliveryError("Twilio delivery failed")

    return True, None


def send_sms_alert(message: str) -> str:
    _refresh_twilio_config()
    if not (TWILIO_SID and TWILIO_TOKEN and TWILIO_FROM and ALERT_TO):
        print(f"[SMS-MOCK] {message}")
        return "mock"

    try:
        client = Client(TWILIO_SID, TWILIO_TOKEN)
        resp = client.messages.create(body=message, from_=TWILIO_FROM, to=ALERT_TO)
        return str(resp.sid)
    except TwilioException as e:
        print(f"[SMS-ERROR] {_sanitize_twilio_error(e, ALERT_TO)}")
        return "error"


def send_sms_bulk_alert(message: str, recipients: list[str], media_url: str | None = None) -> dict[str, Any]:
    _refresh_twilio_config()
    recipients = [r.strip() for r in recipients if r and r.strip()]
    if not recipients:
        return {"mode": "none", "sent_to": [], "failed_to": []}

    if not twilio_ready():
        print(f"[SMS-MOCK-BULK] to={recipients} msg={message}")
        return {"mode": "mock", "sent_to": recipients, "failed_to": []}

    client = Client(TWILIO_SID, TWILIO_TOKEN)
    sent_to: list[str] = []
    failed_to: list[str] = []
    errors: list[dict[str, str]] = []
    for to_number in recipients:
        ok, err = _send_and_confirm(client, body=message, to_number=to_number, media_url=media_url or None)
        if not ok and media_url:
            # Retry text-only when media is not supported in region/channel.
            ok, err = _send_and_confirm(client, body=message, to_number=to_number)

        if ok:
            sent_to.append(to_number)
            continue

        if err is not None:
            if getattr(err, "code", None) == 30044:
                compact_message = _compact_sms_message(message)
                ok, retry_err = _send_and_confirm(client, body=compact_message, to_number=to_number)
                if ok:
                    sent_to.append(to_number)
                    continue
                err = retry_err

            error_text = _sanitize_twilio_error(err, to_number)
        else:
            error_text = "SMS delivery failed"

        print(f"[SMS-ERROR] to={_mask_phone(to_number)} err={error_text}")
        failed_to.append(to_number)
        errors.append({"to": _mask_phone(to_number), "error": error_text})
    return {"mode": "twilio", "sent_to": sent_to, "failed_to": failed_to, "errors": errors}


def send_online_alert(payload: dict) -> None:
    print(f"[ONLINE-ALERT] {payload}")
