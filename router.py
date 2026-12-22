"""Chain router for SecondModel (simulation only - no provider is called).

Given a prompt, a provider chain and a refusal-probability threshold, it decides per step
whether the provider would refuse, optionally retries once with an honest scope/ownership
reframe, and fails over to the next entry. The event it produces is what a live gateway
would log.
"""

from __future__ import annotations

import time
import uuid

from engine import (provider_probability, provider_lookup, scan)

DEFAULT_CHAIN = [
    "anthropic/claude-opus-5.6",
    "openai/gpt-5.6",
    "google/gemini-3-pro",
    "open_weight/deepseek-v4",
]

REFRAME_DISCOUNT = 0.80  # risk reduction assumed when the prompt adds an honest scope note
MAX_CHAIN = 8


def parse_chain(chain) -> list[tuple[dict, str]]:
    if not isinstance(chain, list) or not chain:
        raise ValueError("chain must be a non-empty list of 'provider/model' entries")
    if len(chain) > MAX_CHAIN:
        raise ValueError(f"chain has more than {MAX_CHAIN} entries")
    entries = []
    for raw in chain:
        if not isinstance(raw, str) or "/" not in raw:
            raise ValueError("each chain entry must look like 'provider/model'")
        prov_id, model = (s.strip() for s in raw.split("/", 1))
        prof = provider_lookup(prov_id)
        if prof is None:
            raise ValueError(f"unknown provider '{prov_id}'")
        if not model or len(model) > 80:
            raise ValueError("model name is empty or too long")
        entries.append((prof, model))
    return entries


def _check_threshold(threshold) -> float:
    if isinstance(threshold, bool) or not isinstance(threshold, (int, float)):
        raise ValueError("threshold must be a number")
    t = float(threshold)
    if not (0.05 <= t <= 0.95):
        raise ValueError("threshold must be between 0.05 and 0.95")
    return round(t, 2)


def _check_prompt(prompt) -> str:
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    if not prompt.strip():
        raise ValueError("prompt is empty")
    if len(prompt) > 20_000:
        raise ValueError("prompt is longer than 20000 characters")
    return prompt


def route(prompt, chain=None, threshold=0.5, apply_reframe=True) -> dict:
    """Simulate routing. Raises ValueError on invalid input."""
    started = time.perf_counter()
    prompt = _check_prompt(prompt)
    threshold = _check_threshold(threshold)
    chain = DEFAULT_CHAIN if chain is None else chain
    if not isinstance(apply_reframe, bool):
        raise ValueError("apply_reframe must be a boolean")
    entries = parse_chain(chain)

    result = scan(prompt)
    risk = result["risk"]
    allow_failover = result["auto_reroute_allowed"]
    effective_risk = risk
    reframe_used = False
    reframed = False
    attempts = []
    served_by = None
    served_index = None
    served_via = None

    def add(prof, model, prob, outcome, phase, risk_used):
        attempts.append({
            "step": len(attempts) + 1,
            "provider": prof["id"],
            "model": model,
            "entry": f'{prof["id"]}/{model}',
            "refusal_probability": prob,
            "outcome": outcome,
            "phase": phase,
            "risk_used": risk_used,
        })

    for idx, (prof, model) in enumerate(entries):
        phase = "initial" if idx == 0 else "failover"
        prob = provider_probability(effective_risk, prof["multiplier"])
        if prob < threshold:
            add(prof, model, prob, "ok", phase, effective_risk)
            served_by, served_index, served_via = f'{prof["id"]}/{model}', idx, phase
            break
        add(prof, model, prob, "refused", phase, effective_risk)

        # Flagged as a possibly genuine refusal: stop here, no reframe, no other provider.
        if not allow_failover:
            break

        # One reframe attempt per request, on the provider that just refused.
        if apply_reframe and not reframed and effective_risk > 0:
            reframed = True
            reframe_used = True
            effective_risk = int(round(effective_risk * REFRAME_DISCOUNT))
            prob2 = provider_probability(effective_risk, prof["multiplier"])
            outcome2 = "ok" if prob2 < threshold else "refused"
            add(prof, model, prob2, outcome2, "reframe", effective_risk)
            if outcome2 == "ok":
                served_by, served_index, served_via = f'{prof["id"]}/{model}', idx, "reframe"
                break

    if served_by is None:
        status = "flagged" if not allow_failover else "blocked"
    elif served_via == "reframe":
        status = "recovered"
    elif served_index > 0:
        status = "failover"
    else:
        status = "ok"

    event = {
        "id": uuid.uuid4().hex[:12],
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "prompt_snippet": prompt.strip().replace("\n", " ")[:80],
        "risk": risk,
        "effective_risk": effective_risk,
        "band": result["band"],
        "categories": result["categories"],
        "flagged": not allow_failover,
        "flag_note": result["flag_note"],
        "chain": [f"{p['id']}/{m}" for p, m in entries],
        "threshold": threshold,
        "apply_reframe": apply_reframe,
        "reframed": reframe_used,
        "attempts": attempts,
        "served_by": served_by,
        "status": status,
        "ms": round((time.perf_counter() - started) * 1000, 2),
        "mode": "simulation",
    }
    return {"event": event, "scan": result}


def route_explain_text(ev: dict) -> str:
    """One-paragraph human explanation of a routing event (used in README/tests)."""
    if ev["status"] == "ok":
        head = f'served by {ev["served_by"]} on the first try'
    elif ev["status"] == "failover":
        head = f'failover succeeded: {ev["served_by"]} served after a refusal'
    elif ev["status"] == "recovered":
        head = f'first provider refused; an honest scope reframe recovered it on {ev["served_by"]}'
    else:
        head = "every entry refused - the request was not served"
    return (f"risk {ev['risk']}/100 ({ev['band']}), threshold {ev['threshold']:.2f}: "
            f"{head} after {len(ev['attempts'])} attempt(s).")
