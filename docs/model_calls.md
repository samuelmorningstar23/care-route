# Every call CareRoute makes to a model

CareRoute uses one model: Param 2 Embedding by BharatGen (`bharatgenai/Param2-Embedding-1.4B`, Apache License 2.0). It turns a piece of text into a list of numbers, a vector, so two texts can be compared. It does not write text.

Every call goes through `src/backend/careroute/param2.py`. That file has the functions that send text to the model:

- `embed_documents(texts)` sends record text with no instruction. It returns one normalised vector per text.
- `embed_question(parts)` sends the question, and each of its sentences when there is more than one, in one request with the instruction `Retrieve text based on user query.` It returns one normalised vector per text. Search uses this one.
- `embed_query(text)` sends one question with the same instruction. Search does not use it.

A third function, `describe()`, reports the model name, the mode, the vector size and the instruction. It sends nothing to the model and never returns the key.

## The calls

| Where in the code | When it runs | What goes in | What comes out | Instruction sent |
|---|---|---|---|---|
| `scripts/build_vectors.py` calls `param2.embed_documents()` | Once, when the records change | The English text of each record (title, summary, what it gives, who it is meant for, tags), 16 at a time | One vector per record, saved in `data/vectors.npz` | None. Documents are sent without an instruction. |
| `scripts/build_vectors.py` calls `param2.embed_documents()` a second time | Once, when the records or the needs change | One English description of each need in `data/needs.json` (the first one), except `any` | One vector per need, saved in `data/vectors.npz` and used to weigh each record by its need | None |
| `careroute/search.py: search()` calls `param2.embed_question()` | Every time someone presses "Find the route". If the same question was asked recently, the vectors held in memory are reused and no call is made. They are never written to disk. | The question, after anything that looks like a phone number, Aadhaar number or email address is removed. If it has more than one sentence, each sentence goes too (up to six), all in one request. | One vector per text. The whole question is compared with every record. The question and each sentence are compared with every need, and the closest one counts. | `Retrieve text based on user query.` |
| `evaluation/calibrate.py` | When the cutoff is set | The calibration questions | Scores, used to write `data/threshold.json` | Same as above, through the app's own `search()` |
| `evaluation/run_eval.py` | When the test is run | The test questions | Scores and ranks, written to `evaluation/results.json` | Same as above, through the app's own `search()` |
| `scripts/record_examples.py` | Once, to save the example questions | The example questions shown on the home page, in several languages | Real responses, saved in `data/recorded_examples.json` | Same as above, through the app's own `search()` |

Nothing else in CareRoute calls a model. There is no chatbot, no translation service, no speech recognition, no OCR and no reranker. The browser's own speech input is not used. The Param 2 server's `/v1/rerank` and `/v1/score` routes are not called.

A search of the code shows: `embed_documents()` is called only in `scripts/build_vectors.py`, and `embed_question()` only in `careroute/search.py`. `evaluation/calibrate.py` and `evaluation/run_eval.py` reach the model through `evaluation/live.py`, which calls the app's own `search()`. `scripts/record_examples.py` calls `search()` too. The only place that loads model weights is `param2.py`, in local mode. No file mentions `rerank` or `/v1/score`. The web page code has no speech input, translation or font calls to Google. The page picks its language with ordinary character and word patterns in `src/frontend/src/i18n.tsx`, not with a model.

## The text that gets embedded

For each record, only the English text is sent:

```
{title}. {summary} {what it gives}. {who it is meant for}. Tags: {service tags}
```

Questions in every other language are compared with this English text. When a Tamil or Telugu question finds the right record, the match crosses languages. No translation step runs in between.

## The two modes

**`PARAM2_MODE=api`** sends a request to BharatGen's hosted server:

```
POST {BHARATGEN_API_BASE}/v1/embeddings
{"model": "...", "input": ["..."], "instruction": "Retrieve text based on user query."}
```

The address, key and model name live in `.env` and are never written in this repository. Questions carry the instruction. Record text carries none. A `model` field is added only if `PARAM2_MODEL` is set. The key goes in the header named by `BHARATGEN_AUTH_HEADER` (default `Authorization`) with the prefix `BHARATGEN_AUTH_PREFIX` (default `Bearer `). Requests time out, network errors are retried twice, and input text is never logged.

**`PARAM2_MODE=local`** loads the open weights from Hugging Face with Transformers 4.57 or newer and uses the model's own `encode` helper. PyTorch and Transformers are imported only in this mode.

## When the model cannot be reached

The app says that search is not connected. It does not switch to another model, and it does not make up scores. The record list still works. If the question is exactly one of the saved example questions, the app can show the saved response from `data/recorded_examples.json`, labelled "Recorded result" with the time it was saved.

## Official documents

`scripts/build_documents.py` sends passages from official pages to `embed_documents()` once and saves the vectors in `data/doc_vectors.npz`. A search compares them with the question vector it already has, so this adds no call per question. `evaluation/run_documents.py` uses the same question call.
