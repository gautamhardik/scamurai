"""Regressions from the final detection audit: what may be LOW_RISK, redaction, story-shaped scams and speed.

Same offline harness as test_adversarial.py.
"""

import json
import time

import pytest

from scamurai.i18n import LEVELS, UI
from scamurai.ingest import regex_extract as rx
from scamurai.ingest.redact import redact_pii
from scamurai.ingest.validate import validate_input
from scamurai.knowledge.notices import only_notices
from scamurai.llm.extract import extract_claims

from .test_adversarial import FLAGGED, HELPLINE, SBI, check, claim, ids

__all__ = ["check"]  # the fixture


# ------------------------------------------------------------------ LOW_RISK is an allow-list
@pytest.mark.parametrize("text", [
    "SBI notice: अपना पैसा नए खाते में ट्रांसफर करें।",
    "SBI: ATM pin dalo.",
    "SBI: your card number and expiry are required to continue.",
    "SBI: keep the OTP ready, our officer needs it.",
    "SBI: add beneficiary Ramesh Kumar and remit Rs 5000 to him.",
    "Rs 500 debited from your A/c XX1234. To reverse it, our team needs your card digits.",
    "Your statement is ready. Our officer will visit to collect your old card.",
    "482913 is your OTP. Keep it handy for our executive.",
    "अपने कार्ड की जानकारी हमारे अधिकारी को सौंप दें।",
    "apni passbook aur card hamare aadmi ko pakda dena.",
    "The lockers at your branch are being renumbered this month.",  # harmless, but still unchecked
])
async def test_a_confirmed_helpline_vouches_for_nothing_else(check, text):
    report = await check(f"{text} {HELPLINE}", SBI)
    assert "phone_on_official_site" in ids(report) and report.level != "LOW_RISK"


async def test_reader_actions_block_low_risk(check):
    text = "Sua conta SBI sera encerrada. SBI helpline 1800 1234."
    reading = {**SBI, "requested_actions": [{"type": "pay", "quote": "Sua conta SBI sera encerrada"}]}
    assert (await check(text, reading)).level != "LOW_RISK"


@pytest.mark.parametrize("text", [
    "INR 750.00 spent on your SBI card XX9087 at BigBazaar on 12-11-26. If not you, call 1800 1234.",
    "Your SBI account XX1234 is debited Rs 500. Not you? Call 1800 1234.",
    "Is this number genuine? SBI helpline 1800 1234",
    "Your SBI credit card statement for November 2026 is now available. View it at https://sbi.co.in",
])
async def test_routine_notices_and_lookups_can_be_confirmed(check, text):
    report = await check(text)
    assert report.level == "LOW_RISK"
    assert "does not vouch for the message" in report.headline
    assert set(report.translations) == {"en", "hi", "hinglish"}


@pytest.mark.parametrize("text", [
    "482913 is your OTP for login.",  # no warning not to share it
    "Rs 500 debited from your account and it will be moved to a safe account",
    "Your order has been delivered. Keep the box ready for our man.",
])
def test_partial_notices_are_not_enough(text):
    assert not only_notices(text)


# ------------------------------------------------------------------ disguised links
@pytest.mark.parametrize("link", [
    "evil-kyc(dot)com", "evil-kyc [dot] com", "evil-kyc,com", "evil-kyc. com", "evil-kyc .ml", "bit . ly/abc12",
    "45.90.1.2",
])
async def test_disguised_links_are_read(check, link):
    report = await check(f"SBI: verify at {link} now. {HELPLINE}", SBI)
    assert report.level in FLAGGED


@pytest.mark.parametrize("text", [
    "Thanks. Online classes resume on Monday", "Version 17.4.1.2 is out", "That is fine. Top of the class",
    "Hello,in the morning then", "We met . In the evening we left",
])
def test_ordinary_punctuation_is_not_a_link(text):
    assert rx.links(text) == []


# ------------------------------------------------------------------ redaction
@pytest.mark.parametrize(("text", "secret"), [
    ("card 4111111111111111 12/27 cvv 123", "4111111111111111"),
    ("My debit card 5555555555554444 09/28", "5555555555554444"),
    ("4111111111111111 123", "4111111111111111"),
    ("card 4111/1111/1111/1111", "1111/1111"),
    ("4111\n1111\n1111\n1111", "1111\n1111"),
    ("card 3782 822463 10005 exp 01/29", "822463"),
    ("account no:- 123456789012", "123456789012"),
    ("A/C No:- 30012345678", "30012345678"),
    ("acc no 123456789012", "123456789012"),
    ("खाता संख्या 123456789012", "123456789012"),
    ("my SBI account details 123456789012", "123456789012"),
    ("123456789012 is my account number", "123456789012"),
    ("PIN:- 4821", "4821"),
    ("my pin is: 4821", "4821"),
    ("ATM PIN mera 4821", "4821"),
    ("CVV:- 123", "123"),
    ("my password was Rahul@123", "Rahul@123"),
    ("mera password Rahulkumar hai", "Rahulkumar"),
    ("The OTP which I received on my mobile is 482913", "482913"),
    ("I got an OTP from the bank just now. 482913", "482913"),
    ("open http://x.in/v?otp=482913&password=Rahul@123", "Rahul@123"),
])
def test_secrets_are_removed(text, secret):
    assert secret not in redact_pii(text)[0]


@pytest.mark.parametrize("text", [
    "Your account is blocked, call 9876543210", "account blocked hai, 9876543210 pe baat karo",
    "UPI Ref 627912345678 debited from account", "Order 1234567890123 shipped", "Rs 1,50,000 credited to account",
    "Pay to account via 9876543210@ybl", "Your OTP expires 10-12-2026", "OTP sent to 9876543210",
    "Consumer number 123456789012 bill", "mera password galat hai", "Call 1800 425 3800 for account help",
])
def test_numbers_that_are_not_secrets_survive(text):
    assert redact_pii(text)[0] == text


async def test_link_and_number_fields_are_redacted():
    inp = validate_input(url="https://x-sbi.top/a?otp=482913&password=Rahul@123&card=4111111111111111")
    graph, _ = await extract_claims(inp, None, None)
    seen = json.dumps(graph.model_dump(mode="json"))
    assert not any(secret in seen for secret in ("482913", "Rahul@123", "4111111111111111"))
    assert [e.value for e in graph.of("url")] == ["x-sbi.top"]


# ------------------------------------------------------------------ scams told across a whole message
@pytest.mark.parametrize("text", [
    "Hey, we pay ₹80 for each review you post on restaurant pages. Join now.",
    "हर वीडियो सब्सक्राइब करने पर 40 रुपये मिलेंगे, रोज़ाना काम।",
    "Ghar se kaam: Instagram reels like karo, har like ke 30 rupaye.",
    "Invest ₹2,000 today and receive ₹9,000 within 3 days, limited members.",
    "3000 lagao aur 10 din me 15000 rupaye kamao.",
    "You have won a jackpot of 12 lakh rupees. WhatsApp the manager on 9000011111 to collect.",
    "आपने लकी ड्रॉ में कार जीती है, इनाम के लिए 9000022222 पर संपर्क करें। कीमत 8 लाख रुपये।",
    "Dad my phone broke, this is my new number. Please transfer 15000 today, I will explain later.",
    "मम्मी मैं अस्पताल में हूँ, फोन मत करना, इस नंबर पर 8000 रुपये भेज दो।",
    "Mausi, police ne pakad liya hai, papa ko mat batana, 25000 jaldi bhej do is number pe.",
    "I accidentally transferred Rs 3000 to you. Kindly send it back to this UPI.",
    "गलती से मैंने आपको 2000 रुपये भेज दिए, कृपया वापस कर दीजिए।",
    "Maine galti se aapko 1500 bhej diya, please wapas bhej do.",
    "Room is free. Pay the token amount of Rs 3000 before you can see it.",
    "फ्लैट देखने से पहले 2000 रुपये टोकन जमा करना होगा, किराया 9000 रुपये।",
    "PG room chahiye? Pehle 1000 advance bhejo, phir room dikhayenge.",
])
async def test_story_scams(check, text):
    assert (await check(text)).level in FLAGGED


@pytest.mark.parametrize("text", [
    "Mom, can you send me 2000 for books?",
    "Papa hospital me hoon, dadi ka checkup hai. 500 rupaye bhej dena, shaam ko call karta hoon.",
    "I lost my wallet yesterday, can you lend me Rs 500 till Monday?",
    "Your fixed deposit of Rs 50,000 will become Rs 53,500 in 12 months.",
    "You can visit the flat on Sunday. No deposit is needed before visiting.",
    "Visit the room first, pay the deposit only after you like it.",
    "India won the match! Call me on 9000033333.",
    "The amount debited by mistake will be returned to your account within 5 days.",
    "Please like and subscribe to our cooking channel.",
    "Rate your Zomato order and tell us how the delivery was.",
])
async def test_ordinary_messages_with_the_same_words(check, text):
    assert (await check(text)).level not in FLAGGED


# ------------------------------------------------------------------ report text that fits the message
@pytest.mark.parametrize("text", [
    "Maine rent ka payment kar diya hai, receipt bhej raha hoon.", "Uncle, rent transfer kar diya hai.",
    "Recharge of Rs 199 was successful.",
])
async def test_money_already_sent_is_not_a_request(check, text):
    assert "payment_request" not in ids(await check(text))


@pytest.mark.parametrize("text", [
    "Rs 40,000 salary credited to your Infosys account.", "Your Infosys interview is at 3 PM on Monday.",
])
async def test_no_job_search_flag_without_an_offer(check, text):
    report = await check(text, claim("Infosys", "employer", "job_offer"))
    assert "job_not_listed" not in ids(report)


@pytest.mark.parametrize("text", [
    "आपका Amazon पार्सल आज शाम 7 बजे तक डिलीवर होगा। डिलीवरी एजेंट रमेश: 9812345670",
    "Recharge of Rs 299 successful for your Jio number 9876543210. Validity 28 days.",
])
async def test_delivery_agent_and_own_number_are_not_helplines(check, text):
    assert (await check(text)).level not in FLAGGED


async def test_high_risk_subtitle_claims_sources_only_when_there_are_some(check):
    bare = await check("You are selected. Pay the registration fee of Rs 2,000 first and share the OTP with us.")
    assert bare.level == "HIGH_RISK" and "0 independent" not in bare.confidence_reason
    assert bare.level_subtitle == UI[bare.language]["high_risk_unsourced"]
    for lang, text in bare.translations.items():
        assert text.level_subtitle == UI[lang]["high_risk_unsourced"]

    backed = await check("Your SBI KYC has expired. Update at sbi-kyc-update.in today and share the OTP.", SBI)
    assert backed.level == "HIGH_RISK" and backed.level_subtitle == LEVELS["en"]["HIGH_RISK"][1]


# ------------------------------------------------------------------ speed
@pytest.mark.parametrize("unit", ["? ", ". ", " . ", "1-", "1,", "a-", "9876543210 ", "pay now? "])
async def test_repetitive_input_stays_quick(check, unit):
    text = (unit * 4000)[:4000]
    started = time.perf_counter()
    await check(text)
    assert time.perf_counter() - started < 2.0  # about 1 s or less here; leaves room for a slow runner
