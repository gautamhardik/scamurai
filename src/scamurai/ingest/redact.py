"""Remove secrets a frightened user might paste (OTPs, PINs, passwords, card, account, Aadhaar and PAN
numbers) before any text leaves the machine. Phone numbers and links are kept: they're what Scamurai checks.

This covers text only. A screenshot is sent to the AI reader as it is, which the page says before upload."""

from __future__ import annotations

import re

_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
# Grouped 4-4-4, or 12 contiguous digits right after the word Aadhaar. Any other bare 12-digit run must pass
# Aadhaar's own checksum: it is more often a phone number with its 91 prefix, which must be kept.
_AADHAAR = re.compile(r"\b[2-9]\d{3}[ -]\d{4}[ -]\d{4}\b|(?:aadhaa?r|आधार)\D{0,15}\b([2-9]\d{11})\b", re.IGNORECASE)
_AADHAAR_BARE = re.compile(r"(?<![\d@])[2-9]\d{11}(?![\d@])")
_PAN = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b(?!@|\.\w)", re.IGNORECASE)

_CODE_WORD = r"(?:otp|one[\s-]?time[\s-]?(?:password|pin|code)|verification code|security code|login code|ओटीपी)"
# "Your OTP is 482913". Never across a full stop or a phone number: "Don't share your OTP. Call 1800 1234".
_OTP_AFTER = re.compile(rf"({_CODE_WORD}[^\d.!?।\n]{{0,25}}?)(?<!\d)(\d{{4,8}})(?![\d]|[\s-]\d)", re.IGNORECASE)
# "482913 is your OTP", "482913 is the One Time Password for…", "482913 आपका ओटीपी है"
_OTP_BEFORE = re.compile(
    rf"(?<![\d.,/-])(\d{{4,8}})((?:\s*(?:is|as|hai|है|:|=|-)\s*|\s+)(?:(?:your|the|an?|aapka|आपका)\s+)?"
    rf"(?:[^\W\d]+\s+){{0,2}}?{_CODE_WORD})", re.IGNORECASE)
_G_CODE = re.compile(r"\b(G-)(\d{6})\b")
_SECRET_NUMBER = re.compile(
    r"\b((?:cvv|cvc|(?:(?:atm|upi|debit card|card|mobile|m)[\s-]?)?pin(?![\s-]*code))\s*(?:number|no\.?)?\s*"
    r"(?:is|hai|:|=|-)?\s*)(\d{3,6})(?![\d]|[\s-]\d)", re.IGNORECASE)
_PASSWORD = re.compile(r"\b((?:password|passcode|passwd|pwd)\s*(?:[:=]|is\s*:?)\s*)(\S*[\d!@#$%^&*_]\S*|(?<=[:=])\S+|(?<=[:=]\s)\S+)",
                       re.IGNORECASE)
_ACCOUNT = re.compile(r"((?:\ba/?c|\bacct|\baccount|खाता)\.?\s*(?:no\.?|number|num)?\s*(?:is|:|-)?\s*)(\d{9,18})\b",
                      re.IGNORECASE)

_VERHOEFF_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
               [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
               [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
               [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
_VERHOEFF_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
               [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
               [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def _luhn_ok(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = int(ch)
        if alt:
            d = d * 2 - 9 if d > 4 else d * 2
        total += d
        alt = not alt
    return total % 10 == 0


def _verhoeff_ok(digits: str) -> bool:
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = _VERHOEFF_D[c][_VERHOEFF_P[i % 8][int(ch)]]
    return c == 0


def redact_pii(text: str) -> tuple[str, list[str]]:
    kinds: list[str] = []

    def account(m: re.Match[str]) -> str:
        kinds.append("account")
        return f"{m.group(1)}[account number removed]"

    text = _ACCOUNT.sub(account, text)

    def card(m: re.Match[str]) -> str:
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            kinds.append("card")
            return "[card number removed]"
        return m.group(0)

    text = _CARD.sub(card, text)

    def aadhaar(m: re.Match[str]) -> str:
        kinds.append("aadhaar")
        if m.group(1):  # keep the "Aadhaar" label, drop only the digits
            return m.group(0)[: m.start(1) - m.start(0)] + "[ID number removed]"
        return "[ID number removed]"

    text = _AADHAAR.sub(aadhaar, text)

    def bare_aadhaar(m: re.Match[str]) -> str:
        if re.match(r"91[6-9]", m.group(0)) or not _verhoeff_ok(m.group(0)):
            return m.group(0)
        kinds.append("aadhaar")
        return "[ID number removed]"

    text = _AADHAAR_BARE.sub(bare_aadhaar, text)
    text, n = _PAN.subn("[PAN removed]", text)
    if n:
        kinds.append("pan")
    for pattern, replacement, kind in (
        (_OTP_BEFORE, r"[code removed]\2", "otp"),
        (_OTP_AFTER, r"\1[code removed]", "otp"),
        (_G_CODE, r"\1[code removed]", "otp"),
        (_SECRET_NUMBER, r"\1[code removed]", "pin"),
        (_PASSWORD, r"\1[password removed]", "password"),
    ):
        text, n = pattern.subn(replacement, text)
        if n:
            kinds.append(kind)
    return text, sorted(set(kinds))
