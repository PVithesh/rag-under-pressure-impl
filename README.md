# RAG Under Pressure — Task 03 Implementation

Python preprocessing and chunking pipeline for **Task 03 (From PDFs to Knowledge)** in [opencodeiiita/RAGUnderPressure](https://github.com/opencodeiiita/RAGUnderPressure).

## What `process_passages.py` fixes

1. **Reprint footer removal:** Strips repeated trailing `Reprint 2026-27` boilerplate lines without touching the final body sentence.
2. **Running header & page-number removal:** Strips top-of-page `<page_num> / BIOLOGY` and `<CHAPTER TITLE> / <page_num>` pairs (including repeated number layers) while keeping real chapter/section headings intact.
3. **Duplicate faux-bold text-layer collapsing:** Collapses consecutive identical lines and suffix echoes created when NCERT PDFs layer text to simulate bold/shadow styling.
4. **De-hyphenation, list-marker reattachment & line-wrap refolding:** Rejoins hyphenated line wraps while preserving compound prefixes (such as `non-living`), attaches standalone list markers (`1.`, `7.`, `(a)`) to their text, and refolds mid-sentence breaks into clean paragraphs.
5. **Section-aware & length-bounded chunking:** Splits multi-section pages (e.g., separate numbered subtopics or `SUMMARY` / `EXERCISES`) and long pages (>1,200 characters) along heading, paragraph, or sentence boundaries without orphan headings, assigning unique sequential `passage_id` values (`passage-<page_id>-001`, `-002`, ...) while keeping exact official `source_page_ids` and `document_id`.

## Requirements

- Python **3.12.10**
- `pymupdf==1.28.2` (required by the starter extractor; `process_passages.py` uses only the Python standard library)

## Directory layout

Clone this repository next to your `RAGUnderPressure` folder (which holds `scripts/`, `data/`, and the downloaded `NCERT_RAG_DATA/` folder):

```text
workspace/
├── RAGUnderPressure/
│   ├── scripts/
│   ├── data/
│   └── NCERT_RAG_DATA/
└── rag-under-pressure-impl/
    ├── process_passages.py
    ├── requirements.txt
    └── README.md
```

## Exact commands to reproduce

Run all commands from inside the `RAGUnderPressure` project folder using Python 3.12.10:

```powershell
# 1. Create and set up the Python 3.12.10 virtual environment
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r starter/requirements.txt

# 2. Run the unchanged starter extractor (baseline)
.\.venv\Scripts\python.exe scripts/extract_pages.py --output generated/task03-baseline.jsonl
.\.venv\Scripts\python.exe scripts/validate_retrieval.py --passages generated/task03-baseline.jsonl

# 3. Run the improved cleaning and chunking pipeline
.\.venv\Scripts\python.exe ..\rag-under-pressure-impl\process_passages.py --input generated/task03-baseline.jsonl --output generated/task03-improved.jsonl --max-chars 1200

# 4. Validate the improved passages
.\.venv\Scripts\python.exe scripts/validate_retrieval.py --passages generated/task03-improved.jsonl
```

No PDFs, screenshots, or extracted textbook text are stored in this repository.
