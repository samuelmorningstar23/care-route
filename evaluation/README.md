# How CareRoute is tested

## The questions came first

`queries.csv` (40 test questions) and `calibration.csv` (18 calibration questions) were written at 19:35 IST on 17 Dec 2026. At that time `data/records.json`, `data/vectors.npz` and the search code did not exist yet, so no system output had been seen. Expected ids come from the planned record list, not from search results.

- Test set: 9 English, 9 Telugu, 9 Hindi, 5 in Roman letters (3 Telugu, 2 Hindi), 8 out of scope.
- Out-of-scope questions (medical advice, a farming scheme, a housing scheme, a train booking, a hospital in Telangana, nonsense, a bill payment) have no expected ids. The right answer is to turn them away.
- `expected_relevant_ids` lists every planned record a careful person would accept, separated by semicolons.
- Calibration questions are only used to pick the cutoff. No calibration question repeats or rewords a test question.
- State filter is `AP` for every question.

## Steps

```
.venv/bin/python evaluation/calibrate.py        # writes data/threshold.json from calibration.csv only
.venv/bin/python evaluation/run_eval.py         # needs the live model; writes results.csv, results.json, evaluation.md
.venv/bin/python scripts/fill_results.py        # copies tables from results.json into README.md and docs
.venv/bin/python -m pytest tests/evaluation -q  # checks the metric formulas
```

`run_eval.py` uses the same `careroute.search.search()` as the app. It stops with an error if the live model does not answer a question. Recorded answers are never scored.

If a planned record was dropped (not in `data/records.json`), its id is removed from scoring and the change is printed and written to `evaluation.md`.

## What the numbers mean

- Top-1 relevance: the first record shown is one of the expected ids.
- Hit rate at 3: at least one expected id is in the first three.
- Recall at 5: share of the expected ids found in the first five, averaged over questions.
- Out of scope turned away: the search said "no match" for an out-of-scope question.
- In scope wrongly turned away: the search said "no match" for a question that has expected ids.

Relevance numbers count what a person sees. A question that was turned away scores zero for relevance. A second view, "ranking only", scores the ranked list even when the cutoff turned the question away (the app shows these as nearest matches).

Keyword baselines (`keyword_baseline.py`) use plain BM25 on the same questions with the same state filter. One indexes English record text only. One indexes English, Telugu and Hindi text. Their cutoffs are picked from `calibration.csv` with the same rule.

## Limits

40 test questions is a small set. One question moves a language score by about 11 points. The same person wrote the questions and the expected ids.

## Changes by a reviewer, 19:40 to 19:49 IST

These were made before any search result existed. `data/threshold.json`, `results.csv` and `results.json` did not exist, and nobody had run `calibrate.py` or `run_eval.py` against the live model.

The demo question, the eight questions in `data/examples.json` and everything in `evaluation/practice.csv` were used to choose the scoring settings. So none of them, or a close copy, may be a test or calibration question. The demo question was q01, word for word. Several other questions said the same thing as a practice question, sometimes in another language. They were replaced with new questions on other needs or other asks:

| id | why it was replaced | new question is about |
|---|---|---|
| q01 | the demo question, word for word | who pays for each dialysis session |
| q02 | same as practice "father had a heart attack, doctor says stent" | a government heart doctor near Vijayawada |
| q03 | same as practice "grandfather sugar and bp tablets are costly" | a generic medicine shop in Eluru |
| q05 | same opening as practice "my wife is 7 months pregnant" | cash for a first baby |
| q06 | same as example ex5 (TB, help with food) | a TB phone line |
| q09 | same as example ex7 (child cannot hear, operation) | a free hernia operation |
| q15 | Telugu copy of example ex8 (cataract operation) | a health card for a 75 year old |
| q16 | Telugu copy of practice "baby born with hole in heart" | where to sign up as an organ donor |
| q23 | almost the same as the Hindi practice question on worry and no sleep | a husband who cannot stop drinking |
| q24 | Hindi copy of practice "need kidney donor for my brother" | pension after a kidney transplant |
| q30 | Hindi copy of practice "I am HIV positive where do I get tablets" | OPD token at AIIMS Mangalagiri |
| q33 | same kind as practice "Which tablet should I take for fever?" | mixing ibuprofen with BP tablets (out of scope) |
| q35 | same as practice "घर बनाने के लिए पैसा कैसे मिलेगा" | gas cylinder subsidy (out of scope) |
| q36 | same as practice "Book a train ticket from Vijayawada to Chennai" | class 10 exam result (out of scope) |
| q40 | Telugu copy of the practice fever tablet question | asks if stomach pain is an ulcer (out of scope) |
| c12 | same as practice "నా పాన్ కార్డు పోయింది" (PAN card) | voter ID address change (out of scope) |

The split is still 9 English, 9 Telugu, 9 Hindi, 5 in Roman letters and 8 out of scope, with 18 calibration questions.

Kept after a check, because the question asks for something different from the nearest practice question: q07 (practice asks about a depressed brother, q07 is about someone talking of ending his life and asks for a number), q11 (practice asks where to go for cancer, q11 asks whether Aarogyasri pays), q13, q14, q18, q19, q21, q22, q25, q34. A stricter reader may count q07 and q11 as close. If so, report them as not held out.

Expected ids:

- q11: added `in-pmnrf`. It is tagged for cancer and q19, the Hindi cancer cost question, already lists it.
- Ids that are not in `data/records/*.json` at 19:41 were kept in the CSV as planned: ap-dialysis-centres, ap-palasa-kidney, ap-cm-relief-fund, in-amrit, in-ncd-clinics, ap-mental-visakhapatnam, in-road-accident, ap-eye-visakhapatnam, ap-children-heart-tirupati, in-esanjeevani, ap-mobile-clinic, in-udid, in-sickle-cell, ap-ggh-nellore, ap-ggh-ongole. Data lanes were still writing. `run_eval.py` removes any id missing from `data/records.json` at run time and lists each removal in evaluation.md under "Scoring changes". If q17 and q27 lose all their ids they drop out of the relevance numbers. They stay in the question count.

Test fix: the old word-overlap check split text with Python's `\w`, which stops at Telugu and Hindi vowel signs. Every Telugu and Hindi word was cut into pieces, so the check said little for those languages. It now splits on spaces and punctuation. A new test checks that no test or calibration question copies the demo question, `data/examples.json` or `evaluation/practice.csv`, and that word overlap with each of them is below 0.5.

## All of India (added 20:02 IST)

- `queries.csv` now has 52 questions. q41 to q52 are one question per state (TN, KA, KL, TS, MH, GJ, WB, OD, PB, AS, RJ, UP) in that state's own language, written at 19:57 IST before any output. Each expects `<code>-cover`, plus `in-pmjay` except West Bengal, which does not run PM-JAY.
- `calibration.csv` now has 28 questions. c19 to c28 are in Tamil, Bengali, Marathi, Gujarati, Urdu, Kannada, Malayalam, Punjabi, Odia and Assamese, five in scope and five off-topic, asked for All of India.
- A script gets its own cutoff only with at least 4 in-scope and 4 off-topic calibration questions. Every other script uses the default.
- `run_eval.py` also runs every `languages/<code>.csv` (state IN). A missing or broken file is listed by name in the output, `results.json` and `evaluation.md`. Bad lines are listed and left out; good lines still run. `in_scope` and `out_of_scope` are read as `in` and `out`.
- Searches run 8 at a time with 2 retries. Results keep the original order. Each group is saved to `runs/<group>.json` as soon as it finishes. A question with no live answer is listed and left out of every score, for CareRoute and keyword search alike.
- Quick check without touching the real results: `.venv/bin/python evaluation/run_eval.py --limit 1 --out /some/scratch/folder`
- Full run, lead only: `.venv/bin/python evaluation/calibrate.py && .venv/bin/python evaluation/run_eval.py && .venv/bin/python scripts/fill_results.py`

### Not held out (added 20:06 IST by a reviewer)

`not_held_out.csv` lists test questions that closely paraphrase a question in `practice.csv` or `data/examples.json`, often as a translation. `pattern` is matched against the query id (`*/*-2` is question 2 of every language file). `run_eval.py` leaves these questions, and exact copies, out of every score for all three systems and lists them under "Not held out" in `evaluation.md`. At 20:05 IST every language file followed the same six-question plan, and questions 1, 2, 4 and 5 restate practice or example questions (dialysis with no money, delivery costs, TB medicine and food, free cataract operation), as does q41 (ex-3). Language agents should replace them; when a replacement lands, delete the matching line here.
