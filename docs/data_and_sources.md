# The records and where they come from

## What a record is

A record is one scheme, service, place, document list or helpline, written up so a family can act on it. Each record sits on one stop of the route:

Stop names are shown here in Telugu and Hindi. The page shows them in 23 languages: the 22 official languages of India and English.

| Stop | Telugu | Hindi | Examples of what goes here |
|---|---|---|---|
| Who can pay | ఎవరు చెల్లిస్తారు | खर्च कौन उठाएगा | Health cover schemes, cash support |
| Where to go | ఎక్కడికి వెళ్ళాలి | कहाँ जाएँ | Services and facilities |
| What to carry | ఏమి తీసుకెళ్ళాలి | क्या साथ ले जाएँ | Documents a source asks for |
| Who to call | ఎవరికి ఫోన్ చేయాలి | किसे फ़ोन करें | Helplines printed on official pages |

Each record has a title, a short summary, the concrete thing it gives (for example a monthly amount), who the source says it is meant for, two to four steps, the documents to carry, one caveat, a phone number or link if an official page prints one, the source page, and the date it was checked. Records also link to each other, so a scheme can point to its documents and its helpline.

The text on each card is CareRoute's own plain summary. It is not official wording, and the app labels it that way.

## Where the records come from

The records are built from these files:

| File | What it holds |
|---|---|
| `data/records/in_cover.json` | Health cover that applies across India |
| `data/records/in_services.json` | National services, such as programmes run through district hospitals |
| `data/records/ap_schemes.json` | Andhra Pradesh schemes |
| `data/records/ap_places.json` | Andhra Pradesh places and districts |
| `data/records/state_*.json` | Records for other states and union territories, where an official page confirmed them |

Andhra Pradesh was the first state and has the most detail. Records for one state are written in that state's language, Hindi and English. Records that apply across India are written in 17 Indian languages and English. For Bodo, Dogri, Kashmiri, Manipuri and Santali the drafts were held back because our second check rated them too weak to show, so those records appear in Hindi with a note. It is the same rule as a railway station board. A card with no text in the chosen language shows Hindi or English and says so. Text in languages other than English, Telugu and Hindi is in `data/lang/<code>.json`.

`data/records.json` holds 127 records, counted by a script: 28 that apply across India, 26 for Andhra Pradesh and 73 for 31 other states and union territories, one to three each. They come from 98 official pages on 62 websites. Chandigarh, Goa, Ladakh and Manipur have no records of their own, because no official page could be confirmed for them. Choosing one of them shows the India-wide records. Several India-wide records were confirmed on one state's official page, because national pages refused automated reading.

The rules every record followed:

1. Every fact comes from an official page opened on 17 December 2026. Nothing from memory.
2. If a fact could not be confirmed, the field was left empty, or the record was dropped and the reason logged.
3. Phone numbers appear only if an official page prints them.
4. If a website refused automated reading, another official source was used instead of working around it.
5. No record says that someone qualifies, is eligible or is guaranteed anything.

## The source log

Every page opened is logged in `data/source_log/*.csv` with these columns:

```
record_id,status,source_url,source_name,evidence,opened_at,note
```

`status` is `verified`, `dropped` or `changed`. `evidence` is a short phrase from the page, under 15 words, that supports the main fact. Dropped records stay in the log so anyone can see what was left out and why.

## Checks before release

`scripts/build_records.py` merges the record files and the language files into `data/records.json`. It checks every field, that ids are unique, and that every linked record, need and district exists. If anything is wrong it stops and prints a readable list of problems.

## Translations

AI coding tools (Claude) helped draft the records from official pages and drafted the text in every language other than English, before release. None of them runs inside CareRoute. A person has not checked most of the translations. Each record carries a `translation_status` for each language that says so. `scripts/check_languages.py` compares every language with the English for missing text, changed numbers and wrong scripts. It cannot tell whether a translation reads well. A person who reads the language should check it before anyone relies on it.

Only the English text is sent to the model, so a translation mistake changes what a family reads on the card. It does not change which records a search finds.

## Background study

Prasad and others, Cureus 2023, https://pmc.ncbi.nlm.nih.gov/articles/PMC10081073/. In a study of 802 households near Patna, Bihar, 78.9% of eligible participants had heard of PM-JAY and 1.3% had used it. The paper does not say how many needed hospital care in that period.

## Official documents

`data/documents/health.csv` and `data/documents/hospital.csv` list the health information pages and hospital documents we use, and the source pages of the records are added to them. `scripts/build_documents.py` downloads each page, cuts it into passages of about a hundred words and leaves out menus and any passage that gives a medicine dose. The words are the page's own. About a third of the pages could not be read by the script and are not searched. Content belongs to the named public bodies and is shown as short extracts with a link.
