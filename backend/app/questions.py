"""Work out what a planner is asking, and find documents that match the words used."""

import re
from dataclasses import dataclass
from datetime import date

from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, TfidfVectorizer

# Key phrases for the two kinds of question we answer. A question about a rule or document is neither.
ABOUT_RULES = r"polic|\brules?\b|guid(ance|eline)|approv|notice|document"
SHORTAGE = (
    r"\brisk|\bshort|stock[- ]?outs?\b|out of stock|\b(run|running|runs|ran) (out|low)|(low on|enough) stock|worr(y|ied)|"
    r"prioriti[sz]e|attention|trouble|urgent|needs? action|\boptions?\b|(should|can|do) (we|i|the planner) do\b"
)
PROMISE = (
    r"promis|commit|deadline|(priority|important) order|\bcustomer\b|fulfil|honou?r|(deliver|ship|supply|send) [\d,]+"
)
WHICH = r"\b(which|what) (product|item|warehouse|sku)s?\b"
MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]
DATE = re.compile(
    rf"\b(?:(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?(?P<m1>{'|'.join(MONTHS)})[a-z]*"
    rf"|(?P<m2>{'|'.join(MONTHS)})[a-z]*\s+(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?)\b", re.I)

COMMON = ENGLISH_STOP_WORDS | {"time", "times"}
MATCH = 0.15  # documents less similar than this are not shown
SHOWN = 3


@dataclass(frozen=True)
class Question:
    kind: str | None  # shortage, promise, or None if we cannot answer it
    products: list[str]
    warehouse: str | None = None
    quantity: int | None = None
    due: date | None = None


def read(text: str, today: date, warehouses: list[str]) -> Question:
    products = list(dict.fromkeys(found.upper() for found in re.findall(r"\bP\d{3}\b", text, re.I)))
    warehouse = next((w for w in warehouses if re.search(rf"\b{w.removeprefix('WH-')}\b", text, re.I)), None)
    due, rest = None, re.sub(r"\b[PS]\d{3}\b", " ", text, flags=re.I)
    if found := DATE.search(rest):
        month = MONTHS.index((found["m1"] or found["m2"]).lower()[:3]) + 1
        rest = rest.replace(found[0], " ")
        try:
            due = date(today.year, month, int(found["d1"] or found["d2"]))
        except ValueError:  # such as 31 September
            due = None
    number = re.search(r"(?<![\d.,-])(\d{1,3}(?:,\d{3})+|\d+)(?![\d.]*\d)(?!\s*(?:days?|weeks?|months?|hours?|%|percent))", rest, re.I)
    quantity = int(number[1].replace(",", "")) if number else None
    return Question(_kind(text), products, warehouse, quantity or None, due)


def _kind(text: str) -> str | None:
    def has(pattern: str) -> bool:
        return re.search(pattern, text, re.I) is not None

    if has(ABOUT_RULES):
        return None
    if has(SHORTAGE) and has(WHICH):  # "Which product is at risk before the customer deadline?"
        return "shortage"
    if has(PROMISE):
        return "promise"
    return "shortage" if has(SHORTAGE) else None


def _words(text: str) -> list[str]:
    """Telling words without their endings, so "approve" matches "approval"."""
    words = [w for w in re.findall(r"\w\w+", text.lower()) if w not in COMMON and not w.isdigit()]
    return [re.sub(r"(ies|es|s|al|ed|e|ing)$", "", w) if len(w) > 4 else w for w in words]


def closest_documents(text: str, documents: list[dict]) -> list[dict]:
    """The current documents that share the most telling words with the question (TF-IDF)."""
    current = [d for d in documents if d["status"] == "Current"]
    if not current:
        return []
    words = TfidfVectorizer(tokenizer=_words, token_pattern=None, sublinear_tf=True)
    known = words.fit_transform(
        f"{d['document_type']}. {d['title']}. {d['product_or_supplier']}. {d['document_text']}" for d in current)
    scores = (words.transform([text]) @ known.T).toarray()[0]
    best = sorted(zip(scores, current), key=lambda pair: (-pair[0], pair[1]["document_id"]))
    return [document for score, document in best[:SHOWN] if score >= MATCH]
