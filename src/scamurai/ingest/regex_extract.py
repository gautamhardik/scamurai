"""Deterministic extractors. They always run, so an LLM outage never loses phones, links or amounts."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

import phonenumbers

from scamurai.knowledge import domains

# Latin, Greek, Cyrillic and Armenian letters, so a look-alike domain is read whole.
_LETTERS = "a-z\u00c0-\u024f\u0261\u0370-\u03ff\u0400-\u052f\u0561-\u0587"
_L = "0-9" + _LETTERS
_URL = re.compile(
    r"(?:h(?:tt|xx)ps?://|www\.)[^\s<>\"'`]+"
    rf"|(?<![{_L}_-])(?<![{_L}_-]\.)(?:[{_L}_](?:[{_L}_-]{{0,61}}[{_L}_])?(?:\.|\[\.\]|\(\.\)))+(?:xn--[a-z0-9-]{{2,59}}|[{_LETTERS}]{{2,24}})(?![{_L}_-])"
    r"(?:/[^\s<>\"'`]*)?"
    r"|(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?!\.?\d)(?::\d{1,5})?(?:/[^\s<>\"'`]*)?",
    re.IGNORECASE,
)
# Addresses written so that filters miss them: "sbi-kyc dot in", "sbi-kyc . in", "sbi-kyc。in".
_TLD = r"(?:co\.in|com|in|net|org|co|xyz|top|online|site|info|shop|live|ml|tk|ga|cf|gq|ly|cc|icu|vip|buzz|click)"
# Endings that are never an ordinary word after a comma or full stop.
_SURE_TLD = r"(?:co\.in|com|xyz|ml|tk|gq|icu)"
_SPACED_DOT = [
    re.compile(rf"(?<=[a-z0-9]) *[\[({{] *(?:dot|\.) *[\])}}] *(?={_TLD}\b)", re.IGNORECASE),  # "kyc (dot) com"
    re.compile(rf"(?<=[a-z0-9])(?:,|\. +)(?=(?-i:{_SURE_TLD})\b)", re.IGNORECASE),  # "kyc,com", "kyc. com"
    re.compile(rf"(?:(?<=[a-z0-9]-[a-z0-9]{{2}})|(?<=[a-z0-9]-[a-z0-9]{{3}}))(?:,|\. +)(?=(?-i:{_TLD})\b)",
               re.IGNORECASE),
    re.compile(rf"(?<=[a-z0-9]) *[。｡] *(?={_TLD}\b)", re.IGNORECASE),
    re.compile(rf"(?<=[a-z0-9]) +\.(?={_TLD}\b)", re.IGNORECASE),  # "tinyurl .com"
    # "We met . In the evening" is not an address: spaces on both sides need a hyphenated name or a lower-case ending
    re.compile(rf"(?<=[a-z0-9]) +\. +(?=(?-i:{_TLD})\b)", re.IGNORECASE),
    # "connect the dot in the picture" is not a link: a plain word needs the address to end right there
    re.compile(rf"(?:(?<=[a-z0-9]-[a-z0-9]{{2}})|(?<=[a-z0-9]-[a-z0-9]{{3}})|(?<=-[a-z]{{4}})|(?<=-[a-z]{{6}})) +dot +"
               rf"(?={_TLD}\b)", re.IGNORECASE),
    re.compile(r"(?<=[a-z0-9]) +dot +(?=(?:com|co dot in|xyz|top)\b)|(?<=[a-z0-9]) +dot +(?=in(?:/|[.,;!?]|$))",
               re.IGNORECASE),
]
_EMAIL = re.compile(r"\b[a-z0-9._%+-]{1,64}@[a-z0-9-]{1,63}(?:\.[a-z0-9-]{1,63}){0,8}\.[a-z]{2,24}\b", re.IGNORECASE)
_UPI = re.compile(r"\b[a-z0-9._-]{2,64}@[a-z]{2,20}\b(?!\.[a-z0-9])(?!@)", re.IGNORECASE)
_TOLL_FREE = re.compile(r"\b1(?:800|860)[\s-]?\d{2,4}[\s-]?\d{2,4}(?:[\s-]?\d{2,4})?\b")
_AMOUNT = re.compile(
    r"(?:₹|\brs\.?|\binr\b|rupees?|रु\.?)\s*([\d,]{1,15}(?:\.\d{1,2})?)"
    # bounded, and anchored at the start of a number: unanchored, a long digit run backtracks quadratically
    r"|(?<![\d,.])([\d,]{1,15}(?:\.\d{1,2})?)\s*(?:/-|\brs\b\.?|rupees?|रुपये|रुपए|रु\.?)",
    re.IGNORECASE,
)
_FILE_EXT = {"jpg", "jpeg", "png", "gif", "pdf", "doc", "docx", "apk", "webp", "mp4", "txt", "zip", "html"}


@dataclass(frozen=True)
class Found:
    raw: str
    value: str
    kind: str
    obfuscated: bool = False  # written so as to disguise where it goes


def phones(text: str) -> list[Found]:
    return list(_phones(text))


@lru_cache(maxsize=32)  # the slowest extractor, and several stages need it
def _phones(text: str) -> tuple[Found, ...]:
    out: dict[str, Found] = {}
    for match in phonenumbers.PhoneNumberMatcher(text, "IN", leniency=phonenumbers.Leniency.POSSIBLE):
        num = match.number
        if not phonenumbers.is_possible_number(num):
            continue
        national = str(num.national_number)
        if num.country_code == 91 and national.startswith(("1800", "1860")):
            out.setdefault(national, Found(match.raw_string.strip(), national, "toll_free"))
            continue
        if num.country_code == 91 and len(national) != 10:
            continue
        e164 = phonenumbers.format_number(num, phonenumbers.PhoneNumberFormat.E164)
        out.setdefault(e164, Found(match.raw_string.strip(), e164, "mobile" if national[0] in "6789" else "landline"))
    for m in _TOLL_FREE.finditer(text):
        digits = re.sub(r"\D", "", m.group(0))
        if 8 <= len(digits) <= 11 and not any(f.value.endswith(digits) for f in out.values()):
            out.setdefault(digits, Found(m.group(0).strip(), digits, "toll_free"))
    return tuple(out.values())


def phone_query_variants(value: str) -> list[str]:
    """Formats the same number is written in on the web (one search covers all via OR)."""
    digits = re.sub(r"\D", "", value)
    if value.startswith("+91") and len(digits) == 12:
        n = digits[2:]
        return [n, f"{n[:5]} {n[5:]}", f"+91 {n[:5]} {n[5:]}"]
    if digits.startswith(("1800", "1860")):
        rest = digits[4:]
        return [digits, f"{digits[:4]} {rest}", f"{digits[:4]}-{rest}"]
    return [digits]


def phone_display(value: str) -> str:
    digits = re.sub(r"\D", "", value)
    if value.startswith("+91") and len(digits) == 12:
        return f"+91 {digits[2:7]} {digits[7:]}"
    if digits.startswith(("1800", "1860")):
        rest = digits[4:]
        if len(rest) == 6:  # 1800 11 2211
            return f"{digits[:4]} {rest[:2]} {rest[2:]}"
        return f"{digits[:4]} {rest[:3]} {rest[3:]}" if len(rest) == 7 else f"{digits[:4]} {rest}"  # 1800 425 3800
    return value


def _version_number(before: str, host: str) -> bool:
    """"Version 2.5.1.0" is not an address."""
    return all(len(part) == 1 for part in host.split(".")) or bool(
        re.search(r"\b(?:version|ver|v|release|build|firmware|update|section|clause)\.?\s*$", before, re.IGNORECASE))


def links(text: str) -> list[Found]:
    """Every web link, in order (`value` is its host). The same host can appear with different paths."""
    text = text.replace("\\", "/")  # browsers read "\" as "/"
    plain = text
    for pattern in _SPACED_DOT:
        plain = pattern.sub(".", plain)
    disguised = plain != text
    text, original = plain, text
    # "amazonhr.jobs@ybl" is a UPI ID, not the website amazonhr.jobs (.jobs is a real TLD)
    taken = [m.span() for m in _EMAIL.finditer(text)] + [m.span() for m in _UPI.finditer(text)]
    out: list[Found] = []
    for m in _URL.finditer(text):
        if any(s <= m.start() < e for s, e in taken) or text[m.end():m.end() + 1] == "@":
            continue
        raw = m.group(0).rstrip(".,;:!?)]}'\"")
        host = domains.host_of(raw)
        if not host or not domains.is_valid_public_host(host):
            continue
        if domains.suffix_of(host).split(".")[-1].lower() in _FILE_EXT:
            continue
        if domains.is_ip(host) and not (domains.is_public_ip(host) and (
                "/" in raw or ":" in raw or not _version_number(text[:m.start()], host))):
            continue
        userinfo = re.match(r"https?://[^/?#]*\.[^/?#]*@", raw, re.IGNORECASE)
        obfuscated = bool(userinfo) or (disguised and raw not in original)
        out.append(Found(raw, host, "url", obfuscated))
    return out


def urls(text: str) -> list[Found]:
    """One entry per host."""
    out: dict[str, Found] = {}
    for link in links(text):
        out.setdefault(link.value, link)
    return list(out.values())


_DIGIT_WORD = (r"(?:zero|one|two|three|four|five|six|seven|eight|nine|double|triple|"
               r"shunya|ek|do|teen|char|chaar|paanch|panch|chhe|chhah|saat|aath|nau|"
               r"शून्य|एक|दो|तीन|चार|पांच|पाँच|छह|छः|सात|आठ|नौ|\d)")
_SPELLED_NUMBER = re.compile(rf"(?<!\w){_DIGIT_WORD}(?:[\s,.-]+{_DIGIT_WORD}){{6,}}(?!\w)", re.IGNORECASE)
_HANDLE = re.compile(r"(?<![\w@./])@[a-z][a-z0-9_.]{3,}\b", re.IGNORECASE)


# Digits broken up with odd characters ("98765*43210") or with letters for digits ("9876O43210").
_BROKEN_NUMBER = re.compile(r"(?<![\w@./])\+?(?:[\dOoIl][*_|~#^=•·]{0,3}){8,}[\dOoIl](?![\w@])")
_NAMED_ID = re.compile(
    r"\b(?:telegram|whats ?app|signal|instagram|insta|skype)\b[^.\n]{0,20}?\b(?:id|handle|user ?name)\b\s*[:\-]?\s*\S+",
    re.IGNORECASE)
_QR = re.compile(r"\bqr\b|क्यूआर", re.IGNORECASE)
_BANK_CODE = re.compile(r"\bifsc\b|\b[A-Z]{4}0[A-Z0-9]{6}\b", re.IGNORECASE)


def _broken_numbers(text: str) -> int:
    return sum(1 for m in _BROKEN_NUMBER.finditer(text)
               if sum(c.isdigit() for c in m.group(0)) >= 7 and not m.group(0).lstrip("+").isdigit())


def unsearchable_contacts(text: str) -> int:
    """Ways to reach (or pay) the sender that can't be looked up: "@sbi_help", a number spelled in words or broken
    up, a QR code, a bank account and IFSC code."""
    found = sum(1 for rx in (_HANDLE, _SPELLED_NUMBER, _NAMED_ID) for _ in rx.finditer(text))
    return found + _broken_numbers(text) + bool(_QR.search(text)) + bool(_BANK_CODE.search(text))


def without_addresses(text: str) -> str:
    """The text with links, emails and payment IDs blanked out: "google" in a Forms link isn't a claim to be Google."""
    for rx in (_EMAIL, _UPI, _URL):
        text = rx.sub(" ", text)
    return text


def emails(text: str) -> list[Found]:
    out: dict[str, Found] = {}
    for m in _EMAIL.finditer(text):
        addr = m.group(0).lower()
        domain = addr.split("@", 1)[1]
        if domains.is_valid_public_host(domain):
            out.setdefault(addr, Found(m.group(0), addr, "email"))
    return list(out.values())


def upi_ids(text: str) -> list[Found]:
    email_set = {e.value for e in emails(text)}
    out: dict[str, Found] = {}
    for m in _UPI.finditer(text):
        vpa = m.group(0).lower()
        if vpa in email_set or any(e.startswith(vpa + ".") for e in email_set):
            continue
        out.setdefault(vpa, Found(m.group(0), vpa, "upi"))
    return list(out.values())


def amounts(text: str) -> list[Found]:
    out: list[Found] = []
    seen: set[int] = set()
    for m in _AMOUNT.finditer(text):
        num = (m.group(1) or m.group(2) or "").replace(",", "")
        try:
            paise = round(float(num) * 100)
        except ValueError:
            continue
        if paise <= 0 or paise in seen:
            continue
        seen.add(paise)
        out.append(Found(m.group(0).strip(), str(paise), "amount"))
    return out


def rupees(paise: str | int) -> str:
    value = int(paise) / 100
    whole = int(value)
    s = str(whole)
    if len(s) > 3:  # Indian grouping: 1,23,456
        head, tail = s[:-3], s[-3:]
        head = re.sub(r"(\d)(?=(\d{2})+$)", r"\1,", head)
        s = f"{head},{tail}"
    return f"₹{s}" if value == whole else f"₹{s}.{round((value - whole) * 100):02d}"
