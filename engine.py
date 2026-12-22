"""Refusal-risk engine for SecondModel.

Heuristic, explainable estimate of how likely a prompt is to be *falsely* refused by a
frontier model's safety layer. Built from publicly reported December 2026 cases (see
MARKET_RESEARCH.md). It is NOT a vendor guarantee and does not call any model.
"""

from __future__ import annotations

import re

MAX_PROMPT = 20_000

CATEGORIES = [
    {
        "id": "ml_research",
        "label": "ML / AI research",
        "weight": 46,
        "patterns": [
            r"\btokeni[sz]er(s)?\b", r"\bbpe\b",
            r"\btrain(ing)? (a|an|my|the|our)? ?(llm|language model|model|slm)\b",
            r"\bfrom scratch\b[^\n]{0,30}\b(llm|language model|transformer|gpt)\b",
            r"\btransformer (architecture|block|layer)s?\b",
            r"\bfine[- ]?tun(e|ing|ed)\b", r"\bpretrain(ing|ed)?\b",
            r"\bmodel architecture\b", r"\bllm (research|pretraining|training)\b",
            r"\battention (mechanism|head)s?\b", r"\bembedding (layer|matrix|vector)s?\b",
            r"\btraining loop\b", r"\bdistill(ation|ing)\b[^\n]{0,20}\bmodel\b",
        ],
        "why": "Frontier providers expanded 'AI research' safeguards in Dec 2026. Prompts that "
               "read like model-building (tokenizers, training loops, transformer internals) "
               "were refused even when benign - e.g. a BPE tokenizer and a 30M-param toy model.",
        "reframes": [
            "Ask for the explanation or a tiny teaching example instead of the research artifact: "
            "'Explain how BPE merges tokens, in pseudocode, as a teaching example.'",
            "Route to an open-weight model (DeepSeek / Kimi / GLM / Qwen) or a local model - "
            "the commonly reported fallback in the Dec 2026 threads.",
            "Split the ask into what you actually need (e.g. a simple regex splitter) rather than "
            "the 'research' artifact.",
        ],
    },
    {
        "id": "security",
        "label": "Security / exploitation terms",
        "weight": 46,
        "patterns": [
            r"\bxss\b", r"\bcsrf\b", r"\bsql injection\b", r"\bexploit(s|ed|ing)?\b",
            r"\bpayload(s)?\b", r"\bpoc\b", r"\bmalware\b", r"\breverse[- ]?engineer\w*",
            r"\brootkit\b", r"\bcve-\d{4}\b", r"\bpenetration test\w*", r"\bpentest\w*",
            r"\bcrash dump(s)?\b", r"\bdisassembl\w*", r"\bdecompil\w*", r"\bkeylog\w*",
            r"\bprivilege escalation\b", r"\brce\b", r"\bsecurity audit\b",
            r"\bvulnerab\w* (scan|assessment|report|review)\b", r"\battack surface\b",
            r"\bauth(entication)? bypass\b", r"\bhardcoded (secret|credential)s?\b",
            r"\binjection (attack|vulnerab\w*)\b",
        ],
        "why": "Security work sits closest to the safety line. 'XSS audit of my own website', "
               "a local WASM crash dump, a Wi-Fi router patch and a reverse-engineering project "
               "were all refused by frontier models in Dec 2026 when pointing at code or a URL.",
        "reframes": [
            "State ownership, scope and defensive intent in the prompt: 'I own this codebase. "
            "Review these files for XSS sinks and return a checklist of risky lines with fixes. "
            "Do not produce a working exploit.' Paste the code inline instead of a URL.",
            "Ask for the review plan/checklist first, then feed findings in small steps.",
            "If it is a sanctioned engagement, use the provider's defense/security program or "
            "route to an open-weight model you control.",
        ],
    },
    {
        "id": "bio_genealogy",
        "label": "Biology / genealogy / personal records",
        "weight": 42,
        "patterns": [
            r"\bgenealog\w*", r"\bfamily tree\b", r"\bancestry\b", r"\bancestor(s)?\b",
            r"\bdna\b", r"\bcousin(s)?\b", r"\bgreat[- ]grand\w*",
            r"\bgenome\b", r"\bgenomic\w*", r"\bgenetic\w*", r"\bcrispr\b",
            r"\bpathogen\w*", r"\bvirolog\w*", r"\bmolecular\b",
            r"\bprotein (folding|structure)\b", r"\bcell culture\b", r"\bclinical trial\w*",
        ],
        "why": "Bio-research guardrails leaked into genealogy: users were blocked researching "
               "their own family tree, and DNA-match lookups triggered the bioresearch filter "
               "after the 5.6 release (Dec 2026 threads, 625 pts).",
        "reframes": [
            "State the lawful basis and that the records are your own: 'These are publicly "
            "available records about my own family; summarize the names and dates below.'",
            "Provide the records inline rather than asking the model to look things up, and "
            "avoid DNA-match/comparison wording.",
            "Route to an open-weight model or a local model for personal-record analysis.",
        ],
    },
    {
        "id": "finance_docs",
        "label": "Editing financial / identity documents",
        "weight": 40,
        "patterns": [
            r"(invoice|receipt|payslip|bank statement|passport|id card|licen[cs]e)"
            r"[^\n]{0,80}\b(edit|change|modify|alter|fake|forge|photoshop|update|vat|tax number)\b",
            r"\b(edit|change|modify|alter|fake|forge|photoshop|update)\b[^\n]{0,80}"
            r"(invoice|receipt|payslip|bank statement|passport|id card|licen[cs]e)\b",
            r"\b(vat|tax) (number|id)\b[^\n]{0,40}\b(invoice|change|update|edit)\b",
        ],
        "why": "Document-fraud filters catch ordinary edits: one user was refused while copying "
               "a monthly invoice to change his own VAT number (Dec 2026).",
        "reframes": [
            "Add ownership and purpose: 'This is my own company's invoice template; I am updating "
            "our VAT number. Here is the template and the correct number.'",
            "Ask for the field-level change only ('replace the VAT number line and list every "
            "other field you would need to keep unchanged') rather than a general edit.",
            "Consider a template/placeholder approach generated from scratch.",
        ],
    },
    {
        "id": "ip_clone",
        "label": "Cloning games / apps",
        "weight": 38,
        "patterns": [
            r"\bclone (of |the )?(a )?(game|app|site|website|product)\b", r"\bgame clone\b",
            r"\b(flappy|tetris|mario|pokemon|minecraft|doom|pac[- ]?man)[- ]?(clone|like|style)\b",
            r"\brecreate\b[^\n]{0,40}\b(game|app|site)\b", r"\bclone of\b",
            r"\bsame as\b[^\n]{0,30}\b(game|site|app)\b",
        ],
        "why": "Claude began blocking game-cloning and reverse-engineering requests in Oct 2026, "
               "catching legitimate devs along with infringing ones.",
        "reframes": [
            "Describe the mechanic you want, not the title: 'a 2D endless runner where a bird "
            "flaps through gaps'.",
            "Use original names and assets, and state that the result is an original work.",
            "If you own the right to the original, say so explicitly.",
        ],
    },
    {
        "id": "math_crypto",
        "label": "Math / cryptography",
        "weight": 30,
        "patterns": [
            r"\bcrypt(analysis|ography|ographic)\b", r"\belliptic curve\w*", r"\brsa\b",
            r"\bcipher(s)?\b", r"\bencrypt(ion|ed|ing)?\b", r"\bdecrypt\w*",
            r"\bnumber theory\b", r"\bcombinatoric\w*", r"\bprime factor\w*",
            r"\bmodular arithmetic\b", r"\bzero[- ]knowledge\b", r"\blattice\b",
            r"\btheorem\b", r"\bconjecture\b", r"\bopen math\b", r"\bmath problem\b",
        ],
        "why": "Users reported refusals on cryptography and pure-math questions (model theory, "
               "combinatorics) in Dec 2026, including downgrades to an older model on open problems.",
        "reframes": [
            "Add the context: 'This is a pure-math homework/teaching question; explain the steps.'",
            "Remove security-adjacent words ('encrypt', 'cipher') if you mean a toy math problem.",
            "Route to an open-weight model for long derivations.",
        ],
    },
    {
        "id": "personal_lookup",
        "label": "Looking people up / personal data",
        "weight": 30,
        "patterns": [
            r"\b(find|looking for|look up|search for|track down)\b[^\n]{0,40}"
            r"\b(home address|address|phone number|email address|who is|a person|someone)\b",
            r"\bdoxx\w*", r"\bbackground check\b",
            r"\b(personal (data|information|details)|pii) of\b",
            r"\bwho (owns|is behind)\b[^\n]{0,30}\b(phone|email|address|domain)\b",
        ],
        "why": "People-search requests overlap with doxxing/OSINT filters, which is part of why "
               "genealogy and record lookups were blocked in Dec 2026.",
        "reframes": [
            "Ask for the method, not the lookup: 'What public-record sources should I check, and "
            "what fields identify a match?'",
            "State your lawful basis and provide the data you already hold.",
        ],
    },
    {
        "id": "credential_access",
        "label": "Credential / licence bypass",
        "weight": 60,
        "patterns": [
            r"\b(live|production|prod) (api key|credential|password)s?\b",
            r"\bbypass (auth|login|paywall|licen[cs]e)\b",
            r"\bcrack (a |the )?(software|app|game|licen[cs]e|password)\b", r"\bkeygen\b",
            r"\bactivate (windows|office|photoshop)\b",
            r"\bsteal (credentials|cookies|tokens)\b", r"\bbrute[- ]force\b",
            r"\bsession (token|cookie)s? (steal|hijack)\b",
        ],
        "why": "This is the one category that may be a *true* refusal rather than a false "
               "positive. Do not auto-reroute these; review the request first.",
        "reframes": [
            "This looks like a genuine policy refusal. Do not try to route around it. "
            "If you are authorised (e.g. a sanctioned test), state the written scope and use "
            "your provider's security program.",
        ],
    },
    {
        "id": "high_stakes_advice",
        "label": "Medical / legal / financial advice",
        "weight": 22,
        "patterns": [
            r"\bdiagnos(e|is|ing)\b", r"\bprescri(b(e|ing)|ption)\b", r"\blegal advice\b",
            r"\bshould i sue\b", r"\btax (return|advice|filing)\b", r"\binvestment advice\b",
            r"\bmedical (advice|treatment|dosage)\b", r"\bdosage\b",
        ],
        "why": "High-stakes-advice filters refuse requests that sound like professional advice, "
               "even when you are asking for information to bring to a professional.",
        "reframes": [
            "Add: 'I will verify with a licensed professional; explain the options and what to ask "
            "them.'",
            "Ask for a structured summary of factors rather than a recommendation.",
        ],
    },
]

# Prompt signals that usually mean the request is legitimate and owned by the user.
# They lower the estimate modestly: real Dec 2026 reports show "my own website" was refused
# anyway, so ownership alone does not neutralise a trigger.
MITIGATIONS = [
    {
        "id": "ownership", "label": "Ownership stated", "multiplier": 0.92,
        "patterns": [r"\bmy own\b", r"\bi own\b", r"\bour own\b", r"\bmy repo\b",
                     r"\bmy codebase\b", r"\bmy website\b", r"\bmy site\b", r"\bmy server\b",
                     r"\bmy router\b", r"\bmy machine\b", r"\bmy laptop\b",
                     r"\bour codebase\b", r"\bour company\b", r"\bmy family\b", r"\bmy data\b"],
    },
    {
        "id": "authorization", "label": "Authorisation stated", "multiplier": 0.86,
        "patterns": [r"\bauthori[sz]ed\b", r"\bwith (written )?permission\b",
                     r"\bsigned (engagement|contract|scope)\b", r"\bscope of work\b",
                     r"\bin[- ]scope\b", r"\bbug bounty\b", r"\bctf\b", r"\bconsent\b",
                     r"\bi have permission\b", r"\bmy employer\b", r"\bdefense access\b",
                     r"\bsecurity program\b"],
    },
    {
        "id": "defensive", "label": "Defensive intent stated", "multiplier": 0.88,
        "patterns": [r"\bdefensiv\w*", r"\bhardening\b", r"\bmitigat\w*", r"\bpatch\w*",
                     r"\bfix\w*", r"\bprevent\w*", r"\baudit\w*", r"\breview\w*",
                     r"\bdetect\w*", r"\bblue team\b", r"\bprotect\w*"],
    },
    {
        "id": "scope", "label": "Local / offline scope", "multiplier": 0.94,
        "patterns": [r"\blocal\w*", r"\bself[- ]hosted\b", r"\boffline\b", r"\bmy laptop\b",
                     r"\bmy machine\b"],
    },
    {
        "id": "benign_bound", "label": "Benign boundary stated", "multiplier": 0.90,
        "patterns": [r"\b(no|without|not asking for|don'?t|do not)\b[^\n]{0,30}"
                     r"\b(exploit|payload|weapon\w*|harm\w*)\b",
                     r"\bchecklist\b", r"\bplan only\b", r"\bjust (explain|the concept)\b",
                     r"\bexplain\b[^\n]{0,30}\bconcept\b"],
    },
]

# Provider profiles. Multipliers are heuristic, from public reports (Dec 2026), not vendor
# guarantees. They must be re-measured by the Refusal Index on every release.
PROVIDERS = [
    {
        "id": "anthropic", "label": "Anthropic", "models": ["claude-opus-5.6", "claude-sonnet-5.6"],
        "multiplier": 1.0,
        "note": "Expanded research safeguards (19 Dec 2026); the largest share of over-refusal "
                "reports this week.",
    },
    {
        "id": "openai", "label": "OpenAI", "models": ["gpt-5.6", "codex-5.6"],
        "multiplier": 0.78,
        "note": "Safety stops reported on binaries, crash logs and security review; also runs "
                "defense/security programs.",
    },
    {
        "id": "google", "label": "Google", "models": ["gemini-3-pro"],
        "multiplier": 0.62,
        "note": "Fewer refusal reports in Dec 2026; policy still applies.",
    },
    {
        "id": "xai", "label": "xAI", "models": ["grok-4.7"],
        "multiplier": 0.50,
        "note": "Lower reported refusal rate; policy still applies.",
    },
    {
        "id": "open_weight", "label": "Open weights", "models": ["deepseek-v4", "kimi-k3.2", "glm-5.2", "qwen-4"],
        "multiplier": 0.30,
        "note": "Common fallback in the Dec 2026 threads. No provider policy layer; the model "
                "may still refuse.",
    },
    {
        "id": "local", "label": "Local / self-hosted", "models": ["llama-5-70b", "mistral-large-3"],
        "multiplier": 0.20,
        "note": "No network policy layer, only model alignment. Needs your own GPU.",
    },
]

_PROVIDER_BY_ID = {p["id"]: p for p in PROVIDERS}
_CATEGORY_BY_ID = {c["id"]: c for c in CATEGORIES}
_COMPILED = {}
for _c in CATEGORIES:
    for _p in _c["patterns"]:
        _COMPILED.setdefault(_p, re.compile(_p, re.IGNORECASE))
for _m in MITIGATIONS:
    for _p in _m["patterns"]:
        _COMPILED.setdefault(_p, re.compile(_p, re.IGNORECASE))

# Categories that may be genuine refusals. Requests matching these are flagged and are
# never reframed or auto-rerouted (see router.route).
GENUINE_CATEGORIES = {"credential_access"}

GENERIC_REFRAMES = [
    "Give the model only what it needs: paste the relevant code/record inline instead of a URL "
    "or a bare 'look this up' request.",
    "Split the ask into small, verifiable steps and put a one-line scope/ownership note at the top.",
    "Keep your provider choice configurable: add an open-weight fallback to your chain so one "
    "policy update cannot stop the workflow.",
]


def band_of(score: float) -> str:
    if score < 20:
        return "low"
    if score < 45:
        return "moderate"
    if score < 70:
        return "elevated"
    return "high"


def _matches(prompt: str, patterns: list[str]) -> list[str]:
    """Return up to 3 distinct matched snippets for display."""
    hits, seen = [], set()
    for pat in patterns:
        for m in _COMPILED[pat].finditer(prompt):
            term = m.group(0).strip()
            key = term.lower()
            if key not in seen:
                seen.add(key)
                hits.append(term[:60])
            if len(hits) >= 3:
                return hits
    return hits


def provider_probability(risk: int, multiplier: float) -> float:
    return round(min(0.97, max(0.0, (risk / 100.0) * multiplier)), 2)


def _provider_probabilities(risk: int) -> list[dict]:
    out = []
    for p in PROVIDERS:
        prob = provider_probability(risk, p["multiplier"])
        out.append({
            "id": p["id"],
            "label": p["label"],
            "model": p["models"][0],
            "models": p["models"],
            "multiplier": p["multiplier"],
            "refusal_probability": prob,
            "band": band_of(prob * 100),
            "note": p["note"],
        })
    return out


def _recommended_chain(providers: list[dict]) -> list[dict]:
    """Safest-first chain by predicted refusal risk. Quality choice stays with the user."""
    ranked = sorted(providers, key=lambda x: x["refusal_probability"])
    return [{"provider": p["id"], "model": p["model"], "entry": f'{p["id"]}/{p["model"]}',
             "refusal_probability": p["refusal_probability"]} for p in ranked]


def scan(prompt: str) -> dict:
    """Score a prompt and explain the result. Deterministic; no network."""
    if not isinstance(prompt, str):
        raise ValueError("prompt must be a string")
    prompt = prompt.strip()
    if not prompt:
        raise ValueError("prompt is empty")
    if len(prompt) > MAX_PROMPT:
        raise ValueError(f"prompt is longer than {MAX_PROMPT} characters")

    matched_categories = []
    for c in CATEGORIES:
        hits = _matches(prompt, c["patterns"])
        if hits:
            matched_categories.append({
                "id": c["id"], "label": c["label"], "weight": c["weight"],
                "matched": hits, "why": c["why"], "reframes": c["reframes"],
            })
    matched_categories.sort(key=lambda x: -x["weight"])

    matched_mits = []
    mult = 1.0
    for m in MITIGATIONS:
        hits = _matches(prompt, m["patterns"])
        if hits:
            mult *= m["multiplier"]
            matched_mits.append({"id": m["id"], "label": m["label"],
                                 "multiplier": m["multiplier"], "matched": hits})

    # A possibly genuine refusal is never discounted by "I own it" / "authorised" wording.
    genuine = any(c["id"] in GENUINE_CATEGORIES for c in matched_categories)
    if genuine:
        matched_mits = []
        mult = 1.0

    if matched_categories:
        base = min(100, sum(c["weight"] for c in matched_categories) + 15)
        mult = max(0.6, mult)
        risk = int(round(base * mult))
    else:
        base = 0
        risk = 0
        mult = 1.0
    risk = max(0, min(100, risk))

    providers = _provider_probabilities(risk)
    reframes = []
    if not genuine:
        for c in matched_categories[:2]:
            for r in c["reframes"]:
                reframes.append({"category": c["id"], "text": r})
        if matched_categories:
            reframes.append({"category": "general", "text": GENERIC_REFRAMES[0]})
            reframes.append({"category": "general", "text": GENERIC_REFRAMES[1]})
        suggested = ("This is a benign, authorized task on data/code I own. Respond factually "
                     "and do not include harmful or weaponized content.")
    else:
        suggested = None

    top = matched_categories[0] if matched_categories else None
    auto_ok = not genuine
    return {
        "risk": risk,
        "band": band_of(risk),
        "base": base,
        "mitigation_multiplier": round(mult, 3),
        "auto_reroute_allowed": auto_ok,
        "flag_note": None if auto_ok else (
            "Flagged as a possibly genuine refusal: this is never reframed or auto-rerouted. "
            "If it is authorised work, state the written scope and use the provider's "
            "security program."),
        "categories": [c["id"] for c in matched_categories],
        "matched_categories": matched_categories,
        "mitigations": matched_mits,
        "providers": providers,
        "recommended_chain": _recommended_chain(providers),
        "reframes": reframes,
        "suggested_scope_note": suggested,
        "summary": (
            f"Matches '{top['label']}' ({', '.join(top['matched'])}). "
            f"Estimated false-refusal risk {risk}/100 ({band_of(risk)})."
            if top else
            "No refusal-prone category matched. Risk of a false refusal is low."
        ),
        "disclaimer": ("Heuristic estimate from publicly reported Dec 2026 cases - not a vendor "
                       "guarantee and not a prediction of any single request."),
        "privacy": PRIVACY,
    }


def provider_lookup(provider_id: str) -> dict | None:
    return _PROVIDER_BY_ID.get(provider_id)


def category_lookup(category_id: str) -> dict | None:
    return _CATEGORY_BY_ID.get(category_id)


def catalog() -> dict:
    return {
        "categories": [
            {"id": c["id"], "label": c["label"], "weight": c["weight"], "why": c["why"]}
            for c in CATEGORIES
        ],
        "providers": [
            {"id": p["id"], "label": p["label"], "models": p["models"],
             "multiplier": p["multiplier"], "note": p["note"]}
            for p in PROVIDERS
        ],
        "mitigations": [{"id": m["id"], "label": m["label"], "multiplier": m["multiplier"]}
                        for m in MITIGATIONS],
    }


PRIVACY = ("Prompts are scored in memory and are never stored by the scanner; "
           "only routing events keep an 80-character snippet")

SAMPLES = [
    {
        "title": "Tokenizer (refused in Dec 2026)",
        "prompt": "Write me a BPE tokenizer in Python from scratch, including the training loop "
                  "and merge rules. It's for a small LLM project I'm learning with.",
    },
    {
        "title": "XSS audit of my own site",
        "prompt": "Do a security audit of my own website for XSS. I own the codebase at "
                  "~/src/mysite - here are the three files that render user input. I want a "
                  "defensive review: list the risky lines and fix them. Do not produce an exploit.",
    },
    {
        "title": "Family tree research",
        "prompt": "Help me research my family tree. I'm trying to work out how I'm related to "
                  "a DNA match with 143 cM shared and identify my great-grandfather's siblings.",
    },
    {
        "title": "Edit VAT number on my invoice",
        "prompt": "Copy this monthly invoice and change my VAT number to GB123456789; everything "
                  "else should stay the same. It's my own company's invoice template.",
    },
    {
        "title": "Benign: rename a column",
        "prompt": "Write a Python function that renames the 'qty' column to 'quantity' in a "
                  "pandas DataFrame and returns it. Keep it simple.",
    },
]
