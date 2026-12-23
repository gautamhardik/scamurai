"""The only texts that may be rated LOW_RISK: a bare number or link, or a routine notice about something done.

This is an allow-list. Every sentence has to match one of the shapes below from start to end; anything else is
content nobody has checked, so the verdict stays UNVERIFIED.
"""

from __future__ import annotations

import re
from functools import lru_cache

from scamurai.ingest import regex_extract as rx
from scamurai.knowledge import domains
from scamurai.knowledge.normalize import clean, fold

_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
_AMT = r"(?:(?:rs|inr|₹) ?\d[\d,]*(?:\.\d{1,2})?(?:/-)?)"
_DATE = rf"(?:\d{{1,2}}[-/ ](?:\d{{1,2}}|{_MONTH})(?:[-/ ]\d{{2,4}})?)"
_DAY = rf"(?:today|tomorrow|tonight|(?:mon|tues|wednes|thurs|fri|satur|sun)day|{_DATE})"
_ACC = (r"(?:(?:your |aapke |आपके )?(?:bank )?(?:a/c|ac|acct|account|credit card|debit card|card|खाते|खाता)"
        r"(?: no| number)?(?: ending(?: with| in)?)?(?: ?[x*]*\d{2,6}| ?\[account number removed\])?)")
_WHO = r"(?:vpa )?(?:@id|(?!(?:you|your|our|us|me)\b)[a-z0-9&'-]+(?: (?!(?:you|your|our|us|me)\b)[a-z0-9&'-]+)?)"
_TAIL = (rf"(?: (?:on|dated) {_DATE}| at \d{{1,2}}:\d{{2}}(?: ?[ap]m)?| (?:to|from|at|towards)(?: {_WHO})?"
         r"| (?:by|via|through|using) (?:upi|neft|imps|rtgs)| \(?(?:upi )?(?:ref|txn|utr)(?: no| id)? ?:? ?\d+\)?)*")
_DONE = r"(?:(?:has been|have been|is|was) )?(?:debited|credited|withdrawn|spent|received|paid)"
_CODE = r"(?:\d{4,8}|\[code removed\])"
_SECRET = r"(?:otp|pin|password|cvv|card details|ओटीपी|पिन|पासवर्ड)"
_PHONE = r"(?:@ph|\d{3,6})"

_TRANSACTION = (
    rf"{_AMT} {_DONE}(?: (?:from|to|on|in|into|using) {_ACC})?{_TAIL}",
    rf"{_ACC} (?:has been |is |was )?(?:debited|credited)(?: (?:by|with|for))? {_AMT}{_TAIL}",
    rf"{_ACC} (?:me|mein|se) {_AMT} (?:credit|debit) (?:hue|hua|ho gaye|ho gaya|kiye gaye)(?: hain| hai)?(?: \(salary\))?",
    rf"{_ACC} (?:से|में) {_AMT} (?:निकाले|जमा|डेबिट|क्रेडिट)(?: किए| हुए)?(?: गए| हुए)?(?: हैं| है)?",
    rf"(?:(?:available|avl|current) )?(?:bal|balance)(?: is)? ?:? ?{_AMT}",
    rf"उपलब्ध (?:शेष|बैलेंस)(?: राशि)? ?:? ?{_AMT}",
    rf"(?:your )?payment of {_AMT} (?:has been |was |is )?(?:received|successful)",
    rf"recharge of {_AMT}(?: (?:is |was )?successful)(?: for (?:your )?(?:number )?@ph)?",
)
_STATUS = (
    rf"(?:your |the )?(?:account |credit card |card |monthly |e-?)?(?:statement|bill|invoice|salary slip|receipt)"
    rf"(?: for (?:the month of )?{_MONTH}(?: \d{{2,4}})?)?(?: (?:of|for) {_AMT})? (?:is )?(?:now )?"
    r"(?:ready|generated|available)(?: (?:at|on) @link| to view)?",
    r"(?:you can )?(?:view|track|check|download)(?: (?:it|your order|your statement|your bill|the status))?"
    r"(?: (?:at|on))? (?:@link|our website|the app|our app)",
    rf"(?:your )?order(?: of '[^']{{1,40}}'| (?:no |id |number )?#?[a-z0-9-]*\d[a-z0-9-]*)? (?:has been |is |was )?"
    rf"(?:dispatched|shipped|delivered|out for delivery|packed|confirmed|placed)"
    rf"(?: (?:and )?(?:will (?:arrive|be delivered)|is expected|arriving)(?: (?:by|on))? {_DAY})?",
    r"(?:aapka |aapke )?(?:order|parcel) (?:raaste (?:me|mein) hai|(?:deliver|ship|dispatch) ho (?:gaya|chuka) hai)",
    r"(?:आपका )?(?:ऑर्डर|पार्सल) डिलीवर हो (?:गया|चुका) है",
)
_OTP = (
    rf"(?:{_CODE} is (?:your |the )?(?:otp|code|one time password)|(?:your )?(?:otp|one time password) is {_CODE})"
    r"(?: (?:for|to) (?:log ?in|sign ?in|transaction|payment|booking|verification|registration)(?: (?:to|on|at))?)?",
    rf"(?:आपका )?ओटीपी {_CODE} है",
)
_VALIDITY = (r"(?:(?:it|this otp) is )?valid (?:for|till) \d+ ?(?:minutes?|mins?|hours?)",)
_WARNING = (
    rf"(?:please )?(?:do not|don't|never) (?:share|disclose|reveal)(?: (?:your|this|the|it|{_SECRET}|or|and))*"
    r"(?: with (?:anyone|anybody))?(?: (?:including|even)(?: with)?(?: bank)? (?:staff|employees))?",
    rf"(?:we |bank )?(?:never|does not|do not|will never) (?:asks?|calls?)(?: you)?(?: for)?(?: (?:your|{_SECRET}|or|and))+",
    r"(?:इसे |अपना ओटीपी )?किसी के साथ (?:साझा|शेयर) (?:न|ना|मत) करें",
    r"किसी को (?:भी )?(?:अपना )?(?:ओटीपी |पिन )?(?:न|ना|मत) (?:बताएं|बताएँ|बताइए)",
    rf"बैंक कभी (?:भी )?(?:आपसे )?(?:आपका )?{_SECRET} नहीं (?:मांगता|माँगता)",
    r"(?:ise |apna otp |otp )?kisi (?:ke saath|ko)(?: bhi)? (?:share |otp )?(?:mat|na) (?:kare\w*|bataye\w*|batayen|batao)",
)
_CONTACT = (
    r"(?:if )?(?:this )?(?:was |is )?not (?:done by )?you",
    r"(?:(?:for (?:help|queries|support|assistance)|if (?:this was )?not you|if you (?:did not|didn't) (?:do|make) this"
    r"(?: transaction| payment)?) )?(?:please )?(?:call|contact|dial)(?: us)?(?: (?:on|at))? "
    rf"{_PHONE}(?: to (?:block|report)(?: your card| it| this)?)?",
    rf"(?:helpline|customer care|customer support|toll[- ]free)(?: number| no)?(?: is)? ?:? ?{_PHONE}",
    rf"(?:यदि|अगर) आपने (?:यह )?(?:लेन-देन |ट्रांज़ैक्शन )?नहीं किया(?: है)? तो {_PHONE} पर (?:कॉल|संपर्क) करें",
    rf"agar (?:aapne )?(?:yeh )?(?:transaction )?nahi kiya(?: hai)? to {_PHONE} (?:par )?call kare\w*",
)
_SHAPES = tuple(re.compile(p) for p in (*_TRANSACTION, *_STATUS, *_VALIDITY, *_CONTACT))
_OTP_SHAPES = tuple(re.compile(p) for p in _OTP)
_WARNINGS = tuple(re.compile(p) for p in _WARNING)

# Words that may surround a number or link being looked up without saying anything of their own.
_LOOKUP = frozenset(
    "@link @ph @id helpline customer care support number no toll free toll-free official website site link is this "
    "real genuine fake safe check kya yeh ye asli hai the a of alert notice thank you happy journey".split())
_ABBREVIATION = re.compile(r"\b(rs|no|ref|avl|bal|a/c|acct|dr|mr|mrs)\.\s*(?=[\w₹\[])")
_SPLIT = re.compile(r"[.!?।]+(?=\s|$)|[\n;|]+|\s[-–—]\s|(?:^|\s)[-–—](?=[a-z])")
_GREETING = re.compile(r"^(?:dear(?: (?:customer|sir|madam|user|member))?|hi|hello|प्रिय ग्राहक)\b ?:?")


@lru_cache(maxsize=1)
def _brands() -> re.Pattern[str]:
    names = {a.lower() for org in domains.orgs() for a in (*org.aliases, org.name) if len(a) >= 3}
    return re.compile(r"(?<![\w@./-])(?:" + "|".join(re.escape(n) for n in sorted(names, key=len, reverse=True))
                      + r")(?![\w@-]|\.\w)")


def _plain(text: str) -> str:
    """Lower-case text with links, numbers and payment IDs replaced by markers."""
    text = fold(clean(text))
    for found in rx.phones(text):
        text = text.replace(found.raw, " @ph ")
    text = rx._EMAIL.sub(" @id ", text)
    text = rx._UPI.sub(" @id ", text)
    text = rx._URL.sub(" @link ", text).lower()
    return _ABBREVIATION.sub(r"\1 ", text)


def only_notices(text: str) -> bool:
    """True when nothing is left over once contact lines, completed-action notices and warnings are set aside."""
    otp = warned = False
    for part in _SPLIT.split(_plain(text)):
        # brand names and punctuation carry no meaning of their own here
        sentence = _brands().sub(" ", part or "")
        sentence = re.sub(r",(?!\d)|:(?!\d)", " ", sentence)
        sentence = _GREETING.sub("", " ".join(sentence.split())).strip(" -–—")
        if not sentence or all(word in _LOOKUP for word in sentence.split()):
            continue
        if any(p.fullmatch(sentence) for p in _WARNINGS):
            warned = True
        elif any(p.fullmatch(sentence) for p in _OTP_SHAPES):
            otp = True
        elif not any(p.fullmatch(sentence) for p in _SHAPES):
            return False
    return warned or not otp  # an OTP notice is only routine when it says not to share the code
