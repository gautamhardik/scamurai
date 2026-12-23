"""Remove secrets a frightened user might paste (OTPs, PINs, passwords, card, account, Aadhaar and PAN
numbers) before any text leaves the machine. Phone numbers and links are kept: they're what Scamurai checks.

This covers text only. A screenshot is sent to the AI reader as it is, which the page says before upload."""

from __future__ import annotations

import re
from collections.abc import Callable

from scamurai.knowledge.normalize import same_length_view, strip_invisible

_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b|\b\d{4}(?P<s>[ ._-]{1,3})\d{4}(?P=s)\d{4}(?P=s)\d{1,7}\b")
# Grouped 4-4-4, or 12 digits right after the word Aadhaar. Any other bare 12-digit run must pass
# Aadhaar's own checksum: it is more often a phone number with its 91 prefix, which must be kept.
_AADHAAR = re.compile(r"\b[2-9]\d{3}(?P<s>[ ._-]{1,3})\d{4}(?P=s)\d{4}\b|"
                      r"(?:aadh?aa?r|आधार)\D{0,25}?\b(?P<v>[2-9]\d{3}[ ._-]{0,3}\d{4}[ ._-]{0,3}\d{4})\b", re.IGNORECASE)
_AADHAAR_BARE = re.compile(r"(?<![\d@])[2-9]\d{11}(?![\d@])")
_PAN = re.compile(r"\b(?P<v>[A-Z]{5}\d{4}[A-Z]|[A-Z]{5}-\d{4}-[A-Z])\b(?!@|\.\w)|"
                  r"\bpan\b[^\n\d]{0,20}?\b(?P<w>[A-Z]{5} ?\d{4} ?[A-Z])\b", re.IGNORECASE)

# "code" alone counts too, unless it names something that is meant to be shared.
_CODE_WORD = (r"(?:\bo[ .-]?t[ .-]?p\b|one[\s-]?time[\s-]?(?:password|pin|code)|ओटीपी|"
              r"(?<!pin )(?<!promo )(?<!coupon )(?<!discount )(?<!referral )(?<!area )(?<!std )(?<!zip )(?<!postal )"
              r"(?<!error )(?<!booking )(?<!order )(?<!tracking )(?<!country )(?<!offer )(?<!pin)\bcode\b|कोड(?<!पिन कोड))")
# Four to eight digits, possibly typed in groups or one at a time: "48 29 13", "482-913", "4 8 2 9 1 3".
_DIGITS = r"(?<![\d.,/])(?P<v>\d{4,8}|\d{2,4}(?:[ -]\d{2,4}){1,3}|\d(?:[ -]\d){3,7})(?![\d]|[\s-]\d|[.,/]\d)"
# Never across a sentence end unless nothing but punctuation follows: "Don't share your OTP. Call 1800 1234".
_OTP_AFTER = re.compile(rf"{_CODE_WORD}(?:[^\d.!?।\n]{{0,25}}?|[ \t]*[.:\n][ \t\n]*){_DIGITS}", re.IGNORECASE)
_OTP_BEFORE = re.compile(
    rf"{_DIGITS}(?:\s*(?:is|as|hai|है|:|=|-)\s*|\s+)(?:(?:your|the|an?|my|aapka|आपका)\s+)?(?:[^\W\d]+\s+){{0,2}}?{_CODE_WORD}",
    re.IGNORECASE)
# Once a code has been mentioned: "It is 482913". And "Use 482913 to log in".
_OTP_LATER = re.compile(rf"\b(?:it is|it's|its|number is|woh hai)\s*:?\s*{_DIGITS}", re.IGNORECASE)
_OTP_USE = re.compile(rf"\buse\s+{_DIGITS}(?=\s+(?:to|as|for)\s+(?:log|sign|verify|otp))", re.IGNORECASE)
_G_CODE = re.compile(r"\bG-(?P<v>\d{6})\b")
_SECRET_NUMBER = re.compile(
    r"(?:\b(?:cvv|cvc|(?:(?:atm|upi|debit card|card|mobile|m)[\s-]?)?pin(?![\s-]*code))|पिन(?!\s*कोड))"
    r"\s*(?:number|no\.?|नंबर)?\s*(?:is|hai|है|:|=|-)?\s*(?P<v>\d(?:[ -]?\d){2,5})(?![\d]|[\s-]\d)", re.IGNORECASE)
_PASS_WORD = r"(?:\b(?:password|passcode|passwd|pwd)\b|\bpass(?=\s*[:=])|पासवर्ड)"
# The whole value after "password is / : / -", to the end of the clause.
_PASSWORD_SAID = re.compile(
    rf"{_PASS_WORD}\s*(?:is\b|hai\b|है|:|=|->|-\s)(?!\s*:?\s*(?:(?:your|the|an?|same|not|required|incorrect|wrong|changed|"
    r"expired|sent|ready|case|protected|removed)\b|\[))\s*:?\s*(?P<v>[^\s:\[][^\n]{0,59}?)(?=[.,;!?]+(?:\s|$)|\s+(?:and|aur)\s|\n|।|$)",
    re.IGNORECASE)
# "my password hunter2": no "is", but the next word looks like a password.
_PASSWORD_BARE = re.compile(rf"(?:{_PASS_WORD}|\b(?:net ?banking|login) id\b)[ \t]+"
                            r"(?P<v>(?=[^\s,;]*[\d@#$%^&*_])[^\s,;\[\]]{4,}?)(?=[.,;!?]*(?:\s|$))", re.IGNORECASE)
_ACCOUNT = re.compile(r"(?:\ba/?c\b|\bacct\b|\baccount\b|खाता)\.?\s*(?:no\.?|number|num|नंबर)?\s*(?:is\b|:|-|=|है|hai\b)?"
                      r"\s*:?\s*(?P<v>\d(?:[ -]?\d){8,17})(?!\d)", re.IGNORECASE)
_MONEY_BEFORE = re.compile(r"(?:₹|\brs\.?|\binr)\s*$", re.IGNORECASE)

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
    text = strip_invisible(text)

    def cut(pattern: re.Pattern[str], label: str, kind: str, keep: Callable[[re.Match[str], str], bool] | None = None) -> None:
        """Replace the secret part of each match. Matching runs on a same-length simplified copy (other digit
        scripts, look-alike letters), so the rest of the message is left exactly as written."""
        nonlocal text
        view = same_length_view(text)
        out, done = [], 0
        for m in pattern.finditer(view):
            group = next((g for g in ("v", "w") if m.groupdict().get(g)), 0)
            start, end = m.span(group)
            if start < done or (keep and keep(m, view[:start])):
                continue
            out += [text[done:start], label]
            done = end
            kinds.append(kind)
        text = "".join(out) + text[done:]

    def not_card(m: re.Match[str], _: str) -> bool:
        digits = re.sub(r"\D", "", m.group(0))
        return not (13 <= len(digits) <= 19 and _luhn_ok(digits))

    def not_aadhaar(m: re.Match[str], _: str) -> bool:
        return bool(re.match(r"91[6-9]", m.group(0))) or not _verhoeff_ok(m.group(0))

    def not_code(m: re.Match[str], before: str) -> bool:
        return not 4 <= len(re.sub(r"\D", "", m.group("v"))) <= 8 or bool(_MONEY_BEFORE.search(before))

    cut(_ACCOUNT, "[account number removed]", "account")
    cut(_CARD, "[card number removed]", "card", not_card)
    cut(_AADHAAR, "[ID number removed]", "aadhaar")
    cut(_AADHAAR_BARE, "[ID number removed]", "aadhaar", not_aadhaar)
    cut(_PAN, "[PAN removed]", "pan")
    mentions_code = bool(re.search(_CODE_WORD, same_length_view(text), re.IGNORECASE))
    cut(_OTP_BEFORE, "[code removed]", "otp", not_code)
    cut(_OTP_AFTER, "[code removed]", "otp", not_code)
    cut(_OTP_USE, "[code removed]", "otp", not_code)
    if mentions_code:
        cut(_OTP_LATER, "[code removed]", "otp", not_code)
    cut(_G_CODE, "[code removed]", "otp")
    cut(_SECRET_NUMBER, "[code removed]", "pin")
    cut(_PASSWORD_SAID, "[password removed]", "password")
    cut(_PASSWORD_BARE, "[password removed]", "password")
    return text, sorted(set(kinds))
