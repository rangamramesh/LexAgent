# Lesson 03: Chunking documents

🎯 **Goal:** Understand why we cut documents into pieces, and why LexAgent cuts *by article* instead of by size.

⏱️ **Time:** 2 hours · **Exercise:** `python learn/exercises/ex03_chunking.py`

---

## Step 1: The problem

🧠 The GDPR is about 88 pages. The AI Act is longer. We can't paste them into every prompt: too long, too slow, too expensive. We want to find **just the few paragraphs** that answer a question and paste only those.

To do that, we first cut the documents into small pieces called **chunks**, and later **search** over them. Chunking happens **once, offline**, during `lexagent ingest`.

```
EUR-Lex web page ──► plain text ──► chunks ──► index (lessons 04–05)
   (download.py)       (download.py)  (chunker.py)
```

## Step 2: Two ways to chunk

| Approach | How | Problem |
|---|---|---|
| **Fixed-size** (most tutorials) | Every 500 tokens, with some overlap | Cuts through the middle of an article. Chunk 37 might be "the end of Art. 21 + the start of Art. 22". What do you cite? |
| **Structure-aware** (LexAgent) | One chunk per **article**, **recital** or **annex** | Every chunk maps to a precise citation like `GDPR, Art. 22` |

🧠 Legal text has perfect natural structure, so LexAgent uses it. The lesson that transfers to *any* job: **look at your documents before choosing a chunking strategy.** Manuals have sections, code has functions, emails have threads.

Quick vocabulary for EU law:
- **Article**: the binding rules ("Article 22: Automated individual decision-making")
- **Recital**: numbered paragraphs at the start explaining *why* ("(71) …"). They're not binding, but useful context.
- **Annex**: lists at the end (e.g. *Annex III* lists high-risk AI uses such as recruitment)
- **Chapter**: groups of articles

## Step 3: From HTML to clean text (`download.py`)

🔎 Open `lexagent/ingest/download.py`.

1. `download()` fetches the official page from EUR-Lex using the URL built in `sources.py` (from a **CELEX** id like `32016R0679`, which is the GDPR). If EUR-Lex blocks the script, you can save the page manually as `data/raw/gdpr.html`.
2. `html_to_text()` uses **BeautifulSoup** to remove scripts and menus and keep the text, one line per element.
3. A neat fix: EUR-Lex puts list markers like `1.` or `(a)` in their own table cell, so they end up on a line by themselves. The loop glues each marker to the next line: `"(a)"` + `"it is a safety component."` → `"(a) it is a safety component."`
4. A **sanity check**: if the text has no line `Article 1`, something went wrong (perhaps a cookie page came back), so it raises a helpful error instead of silently indexing garbage.

> 💡 Engineering lesson: **validate your data at the door.** A bad page that gets silently indexed causes mysterious bad answers weeks later.

## Step 4: The chunker, line by line (`chunker.py`)

🔎 Open `lexagent/ingest/chunker.py` next to this lesson.

**The patterns** at the top recognise headings:

```python
ARTICLE_RE = re.compile(r"^Article\s+(\d+[a-z]?)\s*$")   # a line that is exactly "Article 6" / "Article 6a"
CHAPTER_RE = re.compile(r"^CHAPTER\s+([IVXLC]+)\s*$")    # "CHAPTER III" (roman numerals)
ANNEX_RE   = re.compile(r"^ANNEX\s+([IVXLC]+)\s*$")      # "ANNEX III"
RECITAL_RE = re.compile(r"^\((\d+)\)\s*(.*)$")           # "(71) The data subject should ..."
```

**`chunk_regulation(text, regulation)` works in two passes:**

**Pass 1: recitals.** They sit between the line `Whereas:` and `HAVE ADOPTED THIS REGULATION`. Each time a line starts with `(number)`, the previous recital is saved and a new one begins.

**Pass 2: articles and annexes.** It walks through the remaining lines like a small **state machine**, remembering the current `chapter`, `kind`, `ref`, `title` and the lines collected so far (`buf`):

```
line is "CHAPTER III"  → save the current article (flush), remember the chapter name (next line)
line is "Article 6"    → save the current article (flush), start a new one; the next line is its title
line is "ANNEX III"    → same, but kind = "annex"
any other line         → add to buf (the body of the current article)
end of text            → flush the last one
```

`flush()` turns `buf` into one or more `Chunk` objects.

**Long articles.** Some articles are huge. `_split_long` splits them on **paragraph boundaries** into parts of at most `MAX_CHARS = 1800` characters. Each part keeps the same `ref` ("22") and gets a `part` number (0, 1, 2…). So even a split piece is still cited as `GDPR, Art. 22`.

**Duplicates.** EUR-Lex pages repeat article headings in a table of contents. The last loop keeps only the **longest** version of each chunk id.

## Step 5: The `Chunk` object

```python
@dataclass
class Chunk:
    regulation: str   # "gdpr"
    kind: str         # "article" | "recital" | "annex"
    ref: str          # "22", "(71)", "III"
    title: str        # "Automated individual decision-making, including profiling"
    text: str         # the body
    chapter: str = ""
    part: int = 0
    id: str = ""      # computed in __post_init__
```

Three clever details:

1. **Stable ids.** `id` = an MD5 hash of `regulation|kind|ref|part`, formatted as a UUID (the vector database Qdrant needs UUIDs). If you re-run ingestion, the same article gets the **same id**. That makes updates and evaluation repeatable.
2. **`citation`** builds the human label: `"GDPR, Art. 22"`. Every answer cites with this.
3. **`embed_text()`** returns `citation + title + text`. **This**, not the bare text, is what gets searched. Adding the citation and title gives the search strong anchors. A question mentioning "automated decision-making" matches the title even if the body uses different words.

Chunks are saved to `data/chunks.jsonl` (one JSON object per line).

## ▶️ Run it

```bash
python learn/exercises/ex03_chunking.py
```

You'll see the 9 chunks made from the small AI Act test file, with their kind and chapter; one chunk up close; exactly what gets embedded; and a long article split into 3 parts that all keep `Art. 99`.

Also open `tests/fixtures/ai_act_sample.txt` and compare it to the output. You should be able to predict every chunk.

## ✍️ Your turn

1. Do the three tasks at the bottom of the exercise file.
2. In a scratch file, write a **fixed-size** chunker (`text[i:i+300]` for every 300 characters) and run it on the fixture. Print the chunks. Can you give each one a citation? This is the problem structure-aware chunking solves.
3. Think: how would you chunk (a) a product manual in Markdown, (b) a Python codebase, (c) customer support emails?

## 💬 Interview corner

<details><summary>How did you chunk your documents and why?</summary>

By legal structure: one chunk per article, recital and annex, with chapter and title as metadata. Fixed-size windows cut across article boundaries and make precise citations impossible. Long articles are split on paragraph boundaries but keep their article reference, so every chunk is still citable as e.g. "GDPR, Art. 22".
</details>

<details><summary>What's the trade-off of chunk size?</summary>

Too small and a chunk lacks context, so retrieval finds fragments that can't answer alone. Too big and it's diluted: the embedding averages many topics, the prompt gets long and costly, and precision drops. Structure-aware chunking with a size cap (1800 chars here) balances both.
</details>

<details><summary>Why do chunks have deterministic ids?</summary>

Re-ingestion produces identical ids, so the index can be rebuilt or updated without duplicates, evaluation results stay comparable across runs, and citations stay stable.
</details>

<details><summary>What does "embed_text includes the citation and title" buy you?</summary>

Headings carry dense meaning. Including "GDPR, Art. 22. Automated individual decision-making" in the indexed text makes both keyword and vector search match on the heading and the article number, not only the body wording.
</details>

## ✅ Checklist

- [ ] I can explain why we chunk, and fixed-size vs structure-aware chunking.
- [ ] I can describe the two passes of `chunk_regulation` and what `flush()` does.
- [ ] I can explain stable ids, `citation` and `embed_text()`.
- [ ] I predicted the chunks of the fixture file before running the exercise.

➡️ Next: [Lesson 04: Embeddings and vector search](04-embeddings-and-vector-search.md)
