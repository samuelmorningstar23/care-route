# CareRoute

**Ask about a health need in any of 22 Indian languages or English. Get a route: who can pay, where to go, what to carry, who to call.**

![CareRoute home page: the question on a yellow station name board in several scripts](docs/screenshots/home.png)

A family in Tamil Nadu types: *அப்பாவுக்கு இதய அறுவை சிகிச்சை செய்ய வேண்டும், பணம் இல்லை. எந்தத் திட்டம் உதவும்?* ("Father needs a heart operation and we have no money. Which scheme will help?")

The page turns to Tamil and lays out four stops: the schemes that may pay, where to look for a hospital, the papers to carry, and the number to call. Every stop links to the official page it came from and shows the date we checked it.

![The answer in Tamil, as a route with four stops](docs/screenshots/results.png)

## Why it is needed

Knowing a scheme's name is not the same as knowing what to do with it. In a study of 802 households near Patna, 78.9% of eligible participants had heard of PM-JAY and 1.3% had used it ([Prasad and others, Cureus 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC10081073/)). The paper does not say how many needed hospital care, so the gap is not all unmet need. But the next questions are the same for every family: who pays, where do we go, what do we bring, who do we call. And the official answer is often written in a language they did not ask in.

CareRoute is for patients and the people who look after them, and for those who help them: ASHA workers, hospital help desks, a relative in another town. [myScheme](https://www.myscheme.gov.in/) lists far more schemes than we do. CareRoute covers health only and goes one step further than a list.

## What is in it

- **127 checked records** from 62 official sites: 28 that apply across India, and records of 32 states and union territories. Andhra Pradesh, where we started, has the most detail. Chandigarh, Goa, Ladakh and Manipur have none yet, because we could not confirm an official page for them today. The app says so.
- **The same rule as a railway station board.** The page itself is in all 22 languages and English. India-wide records are written in 17 Indian languages and English, and a state's records in its own language, Hindi and English.
- **Passages from official documents.** For general questions such as "fever and body pain, is it dengue?" or "can a hospital refuse my medical records?", CareRoute finds the closest passages in official health pages and hospital documents and shows them word for word, with the source. It does not write answers. Passages that mention medicine doses are left out.
- **Held back on purpose.** For Bodo, Dogri, Kashmiri, Manipuri and Santali, our own second check rated the drafted record text too weak to put in front of a family. Those records appear in Hindi, with a note and a button for English, until a speaker has corrected them.
- **A page that follows you.** It opens in your browser's language and turns to the language you type in.
- Filters by stop, type, need and district, a page for every record, a packing list you can tick, printing on plain A4, sharing to WhatsApp, and a yes or no button on every record.

## Run it

You need Python 3.12 and Node.js 20 or newer.

```bash
./scripts/set_key.sh     # asks for your Param 2 API address and key, saves them to .env
./run.sh                 # installs everything, builds the page, starts http://localhost:8010
```

To use the open weights on your own machine instead, copy `.env.example` to `.env`, set `PARAM2_MODE=local`, accept the terms on the [model page](https://huggingface.co/bharatgenai/Param2-Embedding-1.4B), add your `HF_TOKEN` and run `./run.sh`. We tested the hosted API. We have not been able to test local mode.

No key? `demo/` is a static copy of the site that shows saved real results for the eight example questions. Run `python3 -m http.server -d demo 8020` and open http://localhost:8020.

If the model cannot be reached, CareRoute says so. It never switches to another model.

## Every model call

CareRoute uses one model, Param 2 Embedding. Every call goes through [`src/backend/careroute/param2.py`](src/backend/careroute/param2.py).

| Where | When | What goes in | What comes out | Instruction |
|---|---|---|---|---|
| `scripts/build_vectors.py` | Once, when records change | The English text of each record | One vector per record, saved in `data/vectors.npz` | None |
| `scripts/build_vectors.py` | Once, when needs change | One English sentence describing each of 20 health needs | One vector per need, saved in the same file | None |
| `scripts/build_documents.py` | Once, when documents change | Passages of about a hundred words from official pages | One vector per passage, saved in `data/doc_vectors.npz` | None |
| `careroute/search.py`, `search()` | Each search, unless the same question is still in memory | The question, plus each of its sentences if it has several, in one request. Phone numbers, Aadhaar numbers and emails are taken out first | One vector per text. Not saved to disk | `Retrieve text based on user query.` |
| `evaluation/calibrate.py`, `evaluation/run_eval.py`, `evaluation/run_documents.py`, `scripts/record_examples.py` | When we test, or save the example results | Test and example questions, through the same `search()` | Scores and results | Same as above |

Nothing else calls a model: no chatbot, no translation service, no speech, no reranker. The page guesses the language you type with ordinary character and word patterns.

## How search works

1. Keep the records that apply across India, plus those of the chosen state.
2. Score each record by how close it is to the question, and by how close the question is to the record's health need (dialysis, heart, childbirth and so on).
3. Pick the main need. A named illness wins over a general worry such as "hospital bills" when the two are close.
4. If nothing is close enough, say so and show the nearest records as "not close".
5. Build the route from records tagged with that need. Fill an empty stop only from links we checked by hand or by script, such as a scheme's own helpline.

6. Show up to three passages from official documents, using the same question vector. No second model call.

One rule ignores scores: if someone writes about ending their life, the Tele-MANAS helpline comes first. That is plain word matching.

Step 2 exists because of a mistake we caught. With records alone, "My mother needs dialysis" found childbirth schemes, because of the word "mother".

## Results

<!-- results:start -->
Run on 2026-12-17 20:27 IST with param2-embedding: 190 questions, 190 answered by the live model.

**Main test** (41 health questions and 8 off-topic ones, none used while building), against ordinary keyword search:

| | CareRoute (Param 2) | BM25, English text | BM25, every language in the records |
|---|---|---|---|
| Right record first | 88% | 17% | 56% |
| Right record in the first three | 90% | 24% | 71% |
| Share of all right records in the first five | 69% | 18% | 52% |
| Off-topic questions turned away | 88% | 88% | 38% |
| Health questions wrongly turned away | 7% | 73% | 10% |

Main test by language, where there were at least five questions:

| | English | Telugu | Hindi | Typed in English letters |
|---|---|---|---|---|
| Right record first | 8 of 9 | 9 of 9 | 7 of 10 | 4 of 5 |
| Right record in the first three | 9 of 9 | 9 of 9 | 7 of 10 | 4 of 5 |
| Health questions wrongly turned away | 0 of 9 | 0 of 9 | 3 of 10 | 0 of 5 |

**Every language**, asked for all of India:

| Language | Right record first | In the first three | Off-topic question turned away | Kept fully separate: right record first |
|---|---|---|---|---|
| Assamese | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Bengali | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Bodo | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Dogri | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| English | 4 of 5 | 4 of 5 | 1 of 1 | 1 of 1 |
| Gujarati | 4 of 5 | 4 of 5 | 1 of 1 | 1 of 1 |
| Hindi | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Kannada | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Kashmiri | 2 of 5 | 2 of 5 | 1 of 1 | 1 of 1 |
| Konkani | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Maithili | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Malayalam | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Manipuri | 0 of 5 | 0 of 5 | 1 of 1 | 0 of 1 |
| Marathi | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Nepali | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Odia | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Punjabi | 4 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Sanskrit | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Santali | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Sindhi | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Tamil | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| Telugu | 4 of 5 | 4 of 5 | 1 of 1 | 1 of 1 |
| Urdu | 5 of 5 | 5 of 5 | 1 of 1 | 1 of 1 |
| **All** | **103 of 115** | **104 of 115** | **23 of 23** | **22 of 23** |

Each language got the same five situations (dialysis, childbirth costs, an operation at 72, TB, cataract) and one off-topic question (crop insurance), worded freshly in that language. Four of the five situations resemble questions we used while building, so the first columns show that the language works, not accuracy on unseen needs. The last column counts only the question kept fully separate.

Half the questions were answered within 1.8 seconds, with eight running at once. The 7 failures are listed one by one in [`evaluation/evaluation.md`](evaluation/evaluation.md).
<!-- results:end -->

<!-- documents:start -->
**Official documents** (823 passages from 88 pages): of 12 general health and hospital questions in six languages, the right passage came first for 12. Of 8 unrelated questions, 8 were turned away. A small test: see [`evaluation/documents.json`](evaluation/documents.json).
<!-- documents:end -->

The questions were written before any results were seen. Questions that came too close to the ones we used while building are left out of the scores and listed in [`evaluation/not_held_out.csv`](evaluation/not_held_out.csv). Every answer, failure and setting is in [`evaluation/`](evaluation/).

## Languages tested

<!-- languages:start -->
All 22 and English. Each was tested end to end on the live model with the same six questions. In 21 of 23 languages the right record came first for at least four of the five health questions (Assamese, Bengali, Bodo, Dogri, English, Gujarati, Hindi, Kannada, Konkani, Maithili, Malayalam, Marathi, Nepali, Odia, Punjabi, Sanskrit, Santali, Sindhi, Tamil, Telugu, Urdu). Still weak: Kashmiri (2 of 5), Manipuri (0 of 5).
<!-- languages:end -->

## Where the data comes from

Every fact comes from an official page opened on 17 December 2026: central ministries and programmes, state health departments and schemes, district sites and hospitals' own sites. No news sites, no blogs, no insurance sellers. [`data/source_log/`](data/source_log/) lists each page with the phrase that supports the record, and the records we dropped because we could not confirm them.

AI coding tools (Claude) helped write the code, draft the records from those pages and draft the translations, all before release. Other agents then reopened every source and compared every language with the English. [`scripts/check_languages.py`](scripts/check_languages.py) checks that no number or phone number changed. **A person has not checked most of the translations, and the app says so on each record.**

## Limits

- CareRoute is an information retrieval prototype. It does not confirm eligibility, coverage, hospital availability or treatment costs. Verify with the scheme authority/hospital.
- It gives no medical advice. In an emergency, call 108.
- Several India-wide records were confirmed on one state's official page, because the national page refused automated reading. Each record names its source.
- Only the English text is searched, so every other language relies on the model matching across languages. The results above show how well that works.
- Rules, amounts and phone numbers change. Each record shows the date we checked it.

More: [architecture](docs/architecture.md), [model calls](docs/model_calls.md), [data and sources](docs/data_and_sources.md), [limits and safety](docs/limits_and_safety.md), [two-minute walk-through](docs/demo_script.md), [slides](extra/careroute_slides.pptx).

## Credits

- **Model:** [Param 2 Embedding](https://huggingface.co/bharatgenai/Param2-Embedding-1.4B) by BharatGen, Apache License 2.0.
- **Fonts:** Anek in ten scripts by Ek Type, Noto Nastaliq Urdu, Noto Sans Meetei Mayek and Noto Sans Ol Chiki. All SIL Open Font License 1.1, shipped with the app through Fontsource.
- **Libraries:** FastAPI, Starlette, Uvicorn, Pydantic, HTTPX, NumPy, python-dotenv, pypdf, pytest, React, React Router, Vite, TypeScript, playwright-core (tests only), python-pptx (slides only), and PyTorch, Transformers and safetensors in local mode. Each keeps its own open-source licence.
- **Study:** Prasad and others, Cureus 2023.
