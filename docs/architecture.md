# How CareRoute fits together

This page describes `src/backend/careroute/search.py`, `param2.py` and `scripts/build_vectors.py` as released.

CareRoute has two halves. The first runs once, before anyone searches: it turns the checked records into vectors. The second runs on every search.

```mermaid
flowchart TD
    subgraph once["Before release, run once"]
        L["Record files in data/records/<br/>(checked against official pages)"] --> B["scripts/build_records.py<br/>checks every field and link"]
        B --> R["data/records.json"]
        R --> V["scripts/build_vectors.py"]
        V -- "English record text" --> P1["Param 2 Embedding<br/>embed_documents()"]
        P1 -- "one vector per record" --> N["data/vectors.npz"]
        ND["data/needs.json<br/>one English description per need"] --> V
        V -- "English need descriptions" --> P1
        C["evaluation/calibrate.py<br/>calibration questions"] --> T["data/threshold.json<br/>the cutoff"]
    end

    subgraph each["On every search"]
        Q["Question in any of the 22 official languages of India or English"] --> X["Remove phone, Aadhaar<br/>and email patterns"]
        X -- "the question, and each sentence" --> P2["Param 2 Embedding<br/>embed_question(), one request"]
        P2 -- "one vector per text" --> S["Keep India-wide records, plus the chosen<br/>state's, score by dot product"]
        N --> S
        T --> S
        S --> M["Pick the main need:<br/>the need description<br/>closest to the question"]
        M --> RT["Fill four stops:<br/>pay, go, carry, call"]
        RT --> U["Web page shows the route<br/>and the closest matches"]
    end
```

## The parts

| Part | File | What it does |
|---|---|---|
| Model adapter | `src/backend/careroute/param2.py` | The only file that talks to the model. `embed_documents()` sends record and need text. `embed_question()` sends each search. |
| Settings | `src/backend/careroute/config.py` | The only code that reads `.env`. |
| Records | `src/backend/careroute/records.py` | Loads the records and builds the English text that gets embedded. |
| Search | `src/backend/careroute/search.py` | Filters by state and district, ranks by score, applies the cutoff, picks the main need and builds the route. |
| Web API | `src/backend/careroute/api.py` | FastAPI app on port 8010. Also serves the built web page. |
| Web page | `src/frontend/` | The name board, the question box, the route line, the record list and the About page. Interface text for each language is in `src/frontend/src/i18n/<code>.json`. |
| Language files | `data/lang/<code>.json` | Record text, need names and state names in each language other than English, Telugu and Hindi, which live in the record files. |
| Page language | `src/frontend/src/i18n.tsx` | Opens in the browser's language and switches to the language someone types in, using ordinary character and word patterns (`guessLang`). This is not a model. |
| Language check | `scripts/check_languages.py` | Compares every language with the English for missing text, changed numbers and wrong scripts. |
| Demo copy | `scripts/build_demo.py` | Builds `demo/`, a static copy that shows saved real results for the example questions without a key. |
| Evaluation | `evaluation/` | The test questions, the cutoff calibration, the keyword baselines and the results. |

## How a route is built

1. The question goes to Param 2 Embedding with the instruction `Retrieve text based on user query.` If it has more than one sentence, each sentence goes too, up to six, in the same request. Each comes back as one vector. In a long question, the sentence that names the illness can be drowned out by the ones about money and travel, so each sentence gets its own vector.
2. CareRoute keeps the records that apply across India. With All of India, the default, that is all it keeps. If a state is chosen, it also keeps that state's records. If a district is chosen (only Andhra Pradesh has districts), records tied to other districts are dropped.
3. The whole question is compared with every record, and the question and each sentence with a short English description of every need, by dot product. For each need, the closest sentence counts. Both vectors are normalised, so each comparison runs from -1 to 1. A record's score is `(record match + 0.7 x need match) / 1.7`, where the need match is the best one among the record's needs. This stops a question like "My mother needs dialysis" from pulling up childbirth schemes because of the word "mother". The 0.7 was chosen on practice questions that are kept out of the test. Records tagged with the main need (step 5) then get 0.05 added, so they come before general funds. The 0.05 was also chosen on the practice questions.
4. If the best score is below the cutoff, CareRoute says there is no close match and shows the three nearest records, marked as not close.
5. Otherwise the need whose description is closest to the question becomes the route's need. If that need is a general one, such as hospital bills, and a named illness is within 0.12 of it, the illness wins.
6. Each stop gets up to two records tagged with that need, in score order. Dialysis and kidney count as the same need here. If a stop is still empty, CareRoute fills it from the records already on the route that link to it, for example the documents a scheme asks for or its helpline. These are marked as linked. If no one to call has been found, it uses the best general helpline. Otherwise the stop stays empty. It never fills a stop with something unrelated.

## What is stored

- Questions are never written to disk or to logs.
- Feedback goes to `var/feedback.jsonl`: the time, the record id, yes or no, and the reason chosen. No question text and no IP address.
- Each visitor is limited to 30 searches a minute, counted in memory.
