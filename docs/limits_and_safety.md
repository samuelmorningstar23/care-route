# Limits and safety

CareRoute is an information retrieval prototype. It does not confirm eligibility, coverage, hospital availability or treatment costs. Verify with the scheme authority/hospital.

Emergency? Call 108.

## What CareRoute does not do

- It does not say that anyone qualifies, is eligible or is guaranteed anything. It shows who a source says a scheme is meant for.
- It gives no medical advice, no diagnosis and no triage.
- It does not rank hospitals or call any hospital the best.
- It does not know which hospitals have beds, staff or machines today, or what treatment will cost.
- It does not write answers. It finds records that people checked against official pages.

## Limits of this pilot

- Every state and union territory can be chosen. All of India is the default. There are 127 records: 28 that apply across India, 26 for Andhra Pradesh and one to three for each of 31 other states and union territories. Coverage is far from complete.
- Chandigarh, Goa, Ladakh and Manipur have no records of their own, because no official page could be confirmed. They show only the India-wide records.
- Several India-wide records were confirmed on one state's official page, because national pages refused automated reading. Details may differ in other states.
- Some state pages are old. Check the date on the source before relying on it.
- The records were checked on 17 December 2026. Scheme rules, hospital lists and phone numbers change after that.
- AI coding tools (Claude) helped write the code, draft the records and draft the translations before release. None of them runs in the product. A person has not checked most of the translations. Each record says so.
- A state's records are in its own language, Hindi and English only. In any other language the card shows Hindi or English and says so.
- Only the English text of each record is searched. A question in any other language has to match across languages. The main test has 52 questions. Most are in English, Telugu and Hindi. Nine other languages have one question each, so results for those languages mean little.
- The "no close match" cutoff rests on 28 calibration questions. The test has only 8 questions that should be turned away. The numbers can move a lot with more questions.
- The score is a similarity between two texts. It is not a probability and says nothing about how good a scheme is.
- Questions typed in English letters (an Indian language written in Roman script) may be harder to match.
- There is no voice input.
- If the model cannot be reached, search stops. Only the saved example questions can still be answered, labelled as recorded results with their time.

## How CareRoute handles personal details

- The question box asks people not to type names, phone numbers, Aadhaar numbers or medical report details.
- Before a question goes to the model, anything that looks like a phone number, an Aadhaar number or an email address is removed with ordinary pattern matching. The page then says that a number was removed before searching.
- Questions are never written to disk or to logs. The last few hundred questions are kept in memory so a repeated question does not call the model again. They are gone when the server stops.
- Feedback stores the time, the record id, yes or no, and a reason. It stores no question text and no IP address.
- Each visitor can run up to 30 searches a minute.

## How the model is kept honest

- Param 2 Embedding is the only model in the product. See [model_calls.md](model_calls.md).
- If the model cannot be reached, the app says so. It never switches to another model and never makes up scores.
- Test fixtures live only under `tests/` and are labelled as fixtures.
- The API key stays in `.env`, which is read only by `careroute/config.py`. It never appears in the web page, logs or screenshots.

## What a person should check before relying on a route

1. Open the official link on the card and read the current rules.
2. Call the helpline or the hospital desk and ask if the hospital is in the scheme's network.
3. Ask which documents they want. The list on the card is what the source page named.
4. Check the date on the card. If it is old, the details may have changed.

## General health questions

Passages from official documents are general information, not advice about a person. They stay in the language of the page, mostly English, because no translation model runs in CareRoute. If someone writes about ending their life, the Tele-MANAS helpline (14416) is always shown first. That rule is plain word matching and will miss some ways of saying it.
