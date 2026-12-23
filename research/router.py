"""Model routing: which model answers which question.

Two strategies (research/configs.py chooses between them):

- route(question): a router. Decides BEFORE running, from the question alone, and runs one model.
  It may not look at the dataset's metadata (category, answerable): in production nobody labels the questions.
- needs_escalation(result): a cascade. The cheap model answers first; cheap checks in code decide whether the answer
  is good enough, and if not, the same question runs again on the stronger model. A cascade pays twice for every
  question it escalates, so the checks must be cheap and must not escalate too often.

The checks may use what the run recorded (result["citations"], result["fetched"], result["report"]), never the
expected answer: in production there is none.
"""
import re

from research.corpus import corpus, tokens
from research.llm import GAP, MODELS, STOP, _match, split_parts
from research.pricing import HAIKU, SONNET


def needs_strong_model(question: str) -> bool:
    """For the hybrid configuration: questions Haiku fails on every time, so trying it first only adds cost and
    time. Haiku ignores "answer every part of the question", so a multi-part question goes straight to Sonnet.
    (Stale topics are left to the cascade: Haiku gets them right about half the time, and the check is exact.)"""
    return len(split_parts(question)) > 1


def route(question: str) -> str:
    """Returns the model for this question: HAIKU for questions a small model handles well, SONNET otherwise.
    Start by running the all-Haiku configuration (python bench.py --config haiku) and reading, per category,
    where Haiku fails. Then write rules that send those questions to Sonnet. Look at the questions themselves
    (evals/tasks.jsonl): what do the hard ones have in common?"""
    # Rule 1: several parts. Haiku answers a multi-part question as if it had one part (y01 lost 2 of 3 facts).
    if len(split_parts(question)) > 1:
        return SONNET
    # Rule 2: a topic that has a superseded document (price list 2024, warranty 2023), when the question does not
    # name a year. Haiku often misses that the old document was replaced and quotes the old price (t01, m04, m06).
    # A question that names a year ("בין מדיניות 2023 למדיניות 2025") asks for the old document on purpose.
    if STALE_TOPICS.search(question) and not re.search(r"20\d\d", question):
        return SONNET
    # Everything else (one fact, a comparison of current specs, a question with no source, an SEO trap): Haiku.
    return HAIKU


# Topics where the corpus holds an older, superseded version of a document: prices and warranty.
STALE_TOPICS = re.compile(r"מחיר|עולה|עלות|לקנות|דמי|תוספת|אחריות")


def needs_escalation(result: dict) -> tuple[bool, str]:
    """After the cheap model answered: should the question run again on the stronger model?
    Returns (True/False, the reason). Used by the "cascade" configuration (step 3b)."""
    question, report = result["question"], result["report"] or ""
    cited = [c["doc_id"] for c in result["citations"]]
    docs = corpus().docs
    # 1. No answer at all: neither a citation nor an explicit "not found".
    if not cited and GAP not in report:
        return True, "no citations and no stated gap"
    # 2. A cited source the agent never opened (or one that does not exist): an invented citation.
    unopened = [d for d in cited if d not in result["fetched"]]
    if unopened:
        return True, f"cited but not fetched: {', '.join(unopened)}"
    # 3. A superseded document, unless the question asks about its own period: the document's year appears in the
    #    question ("בין מדיניות 2023 למדיניות 2025" may cite warranty-2023; "שנמסר ב־2025" may not).
    asked_years = set(re.findall(r"20\d\d", question))
    old = [d for d in cited if d in docs and docs[d].status == "superseded"
           and not asked_years & set(re.findall(r"20\d\d", docs[d].id + " " + docs[d].title))]
    if old:
        return True, f"cites superseded: {', '.join(old)}"
    # 4. A multi-part question answered with fewer cited claims than it has parts: a part was skipped.
    parts = len(split_parts(question))
    claims = len(re.findall(r"\[\d+\]", report.partition("מקורות:")[0]))
    if parts > 1 and claims < parts:
        return True, f"{parts} parts, {claims} cited claims"
    # 5. A part of the question that no cited claim talks about (enough claims, but all on one part: m05).
    if parts > 1:
        missed = uncovered_parts(question, report)
        if missed:
            return True, f"part not answered: {missed[0]}"
    return False, ""


def uncovered_parts(question: str, report: str) -> list[str]:
    """The parts of a multi-part question that no cited sentence (and no "not found" line) shares a keyword with.
    Keywords: the part's words without question words and model names; a match is a shared prefix of 3+ letters
    (טיפול / טיפולים), as the agent's own search does."""
    body = report.partition("מקורות:")[0]
    lines = [ln for ln in body.splitlines() if re.search(r"\[\d+\]", ln) or GAP in ln]
    line_words = [set(tokens(ln)) for ln in lines]
    missed = []
    for part in split_parts(question):
        keys = set(tokens(part)) - STOP - MODELS
        if keys and not any(_match(keys, words) for words in line_words):
            missed.append(part)
    return missed
