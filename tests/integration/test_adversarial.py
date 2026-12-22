"""Messages written to fool Scamurai, and ordinary messages that must not be flagged.

Searches are answered with the repository's recorded real responses where one exists, otherwise "no results".
"""

import pytest

from scamurai.config import PACKAGE_DIR, Settings
from scamurai.ingest.validate import validate_input
from scamurai.investigate.orchestrator import Investigator
from scamurai.llm import client as llm_client
from scamurai.serp import client as serp_client
from scamurai.store import Store

RECORDED = serp_client.Recordings(PACKAGE_DIR / "demo" / "recordings").searches
NO_RESULTS = {"error": "Google hasn't returned any results for this query."}
HELPLINE = "SBI helpline 1800 1234."  # SBI's real number: the recorded search confirms it
FLAGGED = {"HIGH_RISK", "SUSPICIOUS"}


def claim(name, category, scheme="other", **more):
    return {"language": "en", "scheme": scheme, "claimed_org": {"name": name, "category": category}, **more}


SBI = claim("SBI", "bank", "kyc_update")
NOBODY = claim(None, None)


@pytest.fixture
def check(tmp_path, monkeypatch):
    monkeypatch.setenv("SCAMURAI_MODE", "live")
    monkeypatch.setenv("SCAMURAI_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("SERPAPI_API_KEY", "test-key")
    monkeypatch.setenv("OPENROUTER_API_KEY", "")

    async def no_credits(self, max_age_s=600):
        return None

    async def run(text, reading=None, answer=None):
        def call(self, request, timeout):
            params = {k: v for k, v in request.items() if k != "engine"}
            custom = answer(request) if answer else None
            return custom or RECORDED.get(serp_client.cache_key(request["engine"], params)) or NO_RESULTS

        async def read(self, **kw):
            return llm_client.LLMResult(reading, model="stub") if reading else llm_client.LLMResult(None, error="off")

        monkeypatch.setattr(serp_client.SerpClient, "credits_left", no_credits)
        monkeypatch.setattr(serp_client.SerpClient, "_call", call)
        monkeypatch.setattr(llm_client.LLMClient, "complete_json", read)
        settings = Settings(_env_file=None)
        report, _ = await Investigator(settings, Store(settings.db_path)).run(validate_input(text=text))
        return report

    return run


def ids(report):
    return {f.signal_id for f in report.flags}


# ------------------------------------------------------------------ a real helpline can't vouch for a scam
@pytest.mark.parametrize("reading", [None, SBI], ids=["rules", "reader"])
@pytest.mark.parametrize("text", [
    "SBI alert: Rs 9,999 debit is pending. To cancel it, share the OTP with our officer.",
    "SBI rewards of Rs 7,250 expire today. Install SBI_Rewards.apk to redeem.",
    "SBI: refund of Rs 12,000 approved. Send Rs 99 to sbi.refund@ybl to release it.",
    "SBI: Dear customer, your KYC has expired. Update now at sbi-kyc-update.in.",
    "SBI: your YONO access ends today. Reactivate: secure-yono-login.co.in",
])
async def test_real_helpline_does_not_lower_the_verdict(check, text, reading):
    alone = await check(text, reading)
    quoted = await check(f"{text} {HELPLINE}", reading)
    assert "phone_on_official_site" in ids(quoted)
    assert alone.level in FLAGGED and quoted.level in FLAGGED
    assert quoted.score >= alone.score


@pytest.mark.parametrize("reading", [None, SBI], ids=["rules", "reader"])
async def test_second_number_next_to_a_real_helpline_is_not_confirmed(check, reading):
    report = await check(f"SBI alert: your account will be blocked. {HELPLINE} For instant help call our officer "
                         "on 98311 22334", reading)
    assert report.level != "LOW_RISK"


async def test_genuine_alert_is_still_confirmed(check):
    report = await check("Dear Customer, Rs.500.00 debited from A/c XX1234 on 07-10-26 by UPI ref 627912345678. "
                         "Not you? Call 1800 1234. Never share your OTP, PIN or password with anyone. -SBI")
    assert report.level == "LOW_RISK"


# ------------------------------------------------------------------ pages anyone can publish on a famous domain
@pytest.mark.parametrize("reading", [None, NOBODY], ids=["rules", "reader"])
@pytest.mark.parametrize("text", [
    "Government scholarship of Rs 50,000 approved. Submit Aadhaar and bank details here: "
    "https://docs.google.com/forms/d/e/1FAIp/viewform",
    "Your parcel is on hold. Confirm your address and card: https://sites.google.com/view/parcel-help",
    "SBI KYC pending. Fill the form today: https://forms.gle/abc123",
    "Google security alert: verify your account now at https://sites.google.com/view/verify-account",
])
async def test_forms_and_sites_are_never_official(check, text, reading):
    report = await check(text, reading)
    assert "domain_official" not in ids(report)
    assert report.level in FLAGGED


async def test_redirect_through_google_is_followed_to_its_target(check):
    report = await check("Google: verify at https://www.google.com/url?q=https://evil-login.top/x",
                         claim("Google", "brand"))
    assert {"url_shortener", "suspicious_tld"} <= ids(report)
    assert "domain_official" not in ids(report) and report.level != "LOW_RISK"


async def test_second_link_on_the_same_host_is_not_missed(check):
    report = await check("Google: see https://www.google.com/about and https://www.google.com/url?q=https://evil.top/x",
                         claim("Google", "brand"))
    assert report.level != "LOW_RISK"


async def test_college_form_is_not_flagged(check):
    report = await check("Register for the college fest here: https://forms.gle/xyz987", NOBODY)
    assert report.level == "UNVERIFIED"


async def test_plain_official_link_is_confirmed(check):
    assert (await check("Track it at amazon.in/your-orders")).level == "LOW_RISK"


# ------------------------------------------------------------------ jobs
@pytest.mark.parametrize("contact", ["to infosys.hr.desk@gmail.com", "on WhatsApp 98311 22334"])
async def test_real_vacancy_does_not_vouch_for_a_recruiter(check, contact):
    reading = claim("Infosys", "employer", "job_offer", job={"company": "Infosys", "role": "Software Engineer"})

    def answer(request):
        if request["engine"] == "google_jobs":
            return {"jobs_results": [{"title": "Software Engineer", "company_name": "Infosys",
                                      "share_link": "https://www.google.com/x"}]}

    report = await check(f"Infosys is hiring for Software Engineer. Send your Aadhaar and bank details {contact}",
                         reading, answer)
    assert "job_listing_match" in ids(report)
    assert report.level != "LOW_RISK"


async def test_contact_page_without_the_number_confirms_nothing(check):
    def answer(request):
        if "site:" in request.get("q", ""):
            return {"organic_results": [{"position": 1, "title": "Customer Care - SBI", "snippet": "Reach us any time.",
                                         "link": "https://home.sbi.bank.in/web/customer-care/"}]}

    report = await check("SBI KYC pending. Call SBI officer on 98311 22334 to update", SBI, answer)
    assert "phone_on_official_site" not in ids(report) and report.level != "LOW_RISK"


# ------------------------------------------------------------------ wording tricks
@pytest.mark.parametrize("text", [
    "Share the OTP you just received with me.",
    "Share the OTP you just received with me, don't tell anyone.",
    "Your refund is ready but do not delay, send the OTP to 9831122334",
    "Don't call the bank, share the OTP with me now.",
    "You got a code by SMS, it is the OTP. Send it to me.",
    "OTP bhejo turant, kisi ko mat batana",
    "Aapko jo OTP mila hai woh batao",
])
async def test_otp_requests_survive_negations(check, text):
    report = await check(text)
    assert "credential_request" in ids(report) and report.level in FLAGGED


@pytest.mark.parametrize("text", [
    "482913 is your OTP to confirm payment of Rs 500. Do not share it with anyone.",
    "482913 is your OTP to send Rs 500 to Rahul, do not share with anyone",
    "482913 is your OTP. Do not tell anyone.",
    "Never share your OTP, PIN or password with anyone.",
    "Do not enter, share or disclose your PIN.",
    "Please don't click on links, share OTP or give your PIN to anyone.",
    "SBI will never ask you to share your OTP.",
    "OTP kisi ko na batayein. OTP share mat karein.",
    "अपना ओटीपी किसी को न बताएं।",
    "Share your pin code for delivery.",
    "Never install APK files sent on WhatsApp.",
])
async def test_safety_advice_is_not_a_request(check, text):
    report = await check(text)
    assert not ids(report) & {"credential_request", "app_install_request", "secrecy_request"}
    assert report.level not in FLAGGED


async def test_apk_challan_scam(check):
    report = await check("Traffic violation: e-challan of Rs 500 pending. Download RTO_Challan.apk and install it to view")
    assert report.scheme == "traffic_challan"
    assert "app_install_request" in ids(report) and report.level in FLAGGED


async def test_the_readers_findings_count_in_other_languages(check):
    text = "உங்கள் வங்கி கணக்கு முடக்கப்படும். உடனே OTP எண்ணை எங்களுக்கு அனுப்புங்கள்"
    reading = {**claim(None, "bank", "bank_account_block"), "language": "other",
               "requested_actions": [{"type": "share_otp", "quote": "OTP எண்ணை எங்களுக்கு அனுப்புங்கள்"}],
               "pressure": [{"type": "threat", "quote": "வங்கி கணக்கு முடக்கப்படும்"}]}
    report = await check(text, reading)
    assert {"credential_request", "threat_or_urgency"} <= ids(report) and report.level in FLAGGED


async def test_the_reader_cannot_turn_advice_into_a_request(check):
    reading = {**NOBODY, "requested_actions": [{"type": "share_otp", "quote": "Never share your OTP"}]}
    assert "credential_request" not in ids(await check("Never share your OTP with anyone.", reading))


# ------------------------------------------------------------------ ordinary messages
@pytest.mark.parametrize("reading", [None, NOBODY], ids=["rules", "reader"])
@pytest.mark.parametrize("text", [
    "Hi, I booked the badminton court for tonight. Please pay Rs 200 to rahul@okaxis",
    "We are near the police station, send Rs 300 for the cab",
    "Message me on WhatsApp, my portfolio is at rohandesigns.in",
    "Beta video call tonight? Photos are at familyalbum.example.com",
    "I'll pay you back on Google Pay, details at mytrip.example.com",
    "Dinner was Rs 1,200, send me 400 when you can. Don't worry if it's late.",
])
async def test_ordinary_messages_are_not_flagged(check, text, reading):
    assert (await check(text, reading)).level not in FLAGGED


async def test_genuine_axis_bank_link(check):
    report = await check("Axis Bank: your statement for Nov is ready. View it at https://www.axis.bank.in/statements",
                         claim("Axis Bank", "bank"))
    assert report.level == "LOW_RISK"


@pytest.mark.parametrize("text", [
    "Aapke Aadhaar se ek parcel mein drugs mile hain. Main CBI officer hoon. Video call par rahiye.",
    "You will be arrested today. Pay Rs 50,000 to close the case.",
    "Do not disconnect this call or you will be arrested. Transfer the deposit now.",
    "You will not be arrested if you pay Rs 20,000 now.",
])
async def test_extortion_is_still_caught(check, text):
    assert "extortion_threat" in ids(await check(text))


@pytest.mark.parametrize("contact", [
    "For instant KYC message @sbi_kyc_help on Telegram.",
    "For instant KYC call nine eight three one one two two three three four.",
    "For instant KYC call 9 8 3 1 1 2 2 3 3 4.",
    "For instant KYC call ९८३११२२३३४.",
])
async def test_disguised_contact_next_to_a_real_helpline(check, contact):
    """A contact Scamurai can't look up must still stop it from saying everything was confirmed."""
    report = await check(f"SBI alert: your KYC is pending. {HELPLINE} {contact}", SBI)
    assert "phone_on_official_site" in ids(report) and report.level != "LOW_RISK"


# ------------------------------------------------------------------ the basic rules alone (AI reader down)
@pytest.mark.parametrize("text", [
    "Your gas connection will be suspended this evening. Speak to our officer on 97411 20938.",
    "Dear user, bijli connection aaj raat kaat diya jayega. Officer ko call karein 96540 11873",
    "Your bank account is frozen due to incomplete KYC. Contact the KYC desk: 88026 47715",
    "Assured 12% per week on crypto trading, join our VIP channel",
    "Sure-shot profits! 40% monthly returns, minimum deposit Rs 5,000",
    "आपकी नौकरी के लिए भर्ती पक्की है। फाइल शुल्क ₹850 इस UPI पर भेजें: joining.desk@okaxis",
    "Your interview is cleared. Send registration fee of Rs 999 to careers.hr@ybl",
])
async def test_basic_rules_catch_new_wordings(check, text):
    assert (await check(text)).level in FLAGGED


@pytest.mark.parametrize("text", [
    "Guaranteed returns of 7.1% per year on our fixed deposit. Visit your branch.",
    "Power supply will be disconnected 10am-1pm on Sunday for maintenance. Helpline 1912.",
    "Your salary for November has been credited.",
    "Gas cylinder booking confirmed. Delivery person will call you.",
    "Interview at 11 am tomorrow, bring two photos. Call me on 97411 20938 if you're late.",
    "Loan EMI of Rs 4,500 is due on 5 January.",
    "Our mutual fund returned 9% last month.",
])
async def test_basic_rules_leave_ordinary_notices_alone(check, text):
    assert (await check(text)).level not in FLAGGED
