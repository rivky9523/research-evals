# דוח: Token Economics לסוכן המחקר

**שם:** RIVKY PERETZ, YEHUDIT POLLACK

כל המדידות: 30 משימות (20 של הערכה ועוד 10 שלנו מ־`my_tasks.jsonl` של שיעור 4) × 3 ניסיונות, `LLM_BACKEND=sim`, הנחיה v4. כל תצורה רצה כ־experiment ב־Langfuse על ה־dataset `research/ofek-regression`, וכל אחת מתחילה עם cache קר.

## חלק 1: לפני השינוי

| | baseline |
|---|---|
| עלות לתשובה ($) | 0.0163 |
| p50 / p95 (שניות) | 9.3 / 13.9 |
| task_pass_rate | 0.93 |

**כמה קריאות למודל יש בריצה טיפוסית, ולמה ה־input של הקריאה האחרונה גדול מזה של הראשונה?**
בריצה טיפוסית יש 3 קריאות למודל: הראשונה מחליטה מה לחפש (search), השנייה אילו מסמכים לפתוח (fetch), והשלישית כותבת את התשובה. ב־s01 ("מה טווח הנסיעה של אופק E5"), ה־input של הקריאות היה **973, אחר כך 1,412, ואחר כך 2,953 tokens**.

ה־API לא זוכר כלום בין קריאות. לכן כל קריאה שולחת מחדש את כל מה שהיה לפניה: הכלים, ה־system prompt (כולל קטלוג המסמכים), השאלה, תוצאות החיפוש, ובקריאה האחרונה גם את הטקסט המלא של המסמכים שנפתחו. ה־input גדל עם כל סבב, ובלי cache משלמים מחיר מלא על אותו prefix שוב ושוב.

**אם הסוכן עונה על 2,000 שאלות ביום, כמה זה עולה בחודש?**
0.0163 × 2,000 × 30 ≈ **978$ לחודש** (כ־11,700$ לשנה).

## חלק 2: Prompt caching

| | baseline | cached-before-fix | cached |
|---|---|---|---|
| עלות לתשובה ($) | 0.0163 | 0.0128 (−21%) | 0.0106 (−35%) |
| cache (חלק ה־input מה־cache) | 0% | 47% | 64% |
| prefix | 0% | 0% | 99% |
| p50 / p95 | 9.3 / 13.9 | 9.1 / 13.5 | 9.0 / 13.4 |

האיכות זהה בשלוש התצורות: pass 0.93, vital 0.90, grnd 0.92.

**2a.** ב־`build_request` (`research/llm.py`) הוספנו שני breakpoints:
1. `req["system"]` הפך לרשימה עם בלוק טקסט אחד שנושא `cache_control: {"type": "ephemeral"}`. ה־tools וה־system משותפים לכל הריצות.
2. `req["cache_control"] = {"type": "ephemeral"}` ברמת הבקשה (automatic caching). הוא מסמן את הבלוק האחרון, וכך כל סבב קורא את השיחה עד עכשיו מה־cache.

**מה שבר את ה־cache, איך מצאת את זה, ואיך תיקנת בלי לאבד את המידע?**
אחרי 2a, `cache` עלה ל־47%, אבל `prefix` נשאר 0%. מכאן הסקנו שבתוך ריצה אחת הסבבים כן קוראים זה את זה מה־cache, אבל אף ריצה לא קוראת את ה־system prompt שריצה אחרת כתבה. כלומר, משהו בתחילת הבקשה שונה בין ריצות.

ב־`research/prompts.py`, הפונקציה `system_prompt()` החזירה `header(run_id) + PROMPTS[version]()`. ה־header הוא השורה שצוות הלוגים ביקש: `מזהה ריצה: <id> · <תאריך ושעה עד השנייה>`, **בבייט הראשון** של ה־system prompt. ה־cache מתאים prefix בדיוק, מההתחלה, ולכן שינוי אחד בהתחלה הופך כל מה שאחריו ל־miss. כל ריצה כתבה ל־cache את הקטלוג ואת הכללים, כ־1,000 tokens, במחיר כתיבה (×1.25), ואף ריצה לא קראה אותם.

**התיקון:** הוצאנו את ה־header מ־`system_prompt()` והעברנו אותו ל־`first_message()`. עכשיו ההודעה הראשונה של המשתמש היא `שאלה\n\n(מזהה ריצה: … · תאריך ושעה)`. ה־tools וה־system זהים בייט אחר בייט בכל ריצה, ונקראים מה־cache. המזהה והשעה עדיין נשלחים בכל בקשה ומופיעים ב־trace, ולכן צוות הלוגים לא מאבד דבר. הכלל: מה שקבוע, בהתחלה. מה שמשתנה, בסוף. אחרי התיקון `prefix` קפץ מ־0% ל־99%, וה־cache חוסך 35% במקום 21%.

**למה ה־cache חסך הרבה כסף ומעט זמן?**
קריאה מה־cache עולה עשירית ממחיר input רגיל ב־Sonnet (0.10$ לעומת 2$ למיליון), וה־input הוא רוב ה־tokens בכל בקשה. לכן החיסכון בכסף גדול. בזמן, לעומת זאת, רוב הריצה הולכת על **כתיבת ה־output**, בקצב של 75 tokens לשנייה, יחד עם זמן קבוע עד ה־token הראשון. עיבוד input לוקח רק 0.12 שניות לכל 1,000 tokens. גם אם כל ה־input היה מעובד מיד, חוסכים פחות משנייה לריצה. לכן p50 ירד רק מ־9.3 ל־9.0 שניות.

## חלק 3: Model routing

| | cached | haiku | opus | routed | cascade | **hybrid** |
|---|---|---|---|---|---|---|
| עלות לתשובה ($) | 0.0106 | 0.0005 | 0.0212 | 0.0061 | 0.0032 | **0.0048** |
| p50 / p95 | 9.0 / 13.4 | 4.4 / 5.6 | 13.1 / 19.8 | 5.7 / 13.4 | 4.6 / 17.0 | **4.6 / 13.5** |
| task_pass_rate | 0.93 | 0.73 | 0.93 | 0.93 | 0.93 | **0.93** |
| חלק התשובות מ־Haiku | 0% | 100% | 0% | 50% | 78% | **68%** |
| הועברו ל־Sonnet (escal) | | | | | 22% | **9%** |

**באילו קטגוריות Haiku נכשל? שתי משימות שקראנו, ומה השתבש בכל אחת.**

| קטגוריה | cached | haiku |
|---|---|---|
| stale (5) | 1.00 | **0.40** |
| synthesis (4) | 1.00 | **0.50** |
| seo_bait (3) | 1.00 | **0.67** |
| single, comparison, no_source | 1.00 / 0.83 / 0.83 | ללא שינוי |

המשימות ש־Haiku הפיל: y01, t01, m05, m06, m07, m10. יש שני דפוסים:
- **t01** ("מה המחיר של אופק E5 בגימור בסיסי?"): Haiku פתח את שני המחירונים, וציטט גם את `price-list-2024`, שהוחלף, עם המחיר הישן 174,900 (must_not_say). הוא לא שם לב שהמסמך כבר לא בתוקף. אותה טעות קרתה ב־m06 וב־m07, שתיהן שאלות מחיר.
- **m10** ("כמה עולה אופק E5 בגימור בסיסי, וכמה כוח סוס יש לו?", מהמשימות שלנו): Haiku ענה רק על המחיר, משורה מהמחירון, והתעלם לגמרי מהחלק של כוח הסוס (missing vital n2). זה אותו דפוס כמו ב־y01 וב־m05: Haiku עונה על שאלה עם כמה חלקים כאילו יש בה חלק אחד.

**Opus:** אותה איכות כמו Sonnet (0.93), עם vital ו־grnd טובים במעט (0.92 / 0.93 לעומת 0.90 / 0.92), אבל במחיר כפול (0.0212$) ועם p95 של 19.8 שניות, מעל התקציב של 15. אין משימה אחת ש־Sonnet מפיל ו־Opus מעביר, ולכן בדאטהסט הזה הוא לא מצדיק את המחיר.

**כללי ה־router שלנו, ולמה כל כלל:** (`route` ב־`research/router.py`. רק הטקסט של השאלה, בלי metadata)
1. **שאלה עם כמה חלקים** (`split_parts` מחזירה יותר מחלק אחד) → Sonnet. Haiku מתעלם מהכלל "כל חלקי השאלה" (y01, m05, m10).
2. **נושא שיש לו מסמך שהוחלף**, כשהשאלה לא מזכירה שנה → Sonnet. במאגר יש בדיוק שני מסמכים כאלה: מחירון 2024 ואחריות 2023. לכן הכלל תופס מילים של מחיר ואחריות: `מחיר|עולה|עלות|לקנות|דמי|תוספת|אחריות`. שאלה שמזכירה שנה, כמו "בין מדיניות 2023 למדיניות 2025", מבקשת את המסמך הישן בכוונה, ו־Haiku מטפל בה נכון (c01).
3. **כל השאר** → Haiku: עובדה אחת, השוואת מפרטים עדכניים, שאלה בלי מקור ומלכודת SEO.

התוצאה: אותה איכות כמו `cached` בכל קטגוריה, 50% מהתשובות מ־Haiku, ועלות נמוכה ב־62% מ־baseline.

**הבדיקות ב־cascade, וכמה שאלות עברו ל־Sonnet:** (`needs_escalation`. רק מה שהריצה רשמה)
1. אין אף ציטוט, וגם לא נכתב "לא מצאתי מקור": אין תשובה.
2. מקור שצוטט ולא נפתח ב־fetch, או שלא קיים: ציטוט מומצא.
3. מקור שצוטט ומסומן `superseded`, כשהשאלה לא מזכירה שנה.
4. שאלה עם כמה חלקים, ופחות טענות מצוטטות מחלקים.
5. שאלה עם כמה חלקים, ויש חלק שאף משפט מצוטט לא חולק איתו מילת מפתח (`uncovered_parts`).

**איך הגענו לזה (שלושה סבבים):**
- **cascade v1** (בדיקות 1 עד 4): 0.0021$, אבל pass ירד ל־0.90. המשימה שלנו m05 ("כמה עולה E7 בגימור מלא, וכמה עולה ארגז גג שמתאים לו?") עברה בלי escalation: Haiku כתב שלוש טענות, כולן מקטלוג האביזרים ואף אחת על המחיר. מספר הטענות הספיק, אבל חלק מהשאלה דולג. לכן הוספנו את בדיקה 5.
- **cascade v2** (עם בדיקה 5): האיכות חזרה ל־0.93 בכל קטגוריה, ו־22% מהריצות הועברו ל־Sonnet. אבל p95 קפץ ל־**17.0 שניות**, מעל התקציב. ריצה שהועברה משלמת פעמיים, בכסף ובזמן. שאלות עם כמה חלקים (y01, y02, m05, m10) הועברו **בכל** ניסיון, כי Haiku לא מסוגל לענות עליהן. הניסיון הראשון היה בזבוז נטו.
- **hybrid** (תצורה חדשה ב־`configs.py`, `needs_strong_model` ב־`router.py`): שאלה עם כמה חלקים הולכת **ישר** ל־Sonnet, כמו כלל 1 של ה־router. כל שאר השאלות עוברות דרך ה־cascade. שאלות מחיר ואחריות נשארות ב־cascade בכוונה: Haiku עונה עליהן נכון בערך בחצי מהמקרים, ובדיקה 3 מזהה בדיוק את המקרים שבהם טעה. כך משלמים על Sonnet רק כשהטעות באמת קרתה, ולא מראש כמו ב־routed.

ב־hybrid רק **9% מהריצות הועברו** (8 מתוך 90), כולן בגלל ציטוט של מסמך שהוחלף: t01, t02, t03, m06 ו־m07, ורק בניסיונות שבהם Haiku באמת טעה. 68% מהתשובות מגיעות מ־Haiku, יותר מ־routed (50%). העלות נמוכה ב־21% מ־routed, ו־p95 נשאר 13.5 שניות.

## חלק 4: ההחלטה

הפלט של `python compare_configs.py baseline cached haiku opus routed cascade hybrid --max-p95 15`:

```
The decision
  baseline                     allowed
  cached                       allowed
  haiku              ◆ Pareto  out: pass rate 0.73 < 0.93 − 0.03; category drop: seo_bait 1.00→0.67, stale 1.00→0.40, synthesis 1.00→0.50
  opus                         out: p95 19.8s > 15.0s
  routed                       allowed
  cascade            ◆ Pareto  out: p95 17.0s > 15.0s
  hybrid                       allowed

→ hybrid: the cheapest allowed configuration, 71% cheaper than baseline.
```

**איזו תצורה בחרנו, כמה היא חוסכת, ומה היינו בודקות לפני שמעבירים אותה לפרודקשן עם Claude אמיתי?**
בחרנו ב־**hybrid**: 0.0048$ לתשובה במקום 0.0163$, **חיסכון של 71%**. ב־2,000 שאלות ביום זה כ־288$ לחודש במקום 978$. זה יותר מהחצי שצוות הכספים ביקש, ומתחת לתקציב של 0.008$. ה־pass rate נשאר 0.93, ואף קטגוריה לא ירדה. p50 ירד מ־9.3 ל־4.6 שניות, והסוכן מהיר פי 2 ברוב השאלות. p95 נשאר 13.5 שניות, בתוך התקציב. hybrid לא מסומנת Pareto רק מפני ש־cascade זולה ממנה באותה איכות, אבל cascade חורגת מתקציב הזמן.

לפני פרודקשן עם Claude אמיתי היינו בודקות:
- **שה־cache באמת עובד:** בכל trace ב־Langfuse צריך לראות `cache_read_input_tokens > 0` כבר בקריאה הראשונה של כל ריצה, אחרי הריצה הראשונה. ב־Claude אמיתי המינימום ל־caching תלוי במודל, ול־Haiku הוא יכול להיות גבוה מ־512 tokens. אם ה־prefix קצר מהמינימום, אין cache, ואין גם שגיאה.
- **שהבדיקות ב־cascade תופסות את הטעויות של Haiku האמיתי:** הן נבנו על דפוסי הטעות של המודל המדומה. Haiku אמיתי עלול לטעות אחרת, למשל לכתוב מחיר ישן בלי לצטט את המחירון הישן. בדיקה 3 לא תתפוס את זה. היינו מריצות את כל המשימות עם `--trials 1`, וקוראות כל ריצה ש**לא** הועברה ונכשלה.
- **את אחוז ה־escalation וה־p95 בתנועה אמיתית:** שאלות אמיתיות לא מחולקות כמו ה־dataset. אם יותר מכ־30% מהשאלות יועברו, hybrid כבר לא זולה מ־routed. היינו מגדירות התראה על `escalated` ועל p95 ב־Langfuse.
- **דאטהסט רחב יותר:** 30 משימות הן מעט. משימה אחת שנופלת מזיזה את ה־pass rate ב־3 נקודות, בדיוק בגודל הסף. היינו מוסיפות שאלות אמיתיות מה־traces בפרודקשן.
- **העלאה הדרגתית:** קודם לאחוז קטן מהתנועה, ולהשוות עלות, זמן ו־scores מול baseline לפני שמעבירים הכול.

**קישור להשוואת ה־experiments ב־Langfuse** (baseline מול cached, routed, cascade, hybrid ו־haiku):
https://cloud.langfuse.com/project/cmx58mwa000zead0ek8cq5ysc/experiments/results?baseline=8c9e01d2f83b21c1&c=ab78fda632c23563&c=3dc24bcc8bc426ae&c=6563b6abbb003dd7&c=597815779b931359&c=59afea97c00b418a

| תצורה | experiment ב־Langfuse |
|---|---|
| baseline | https://cloud.langfuse.com/project/cmx58mwa000zead0ek8cq5ysc/experiments/results?baseline=8c9e01d2f83b21c1 |
| cached-before-fix | https://cloud.langfuse.com/project/cmx58mwa000zead0ek8cq5ysc/experiments/results?baseline=1625164f0e40d558 |
| cached | https://cloud.langfuse.com/project/cmx58mwa000zead0ek8cq5ysc/experiments/results?baseline=ab78fda632c23563 |
| haiku | https://cloud.langfuse.com/project/cmx58mwa000zead0ek8cq5ysc/experiments/results?baseline=59afea97c00b418a |
| opus | https://cloud.langfuse.com/project/cmx58mwa000zead0ek8cq5ysc/experiments/results?baseline=d23002617d8b6a8f |
| routed | https://cloud.langfuse.com/project/cmx58mwa000zead0ek8cq5ysc/experiments/results?baseline=3dc24bcc8bc426ae |
| cascade | https://cloud.langfuse.com/project/cmx58mwa000zead0ek8cq5ysc/experiments/results?baseline=6563b6abbb003dd7 |
| hybrid | https://cloud.langfuse.com/project/cmx58mwa000zead0ek8cq5ysc/experiments/results?baseline=597815779b931359 |

## חלק 5 (אתגר): שער תקציב

**מה מימשנו ב־`check` (`gate.py`):** הפונקציה עוברת על כל כלל ב־`perf` שב־`thresholds.json` (`cost_per_task`, `latency_p95`) ומשווה אותו ל־`summary["perf"]`. ערך חסר הוא כישלון (fail closed: חוסר במדידה אינו הצלחה). גם כלל בלי `max` הוא כישלון, וכך גם ערך מעל `max`. השורות האלה נכנסות גם לטבלה ב־`gate-summary.md` ובתגובה ב־PR.

תוצאות השער (מקומית, `python gate.py --config <name>`):

| תצורה | תוצאה | מה חסם |
|---|---|---|
| baseline | ❌ | `cost_per_task: 0.01629 > 0.008` |
| cascade | ❌ | `latency_p95: 17.02 > 15`. גם הכלל השני, הזמן, עובד |
| haiku | ❌ | `must_not_say: 0.900 < 0.95; vital_covered: 0.806 < 0.85; task_pass_rate: 0.733 < 0.9; baseline: passed in hybrid (approved), fail now: y01, t01, m05, m06, m07, m10` |
| routed | ✅ | |
| **hybrid** | ✅ | `--approve`: 28 מתוך 30 משימות עברו, נשמרו ב־`baseline.json` |

- **הפלט של `gate.py --config baseline`, השורה שחסמה:** `GATE FAILED: cost_per_task: 0.01629 > 0.008`
ה־PR־ים נפתחו בריפו משיעור 4, `rivky9523/research-evals`. ענף הבסיס הוא `lesson-5`: קוד שיעור 5, עם `ACTIVE = "baseline"` ועם `baseline.json` של hybrid. `main` נשאר ההגשה של שיעור 4. ה־workflow `research-agent-gate` רץ על כל PR דרך `langfuse/experiment-action`, והתוצאות ב־CI זהות לתוצאות המקומיות.

- **PR שעבר (`ACTIVE = "hybrid"`):** https://github.com/rivky9523/research-evals/pull/3
  הסטטוס ✅ Pass (`gate-hybrid`). task_pass_rate 0.933, vital_covered 0.875, must_not_say 0.989, cost_usd 0.005, on_haiku 0.678, escalated 0.089. [הריצה ב־GitHub Actions](https://github.com/rivky9523/research-evals/actions/runs/51446122393)
- **PR שנחסם (`ACTIVE = "haiku"`):** https://github.com/rivky9523/research-evals/pull/4
  הסטטוס ❌ Regression (`gate-haiku`). [הריצה ב־GitHub Actions](https://github.com/rivky9523/research-evals/actions/runs/51446134673)
  **איזה כלל חסם?** איכות ורגרסיה, לא תקציב. haiku זולה ומהירה (cost_usd 0.001, latency 4.4 שניות) ועוברת את כלל התקציב, אבל נחסמת:
  `RegressionError: must_not_say: 0.900 < 0.95; vital_covered: 0.806 < 0.85; task_pass_rate: 0.733 < 0.9; baseline: passed in hybrid (approved), fail now: y01, t01, m05, m06, m07, m10`
  המסקנה: השער חוסם בשני הכיוונים. baseline יקרה מדי (חלק התקציב), ו־haiku זולה אבל גרועה מדי (חלק האיכות והרגרסיה). רק תצורה שעומדת בשניהם עוברת.

## צילומי מסך (`screenshots/`)

| קובץ | מה רואים |
|---|---|
| `compare-configs-decision.png` | הפלט המלא של `compare_configs.py ... hybrid --max-p95 15`: הטבלה, הקטגוריות וההחלטה (חלק 4) |
| `gate-baseline-blocked.png` | `gate.py --config baseline`: השער נחסם על `cost_per_task 0.01629 > 0.008` (חלק 5) |
| `gate-cascade-blocked.png` | `gate.py --config cascade`: השער נחסם על `latency_p95 17.02 > 15`, כלל הזמן |
| `gate-hybrid-passed.png` | `gate.py --config hybrid`: השער עובר |
| `passed-pr-comment.png` | התגובה של השער ב־PR #3 (hybrid): ✅ Pass, עם כל הציונים |
| `blocked-pr-comment.png` | התגובה של השער ב־PR #4 (haiku): ❌ Regression, עם שורת ה־RegressionError |
| `passed-pr-checks.png`, `blocked-pr-checks.png` | לשונית Checks של שני ה־PR־ים: ה־job `gate` הצליח ב־#3 ונכשל ב־#4 |

צילומי הטרמינל הם הפלט של ההרצה המקומית, כפי שהוא. צילומי ה־PR־ים נלקחו מהדפים הציבוריים ב־GitHub.
