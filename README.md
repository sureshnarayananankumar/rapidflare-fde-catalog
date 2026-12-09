# NVIDIA Marketplace: datasheets → product catalog → live AI agent

**Rapidflare Forward Deployed Engineer take-home.** 20 manufacturer datasheets (NVIDIA Jetson / IGX modules and
partner edge AI systems) become one source-traced Excel catalog, which powers a live, tool-using product assistant
built for a pre-sales demo.

[![Live demo](https://img.shields.io/badge/Live%20demo-open%20the%20app-0b5cad?style=for-the-badge)](https://nvidia-marketplace-assistant.onrender.com)
[![Tests](https://img.shields.io/badge/tests-48%20passing-216e4e?style=for-the-badge)](tests)
[![Values verified](https://img.shields.io/badge/values%20verified-508%2F508-216e4e?style=for-the-badge)](#what-i-noticed-reviewing-my-own-catalog)
[![No LLM in pipeline](https://img.shields.io/badge/pipeline-no%20LLM-1d2b3a?style=for-the-badge)](src/catalog_pipeline)

| Resource | Link |
|---|---|
| **Live demo** | **https://nvidia-marketplace-assistant.onrender.com** (free hosting: the first visit after 15 idle minutes takes ~50 s to wake) |
| Excel catalog | [`catalog/nvidia_marketplace_catalog.xlsx`](catalog/nvidia_marketplace_catalog.xlsx): 20 products × 91 columns, every value with datasheet + page |
| Demo queries + answers | [`agent/demo_transcripts.md`](agent/demo_transcripts.md): look up, compare, filter, recommend, out of scope |
| Demo Pack (for the sales rep) | [`DEMO_PACK.md`](DEMO_PACK.md): use cases, 5 queries with answers, questions and assumptions, call plan |
| Pipeline code | [`src/catalog_pipeline/`](src/catalog_pipeline) · Web app: [`webapp/`](webapp) |

![The live assistant answering a filter question, with close alternatives, sources and the product's sourced specs](docs/screenshots/answer.png)

<sub>Real answer from the deployed app (free Groq model), captured 9 Dec 2026, shown in the app's own UI at full width.
Every number carries its datasheet page. The orange box is computed in code, not by the model.</sub>

### What to try in 2 minutes

1. Open the [live demo](https://nvidia-marketplace-assistant.onrender.com) and click suggested question **3 (Filter)**.
   Watch the timer and the steps. The answer names the one product that fits, and the **close alternatives** box shows
   the end-of-life box a keyword search would have recommended.
2. Click **Systems** in the product list, then any product: every spec shows its datasheet page.
3. Ask your own question, e.g. *"Which modules have at least 64 GB and stay under 75 W?"*
4. Open the [Excel catalog](catalog/nvidia_marketplace_catalog.xlsx) and hover a cell: file, page and the original text.

## Screens

| Live progress with a timer | The Excel catalog the pipeline produces |
|---|---|
| ![Timer, steps and free-tier countdown while the agent works](docs/screenshots/progress.png) | ![Catalog sheet: one row per product, typed columns, units in the header](docs/screenshots/excel_catalog.png) |
| <sub>Real browser capture: running timer, each lookup ticked off, and a countdown when the free AI tier rate-limits.</sub> | <sub>Key columns of the `Catalog` sheet. Grey = derived by a rule, yellow = from summary text; every cell has a source comment.</sub> |

![Start screen: suggested questions for each demo query type and the product list](docs/screenshots/home.png)

## Every requirement in the brief, and where it is met

| Brief asks for | Where |
|---|---|
| Understand the datasheets; explain which information matters and why | [Why these fields](#why-these-fields-what-matters-for-the-agent) |
| Python ingestion pipeline: PDFs in, **one Excel catalog in a single run** | [`src/catalog_pipeline/`](src/catalog_pipeline), [How to run](#how-to-run) |
| **No LLM** between PDFs and Excel | pdfplumber + rules only; see the [workflow diagram](#end-to-end-workflow) |
| Record the source of every value (datasheet + page) | `Specs_Long` sheet and a comment on every cell; 508/508 values re-found on their page by a second PDF reader |
| Catalog format designed, and why | [Catalog format, and why](#catalog-format-and-why) |
| README: how to run · end-to-end diagram | [How to run](#how-to-run) · [End-to-end workflow](#end-to-end-workflow) |
| README: where extraction fell short · other layouts · where an LLM would help | [Fell short](#where-extraction-fell-short) · [Other layouts](#what-would-break-with-a-different-layout) · [LLM](#where-an-llm-would-have-helped-outside-this-pipelines-rule) |
| README: what I noticed reviewing the catalog, what I'd change | [What I noticed](#what-i-noticed-reviewing-my-own-catalog) |
| Agent on any platform, prompted to behave like Rapidflare's agent | [Live app](https://nvidia-marketplace-assistant.onrender.com) (FastAPI + tool-using agent; Claude, Groq or Gemini by one setting), [prompt](webapp/backend/system_prompt.md) |
| 5 demo queries of different types, answers recorded | [`agent/demo_transcripts.md`](agent/demo_transcripts.md) |
| Demo Pack: catalog link, use cases, 5 queries with answers, questions + assumptions | [`DEMO_PACK.md`](DEMO_PACK.md) |
| What to automate for many companies | [Automating this for many companies](#automating-this-for-many-companies) |
| Excel catalog in the repo, PDFs not | [`catalog/`](catalog), [`.gitignore`](.gitignore) |

**Numbers:** 20 PDFs → 466 spec rows → 20 products × 91 columns · 508 sourced values (501 from spec tables, 7 from
summary text) + 40 derived · 35 data-quality flags, including one real conflict between two vendors' datasheets ·
48 tests · pipeline runs in about 2 seconds.

---

## How to run

```bash
python -m venv .venv && source .venv/bin/activate      # Python 3.10+
pip install -r requirements.txt
# put the 20 PDFs from fde-datasheets.zip into ./datasheets  (not committed)
PYTHONPATH=src python -m catalog_pipeline --input datasheets --output catalog/nvidia_marketplace_catalog.xlsx
pytest -q                                                  # 48 tests (pipeline + web app)

# the web app (uses the catalog the pipeline just wrote)
cp .env.example .env            # optional: add ONE AI key for live answers (Groq is free)
uvicorn webapp.backend.main:app --reload       # open http://localhost:8000
```

Output is printed as a short JSON summary (`pdfs`, `spec_rows`, `products`, `qa_flags`). One run, no network, no
model calls. About 2 seconds on a laptop.

## End-to-end workflow

```mermaid
flowchart LR
    A[20 datasheet PDFs] --> B["1 · Read PDFs<br/>extract.py<br/>pdfplumber"]
    B -->|ruled table found| B1[table parser]
    B -->|no table| B2[layout parser<br/>x-positions of header]
    B1 & B2 --> X{cross-check:<br/>both parsers agree?}
    X -->|disagree| L[Pipeline_Log]
    B1 --> C["2 · Extract specs<br/>normalize.py + schema.py<br/>label → column, parse units,<br/>ranges, temps, bools, dims"]
    A -.summary paragraph.-> S["narrow regex rules<br/>price, FP16, lifecycle, PCIe gen"]
    S --> C
    C --> D["build.py<br/>merge: table beats summary<br/>derive: type, maker, TOPS peak,<br/>system → module link"]
    D --> Q["QA checks<br/>system vs module, TOPS basis,<br/>ambient vs junction temp, ..."]
    D & Q --> E["3 · Write Excel<br/>excel.py"]
    E --> F[(catalog.xlsx<br/>+ csv + json)]
    F --> API["FastAPI backend<br/>catalog API + exact filtering"]
    API <--> G["Claude agent<br/>4 tools over the catalog<br/>(outside the pipeline)"]
    API --> UI[Web UI]
    UI --> H[Live sales demo]
```

No LLM anywhere from A to F. The LLM only appears at G, which reads the finished catalog.

## Catalog format, and why

The workbook has six sheets, each for a different reader:

| Sheet | One row per | For whom / why |
|---|---|---|
| **Catalog** | product (20 × 91) | Applications engineers and the agent. **Wide and typed**: numbers are numbers, units live in the header (`memory_bw_gbps`, `op_temp_min_c`), ranges are split (`power_w_min` / `power_w_max`), lists are `;`-joined. So "≥ 8 GB, ≤ 25 W, CAN, −20 °C" is a plain filter. Every filled cell has a **comment with file, page and raw text**. Colour: white = spec table, yellow = summary paragraph, grey = derived. |
| **Specs_Long** | value (548) | The **audit trail**: product, column, value, unit, original datasheet label, raw text, file, page, origin, method. This is the format that scales to 10,000 datasheets and loads straight into a database or a retrieval index. |
| **Data_Dictionary** | column | What each column means, its unit, which datasheet label feeds it, and coverage (`12/20`). The agent and a human both need this. |
| **QA_Flags** | issue | Places where the source datasheets disagree or need a caveat. Read these before quoting a number to a customer. |
| **About / Pipeline_Log** | - | How to read the file; run stats, parser cross-check, unmapped labels. |

Design choices:

- **Wide + long, not one or the other.** Wide is what people filter in Excel and what an agent reasons over for
  "which fits". Long keeps provenance per value without 91 extra "page" columns.
- **One column per meaning, not per vendor label.** `schema.py` maps each datasheet label to a canonical column
  (77 labels → 91 columns). A new vendor's label is one new line.
- **Product type is a first-class column** (System-on-Module / Developer Kit / Board Kit / Edge AI System).
  Modules and boxes answer different questions: chip specs vs I/O, rugged ratings and certifications.
- **Systems link to their module** (`module_in_catalog`), marked "same family, not same SKU" when the exact
  module isn't in the set. This is how the agent answers "what's inside that box?"
- **Units normalized, raw text kept.** `-25 °C` → `-25`, `1,705 TOPS` → `1705`, `1GbE` → `1`.
- **Empty = not stated.** No defaults are invented. `has_hdmi` empty is not `False`.

### Why these fields (what matters for the agent)

From the brief, users ask three things: *which product fits a spec*, *how two compare*, *where a value is in the
datasheet*. So the catalog keeps:

- **Selection specs** people filter on: AI performance (TOPS / FP4 / FP32, with basis), memory and bandwidth,
  power envelope and input voltage, operating temperature, cooling, I/O counts (Ethernet, PoE, USB, CAN, serial,
  cameras, M.2), cellular, IP rating, certifications, mounting, weight, dimensions.
- **Lifecycle and software** (Active/EOL, JetPack version, lifecycle-until year): a distributor's first question
  is "can I still buy it?"
- **Compatibility** (platform, module family, exact module SKU, form factor): "will this module fit my carrier?"
- **Provenance on every value**: the third question in the brief is literally "where is it in the datasheet?"
- The **summary paragraph verbatim**, because some facts only live there (the $249 dev kit price, Thor's PCIe
  Gen5 and 25GbE, FP16 GFLOPS on Nano/TX2).

## Where extraction fell short

- **Summary paragraphs are only partly mined.** Six narrow regex rules (price, FP16, lifecycle year, PCIe gen,
  TOPS basis, IGX power). Facts like "dual NVENC/NVDEC", "MIG-capable", "4x 25GbE", "Wi-Fi 6E", "safety MCU",
  "pin-compatible with AGX Orin" are in the `summary` column as text but are not structured.
- **Composite values stay text.** `M.2 Slots (Key / Size)` = "B-key 3052, E-key 2230, M-key 2242" is kept as a
  list, not split into per-slot key and size. Same for shock/vibration ratings and humidity.
- **TOPS can't be fully normalized.** 11 of 15 TOPS figures don't state INT8 sparse vs dense, so `ai_tops`
  values are not strictly comparable. They are flagged, not "fixed".
- **IGX Orin 700's 1,705 TOPS** almost certainly includes an optional dGPU (the summary says "dGPU support",
  "up to 125 W without dGPU"). The pipeline can't separate the two from the table.
- **Implicit specs aren't inferred.** Dev kits list the *module's* connector as `form_factor`, and the
  Orin Nano Super Dev Kit's "compatible with all Orin NX/Orin Nano modules" isn't a structured relation.

## What would break with a different layout

This batch is unusually clean: every sheet is a three-column ruled table (`Spec type | Attribute | Value`).
Real vendor datasheets are not. What would break, roughly in order of likelihood:

1. **Different column headers or more than 3 columns** (e.g. Min / Typ / Max / Unit, or one column per SKU).
   The table parser would mis-assign values, and the layout fallback looks for the exact header words.
2. **Specs in prose or in multi-SKU comparison tables** (very common for NVIDIA module families).
   Nothing would be extracted, which is caught as a "no spec rows found" warning, not silently.
3. **New labels** ("Operating Temperature" instead of "Max Operating Temp (device)"). The value lands in
   Specs_Long as `unmapped:` and is logged, but doesn't reach the Catalog until `schema.py` gets a line.
4. **New value formats** ("-40 to +85 °C" in one cell, "12V DC ±10%", "2x GbE + 1x 2.5GbE").
   `parse()` would fail or take the first number. Failures are logged, not guessed.
5. **Scanned PDFs**: no text layer, so OCR is needed.

Designed-in safety nets: two parsers with a cross-check, every unmapped label kept and logged, parse errors
logged instead of guessed, golden tests on hand-checked values, and an independent verification that every
value appears on its stated page.

## Where an LLM would have helped (outside this pipeline's rule)

- **Label mapping**: proposing `schema.py` entries for unmapped labels, reviewed by a human. Turns
  "one line per label" into "approve a suggested line".
- **Summary/prose extraction**: structured facts from free text, each with a quoted span so it stays verifiable
  against the page.
- **Layout-agnostic table reading** for multi-SKU and Min/Typ/Max tables, with the deterministic parser as a
  checker: the value must appear on the cited page.
- **QA triage**: explaining *why* two sheets disagree (e.g. Neousys 22 TOPS dense vs AGX Xavier 32 TOPS).

The pattern I'd use: an LLM *proposes*, deterministic code *verifies* against the page, and a person approves
schema changes once per vendor, not per datasheet.

## What I noticed reviewing my own catalog

- **A real conflict in the source data:** the Neousys NRU-120S names the *Jetson AGX Xavier 32GB* module and
  quotes **22 TOPS (INT8 dense)**, while NVIDIA's own AGX Xavier 32GB sheet says **32 TOPS**. Probably dense vs
  sparse, but a customer comparing boxes would be misled. Flagged as a conflict.
- **Not every mismatch is a conflict.** My first QA rule flagged the Aetina box (70 TOPS) against the Orin NX 16GB
  (100 TOPS), but Aetina uses the *Orin NX 8GB*, a different SKU. I changed the rule so that only same-SKU
  mismatches count as conflicts.
- **Module temperatures are not ambient ranges.** Modules give TTP/junction limits (80-115 °C). A naive
  "rated to 80 °C" filter would wrongly put a bare SoM next to a rugged −25-80 °C box. These live in separate
  columns and the agent is told the difference.
- **AI Blox lists the same value for shock and vibration** (`EN 60068-2-6/EN 60068-2-27`), likely a copy/paste
  on the sheet.
- **Sparse coverage is real, not a bug.** I/O columns are 4-5/20 filled because modules don't have I/O.
  Splitting into a `Modules` and a `Systems` sheet would make each easier to read.

- **The agent made one unsupported claim:** in its first run of the price query, it called the AGX Orin Industrial a
  "lower-cost alternative". No datasheet has that price. The fix was a prompt rule (no cost comparisons without
  price data), and the lesson is that agent answers need the same review loop as the catalog.

What I'd change in the structure:
1. Separate **Modules** and **Systems** sheets with a shared key, plus a proper `system → module SKU` link table.
2. An explicit **`ai_perf_basis` enum** (INT8-dense / INT8-sparse / FP4-sparse) and a comparable INT8-dense column
   where it can be derived honestly.
3. **Per-slot I/O rows** (M.2 key + size, Ethernet speed per port) instead of text lists.
4. A **`variants`** relation (Orin NX 8GB/16GB, Xavier NX 8GB/16GB) so "smaller SKU" questions are answerable.

## The demo agent

**Live: https://nvidia-marketplace-assistant.onrender.com**

- **How it answers:** a tool-using agent over the catalog (details in [Full-stack web app](#full-stack-web-app)).
  Filtering runs in code, every value comes back with its datasheet page, and close alternatives are computed
  exactly, not by the model.
- **Rules it follows** ([`webapp/backend/system_prompt.md`](webapp/backend/system_prompt.md)): answer first; cite a
  page for every number; "not stated" means not stated; prefer Active parts and warn on EOL; name the TOPS basis;
  treat module TTP/junction limits as not ambient ranges; mention datasheet conflicts; never guess price or lead time,
  and hand off to sales.
- **5 demo queries** (look up, compare, filter, recommend, out of scope) with recorded answers:
  [`agent/demo_transcripts.md`](agent/demo_transcripts.md). Every figure was checked against the catalog. They are
  also one-click buttons in the app.
- **Every question, answer and "Was this helpful?" click is logged** (`data/*.jsonl`), so answers can be reviewed.
  Reviewing them is how I caught the problems listed below and fixed each one.

### What reviewing live answers taught me

| What I saw | Fix |
|---|---|
| Claude called the AGX Orin Industrial "lower-cost", with no price data anywhere | Prompt rule: no cost comparisons without prices |
| The free open model labelled TOPS "INT8 dense" and modules "active" when no datasheet says so | Tools now return an explicit **"NOT STATED"** for lifecycle, TOPS basis, memory type and price |
| It filtered "5G" as `cellular = true` | The prompt lists each column's real values (`cellular: 4G/LTE \| 5G`); a yes/no test on a text field means "has a value" |
| It sometimes left out near misses (the EOL Seeed box) | Close alternatives are computed in code and always shown in their own box |
| Groq's free tier rate-limited longer questions | Tool results are 2-3x smaller; waits are shown as a live countdown instead of a frozen screen |

## Full-stack web app

The production-shaped version of the demo: the catalog behind an API, and Claude as an agent that **calls tools**
instead of reading a pasted catalog.

```mermaid
flowchart LR
    U[Browser UI<br/>webapp/frontend] -->|/api/chat| B[FastAPI<br/>webapp/backend/main.py]
    U -->|/api/products, /api/search| B
    B --> A[Agent loop<br/>agent.py]
    A <-->|tool use| C["LLM API<br/>Claude · Groq · Gemini"]
    A --> T["Tools: list_columns · search_products<br/>get_products · list_products"]
    T --> K[(catalog/*.json<br/>pipeline output)]
    B --> L[(data/*.jsonl<br/>questions + feedback)]
```

Why tools instead of putting the catalog in the prompt:
- **Filtering is exact.** "≥ 4 GMSL cameras, fanless, Active" runs in Python (`catalog.py`), not in the
  model's head, and returns **near misses** (fails exactly one filter, and which), which is what makes answers
  like "the Seeed box fits but is EOL" reliable.
- **It scales.** 20 products fit in a prompt; 20,000 don't. The tools stay the same.
- **Every value carries its page,** so the UI lists the datasheets and pages behind each answer and shows
  "how I found this" (the tool calls).

| Endpoint | What it does |
|---|---|
| `GET /api/health` | status, product count, which AI provider and model are live |
| `GET /api/products?type=module\|kit\|system&q=` | product list with summary specs |
| `GET /api/products/{id}` | all specs with unit, page and origin, plus QA flags |
| `GET /api/columns` | data dictionary |
| `POST /api/search` | exact multi-filter search with near misses |
| `POST /api/chat` | the agent (rate-limited per IP) |
| `POST /api/chat/stream` | same, as Server-Sent Events: live steps ("Filtering all 20 products on 5 requirements"), a countdown when the free tier rate-limits, then the answer with its time; the UI shows a running timer |
| `GET /api/demo` | the 5 demo questions with recorded answers |
| `POST /api/feedback` | "Was this helpful?" → `data/feedback.jsonl` |

**Pick any LLM with one environment variable** (`webapp/backend/providers.py`). The agent loop and tools are the
same; only the client changes.

| Set this | Provider | Cost |
|---|---|---|
| `GROQ_API_KEY` | Groq (tries `openai/gpt-oss-120b`, then other Groq models) | free tier, no credit card: [console.groq.com/keys](https://console.groq.com/keys) |
| `GEMINI_API_KEY` | Google Gemini (default `gemini-3.8-flash`) | free tier: [aistudio.google.com/apikey](https://aistudio.google.com/apikey) |
| `ANTHROPIC_API_KEY` | Claude (default `claude-sonnet-5-5`) | paid |
| `OPENAI_API_KEY` + `LLM_MODEL` (+ `OPENAI_BASE_URL`) | OpenAI or any compatible API | varies |

`LLM_MODEL` overrides the default model. **Without any key** the app still runs: the 5 suggested questions show
the answers recorded from the live agent, clearly labelled.

**Deploy (free):** on [Render](https://render.com) choose *New → Blueprint*, pick this repo (`render.yaml`
builds the `Dockerfile`), and paste one key (e.g. a free Groq key) in the dashboard. Keys never go in the repo.
Any Docker host works the same way: `docker build -t assistant . && docker run -p 8000:8000 -e GROQ_API_KEY=... assistant`.

Tested: `tests/test_webapp.py` covers every endpoint, provider selection, and the full agent loop for both the
Claude and the OpenAI-compatible (Groq/Gemini) shapes with scripted fake LLMs (tool call → tool result → answer), including that the filter demo query returns exactly the Vecow EAC-2100 with the Seeed (EOL)
and Aetina (cooling not stated) as near misses. The same system rules were validated live in the hosted demo page.

## Automating this for many companies

| Step today | Automated |
|---|---|
| Read 20 PDFs by hand to design the schema | Profile all labels across a new customer's corpus automatically (label frequency × coverage), LLM proposes canonical columns, FDE approves |
| `schema.py` written by hand | Schema as versioned config per vertical (embedded modules, power, connectors…), reused across customers |
| Two parsers for one layout | Layout classifier → parser per layout family; LLM-assisted extractor with page-verified output for the long tail |
| QA rules written for this data | Generic rules: cross-document consistency on shared entities, unit sanity, range sanity, coverage drops |
| Manual demo queries | Mine real questions from the prospect's support inbox / site search; generate eval set with expected answers from the catalog |
| One-off run | Watch a datasheet folder/URL list, re-run on change, diff the catalog, alert on changed values |

## Repo layout

```
src/catalog_pipeline/
  extract.py     PDF -> title, summary, (spec type, attribute, value, page) rows. Table + layout parsers.
  schema.py      datasheet label -> catalog column, type, unit, description
  normalize.py   parse values, summary regex rules, provenance for every value
  build.py       merge, derived fields, QA checks
  excel.py       write the workbook
  __main__.py    CLI, parser cross-check, CSV/JSON export
tests/           unit + golden tests
catalog/         pipeline output (committed)
agent/           system prompt, demo queries + recorded answers, hosted-demo page template
webapp/backend/  FastAPI app, catalog access + exact search, tool-using agent loop, agent prompt
webapp/frontend/ web UI (HTML/CSS/JS, no build step)
Dockerfile, render.yaml, .env.example   deployment
DEMO_PACK.md     the Demo Pack for the sales rep
docs/screenshots real screenshots used in this README
datasheets/      put the PDFs here (not committed)
```
