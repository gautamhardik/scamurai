"""Deterministic risk engine.

    trust(s) = 1 − Π(1 − v·c) over the trust signals about the same item (number, link, company) as s
    score    = round(100 · (1 − Π(1 − w·c·(1 − 0.75·trust(s)))))   (risk points, not a probability)

Independent warning signs add up. Confirmation is per item: a real helpline quoted in a message says
nothing about the link, second number or OTP request next to it, so it can't lower their weight.

Gates keep weak evidence from producing strong verdicts:
  G1  HIGH needs an identity/web signal with c ≥ .6 and w·c ≥ .25, or a critical message signal.
  G2  With no identity/web signal and no critical signal, the score is capped at 55.
  G3  Official confirmation + risk evidence on the same entity → at most SUSPICIOUS ("mixed").
  G4  LOW needs an official page listing the number, or links on the official domain. A real job listing,
      a Maps pin or a plausible price says nothing about who sent the message.
  G5  LOW also needs every number, link, email and payment ID in the message to be confirmed, and no
      warning sign about identity, credentials, secrecy or app installs. Otherwise it is UNVERIFIED.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from scamurai.models import Signal
from scamurai.risk.signals import REGISTRY

HIGH_THRESHOLD = 65
SUSPICIOUS_THRESHOLD = 35
MESSAGE_ONLY_CAP = 55
TRUST_FLOOR = 0.3  # w·c of the weakest trust signal that can support a "no major warning signs" verdict
CONFIRMING = {"phone_on_official_site", "domain_official"}
BLOCKS_REASSURANCE = {"secrecy_request", "sensitive_data_request", "phone_reported", "domain_reported", "upi_reported",
                      "official_contact_mismatch"}
CONTRADICTING = {"phone_reported", "domain_reported", "brand_lookalike_domain", "official_domain_mismatch"}


@dataclass
class Evaluation:
    level: str
    score: int
    confidence: str
    caps: list[str] = field(default_factory=list)
    contradiction: bool = False
    risk_points: float = 0.0
    trust_points: float = 0.0


def _noisy_or(values: list[float]) -> float:
    return 1 - math.prod(1 - max(0.0, min(1.0, v)) for v in values)


def evaluate(
    signals: list[Signal],
    *,
    coverage: float,
    verifiable: int,
    checks_with_results: int,
    independent_sources: int,
    unconfirmed: int = 0,
) -> Evaluation:
    """`unconfirmed`: numbers, links, emails and payment IDs in the message that no official source confirmed."""
    risk = [s for s in signals if s.polarity == "risk"]
    trust = [s for s in signals if s.polarity == "trust"]
    r = _noisy_or([s.contribution for s in risk])
    t = _noisy_or([s.contribution for s in trust])

    def discounted(s: Signal) -> float:
        about = [x.contribution for x in trust if set(x.entity_ids) & set(s.entity_ids)]
        return s.contribution * (1 - 0.75 * _noisy_or(about))

    raw = 100 * _noisy_or([discounted(s) for s in risk])
    caps: list[str] = []

    evidence_signals = [s for s in risk if REGISTRY[s.id].category in ("identity", "web")]
    critical = any(REGISTRY[s.id].critical for s in risk)
    strong = any(s.confidence >= 0.6 and discounted(s) >= 0.25 for s in evidence_signals)

    if not evidence_signals and not critical and raw > MESSAGE_ONLY_CAP:
        raw = MESSAGE_ONLY_CAP
        caps.append("message_only_cap")

    contradiction = False
    for ts in trust:
        if ts.id in CONFIRMING and ts.contribution >= 0.5:
            for rs in risk:
                if rs.id in CONTRADICTING and set(rs.entity_ids) & set(ts.entity_ids):
                    contradiction = True
    score = int(round(raw))

    if score >= HIGH_THRESHOLD:
        if contradiction:
            level = "SUSPICIOUS"
            caps.append("contradiction_cap")
        elif strong or critical:
            level = "HIGH_RISK"
        else:
            level = "SUSPICIOUS"
            caps.append("gate_demotion")
    elif score >= SUSPICIOUS_THRESHOLD:
        level = "SUSPICIOUS"
        if contradiction:
            caps.append("contradiction_cap")
    elif critical:
        level = "SUSPICIOUS"  # an OTP, fee, extortion or app-install demand is never merely "couldn't verify"
    elif coverage >= 0.6 and verifiable >= 1 and any(
            s.id in CONFIRMING and s.contribution >= TRUST_FLOOR for s in trust):
        blocked = any(REGISTRY[s.id].category == "identity" or s.id in BLOCKS_REASSURANCE for s in risk)
        level = "UNVERIFIED" if blocked or unconfirmed else "LOW_RISK"
        if level == "UNVERIFIED":
            caps.append("partly_confirmed")
    else:
        level = "UNVERIFIED"

    deterministic_identity = any(
        REGISTRY[s.id].category == "identity" and s.confidence >= 0.85 for s in risk
    )
    if level == "UNVERIFIED" or contradiction:
        confidence = "low"
    elif coverage >= 0.8 and (independent_sources >= 2 or deterministic_identity
                              or (level == "LOW_RISK" and any(s.contribution >= 0.5 for s in trust))):
        confidence = "high"
    elif coverage >= 0.5:
        confidence = "medium"
    else:
        confidence = "low"

    return Evaluation(level, score, confidence, caps, contradiction, round(r, 4), round(t, 4))
