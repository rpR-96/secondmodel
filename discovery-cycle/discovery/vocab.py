"""Vocabulary used by the hunter (classification) and validator (scoring).

Pure stdlib regexes. Deliberately transparent: every score component points back
to phrases a human can find in the evidence.
"""
import re

def _rx(parts):
    return re.compile("|".join("(?:%s)" % p for p in parts), re.IGNORECASE)

# A signal is "pain" when someone describes being blocked, wasting time, or asking for a tool.
PAIN = _rx([
    r"is there (?:a|any) tool", r"is there a service", r"any tool for", r"recommend a tool",
    r"what do you (?:guys )?use", r"how do you (?:handle|deal|manage)", r"anyone else",
    r"still manual", r"\bmanually\b", r"by hand", r"hate (?:doing|it|that)", r"sick of", r"fed up",
    r"wast(?:e|ed|es|ing) (?:so much )?time", r"wasting hours", r"hours (?:every|a) week",
    r"takes hours", r"spending hours", r"spends hours", r"nightmare", r"frustrat", r"painful",
    r"pain in the", r"error[- ]prone", r"no good (?:tool|solution|way)", r"nothing works",
    r"doesn't exist", r"no solution", r"wish there was", r"i wish", r"copy[- ]paste",
    r"double[- ]entry", r"re-?keying", r"chasing", r"overdue", r"frozen", r"locked out",
    r"shut (?:it|my|our|the account) down", r"closed (?:our|my) account", r"fined", r"penalt",
    r"rejected", r"refused", r"false (?:positive|refusal|flag)", r"unreliable", r"regression",
    r"outage", r"can'?t trust", r"don'?t trust", r"stuck", r"tedious", r"duplicate work",
    r"who has time", r"wastes", r"wasted", r"lost hours", r"hours debugging", r"hours a week",
])

# A signal is "change" when the environment is shifting (rules, deadlines, incidents, growth).
CHANGE = _rx([
    r"new (?:rule|law|regulation|requirement|mandate|tariff|fee|tax)", r"regulation", r"regulator",
    r"mandate", r"mandatory", r"\bban(?:ned|s)?\b", r"crackdown", r"deadline", r"starting (?:in|from|january|2026|2027)",
    r"from (?:january )?202[67]", r"will require", r"requires", r"requirement", r"shortage", r"surge",
    r"soar(?:ing|s)?", r"rising", r"recall", r"outage", r"investigation", r"fined", r"fine\b", r"penalt",
    r"tariff", r"fraud", r"crisis", r"warns", r"warning", r"compliance", r"breach", r"leak", r"scam",
    r"ai[- ]?slop", r"ai[- ]generated", r"fake review", r"class action", r"lawsuit", r"court rules",
    r"2027", r"goes live", r"effective", r"enforce",
])

# Cost / severity language grouped so overlapping synonyms do not double-count.
COST_GROUPS = {
    "time": _rx([r"\bhours?\b", r"\bminutes?\b", r"\bdays?\b", r"\bweeks?\b", r"time[- ]consuming",
                 r"every (?:week|month|day)", r"per (?:invoice|request|item|customer)", r"queue", r"backlog"]),
    "money": _rx([r"\$", r"\bdollars?\b", r"\bcosts?\b", r"\bexpensive\b", r"\bfees?\b", r"\bpaid\b",
                  r"\bbills?\b", r"\bspend(?:ing|s)?\b", r"\brevenue\b", r"\bbudget\b", r"\bprice\b",
                  r"\bpricing\b", r"\binvoice\b", r"\boverdue\b", r"\brefund\b", r"\bcharge[sd]?\b",
                  r"\bsalary\b", r"\bpayroll\b", r"\blose\b", r"\blost\b", r"\bthousands?\b"]),
    "risk": _rx([r"\bfine[sd]?\b", r"\bpenalt", r"\blawsuit\b", r"\breject(?:ed|ion)?\b", r"\brefus(?:ed|al)\b",
                 r"\bfrozen\b", r"\blocked\b", r"\bshut ?down\b", r"\bclos(?:ed|ure)\b", r"\boutage\b",
                 r"\bdowntime\b", r"\bbreach\b", r"\bfraud\b", r"\bfail(?:s|ed|ure|ing)?\b", r"\berror[s]?\b",
                 r"\bblock(?:ed|ing)?\b", r"\bdenied\b", r"\bregression\b", r"\bdeadline\b", r"\baudit\b"]),
    "emotion": _rx([r"nightmare", r"\bhate\b", r"frustrat", r"painful", r"sick of", r"fed up", r"desperate",
                    r"scared", r"\bpanic\b", r"\bannoy", r"\bterrible\b", r"\bawful\b", r"insane", r"ridiculous",
                    r"\bhell\b", r"exhaust"]),
}

# Willingness-to-pay signals, split by strength.
# STRONG: explicit intent to spend, hire or get a quote -> buying intent.
STRONG_WTP_TERMS = _rx([
    r"pay for", r"i'?d pay", r"would pay", r"happily pay", r"pay someone", r"\bwe pay\b", r"\bwe paid\b",
    r"\bpaying \$", r"\bhire\b", r"\bhiring\b", r"freelancer", r"consultant", r"\bquote\b", r"\bbudget\b",
    r"outsourc", r"worth (?:it|paying|the)",
])
# WEAK: mentioning software, tools, prices or agencies in general discussion.
WEAK_WTP_TERMS = _rx([
    r"\bpricing\b", r"\bprice\b", r"subscription", r"\bsaas\b", r"\bsoftware\b", r"\btool\b", r"\bservice\b",
    r"\bagency\b", r"bookkeeper", r"\baccountant\b",
])
WTP_TERMS = _rx([
    r"pay for", r"i'?d pay", r"would pay", r"happily pay", r"pay someone", r"\bwe pay\b", r"\bwe paid\b",
    r"\bpaying \$", r"\bhire\b", r"\bhiring\b", r"freelancer", r"consultant", r"\bquote\b", r"\bbudget\b",
    r"\bpricing\b", r"\bprice\b", r"subscription", r"\bsaas\b", r"\bsoftware\b", r"\btool\b", r"\bservice\b",
    r"outsourc", r"\bagency\b", r"bookkeeper", r"\baccountant\b", r"worth (?:it|paying|the)",
])

# Momentum: external change that makes the problem grow.
MOMENTUM_TERMS = _rx([
    r"new (?:rule|law|regulation|requirement)", r"regulation", r"mandate", r"mandatory", r"deadline",
    r"\bban(?:ned|s)?\b", r"crackdown", r"requires", r"requirement", r"shortage", r"surge", r"soar",
    r"rising", r"recall", r"outage", r"lawsuit", r"fine[sd]?\b", r"penalt", r"tariff", r"2027",
    r"starting", r"investigation", r"warns", r"enforce",
])

# Solvability: the work is document/spreadsheet/queue-shaped, so software can help.
SOLVABILITY_TERMS = _rx([
    r"\bmanual", r"spreadsheet", r"excel", r"\bemail", r"\binbox\b", r"\bpdf\b", r"\bforms?\b", r"\bportal\b",
    r"data entry", r"paperwork", r"invoice", r"automat", r"\bapi\b", r"\bagent\b", r"\bparse", r"\bvalidat",
    r"template", r"\bexport", r"reconcil", r"copy", r"upload", r"checklist", r"workflow", r"document",
    r"\breview", r"tracker", r"spreadsheets",
])

# Competition gap: people publicly saying the tool does not exist or asking for one.
GAP_TERMS = _rx([
    r"is there (?:a|any) tool", r"is there a service", r"any tool for", r"recommend", r"alternative to",
    r"how do you", r"what do you use", r"anyone else", r"anyone know", r"still no", r"doesn'?t exist",
    r"no solution", r"nothing works", r"wish there was", r"looking for", r"does anyone",
])

MAX_RECENT_DAYS = 90
