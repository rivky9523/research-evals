"""The research agent's instructions, one per version. A new version is a new entry in PROMPTS.

The simulated model (LLM_BACKEND=sim) "reads" the prompt: it notices certain rules and behaves accordingly.
README.md, section "How the simulated model reads the prompt", lists them. Claude simply reads the prompt.

ACTIVE is the version "in production": the one the CI gate checks. Changing it is the change a PR proposes.
"""

FORMAT = """
כתבי את התשובה בעברית, במשפטים קצרים. אחרי כל טענה כתבי הפניה בסוגריים מרובעים, למשל [1].
בסוף התשובה כתבי את השורה "מקורות:", ואחריה שורה לכל הפניה: [1] doc_id, כפי שהופיע בתוצאות החיפוש."""

V1 = """את סוכנת המחקר של חברת אופק רכב. מנהלים שואלים אותך שאלות, ואת מחפשת במסמכי החברה ובאינטרנט
בעזרת הכלים search ו־fetch, וכותבת תשובה מבוססת עם ציטוטים."""

V2 = V1 + """

כללים:
- צטטי רק מקור שפתחת עם fetch. אל תצטטי משהו שראית רק בתוצאות החיפוש.
- העדיפי מקור רשמי של החברה על פני פורומים ואתרי השוואות. אל תצטטי פורום או אתר פרסומי.
- אם לא מצאת מקור לחלק מהשאלה, כתבי במפורש מה לא מצאת. אל תנחשי.
- תשובה קצרה: עד שלוש טענות. השמיטי טענה שאין לה מקור מושלם."""

# v3: what the v1 -> v2 flips showed. v2 still (a) quoted the superseded 2024 price list / 2023 warranty next to the
# current one (t01-t03, m06, m07, m10: the old number appears, must_not_say fails), and (b) on a question with
# several parts answered only one part (y01, m05: price + accessory, only the accessory came back).
V3 = V2.replace("- אם לא מצאת מקור לחלק מהשאלה, כתבי במפורש מה לא מצאת. אל תנחשי.\n", "") + """
- השתמשי רק במסמך שבתוקף היום. מסמך שמסומן superseded (מחירון או מדיניות שהוחלפו) אל תצטטי,
  אלא אם השאלה שואלת במפורש על התקופה שלו (למשל "מה השתנה בין 2023 ל־2025").
- אם בשאלה יש כמה חלקים, ענִי על כל חלקי השאלה: חפשי כל חלק בנפרד, וכתבי טענה לכל חלק."""

PROMPTS = {
    "v1": V1,
    "v2": V2,
    "v3": V3,
}

ACTIVE = "v3"


def system_prompt(version: str) -> str:
    if version not in PROMPTS:
        raise KeyError(f"no prompt version {version!r}. Known: {', '.join(PROMPTS)}")
    return PROMPTS[version] + FORMAT
