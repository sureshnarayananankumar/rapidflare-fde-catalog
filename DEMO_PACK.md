# Demo Pack: NVIDIA Marketplace product assistant

*For the Sales rep, before the demo call. 9 Dec 2026.*

## Summary for the sales rep

The demo is a working product assistant on NVIDIA Marketplace's own 20 datasheets. It answers spec, comparison,
filter and recommendation questions, and it cites the datasheet page for every number. It also says plainly when the
datasheets can't answer (price, lead time), which is where a generic chatbot invents things.

| What | Link |
| --- | --- |
| **Live demo (open on the call)** | **https://nvidia-marketplace-assistant.onrender.com** |
| Excel catalog built from the datasheets | [nvidia_marketplace_catalog.xlsx](catalog/nvidia_marketplace_catalog.xlsx) |
| Code, catalog format and limitations | [README](README.md) |

The live app runs on free hosting: it sleeps when idle, so open it a minute before the call.

Three things to land on the call:

1. **It knows their products.** 20 products and 508 values pulled from the datasheets, every one traceable to a file
   and a page.
2. **It handles the hard questions their applications engineers get.** It filters across 5 requirements, catches
   end-of-life parts, and knows that a module's 105 °C junction limit is not an operating range.
3. **It refuses to guess.** Prices and lead times go to their sales team, with the related specs it does know.

![The live assistant answering the filter question](docs/screenshots/answer.png)

## Catalog

One Excel file with 20 products and 91 columns, produced in a single run by a Python pipeline with no AI inside it.
Every value carries the datasheet and page it came from. Link:
[nvidia_marketplace_catalog.xlsx](catalog/nvidia_marketplace_catalog.xlsx) (format explained in the
[README](README.md#catalog-format-and-why)).

| Sheet | What it holds |
| --- | --- |
| Catalog | One row per product, one typed column per spec (units in the header). Hover any cell for its datasheet, page and the original text. |
| Specs_Long | One row per value (548) with full source: the audit trail. |
| Data_Dictionary | What each column means, its unit, and how many products have it. |
| QA_Flags | Where the datasheets disagree or need a caveat. |

What's covered: 13 NVIDIA modules and kits (Jetson Nano to AGX Thor, IGX Orin and IGX Thor) and 5 partner rugged
systems (AI Blox, Aetina, Neousys, Seeed Studio, Vecow).

How it was checked: 48 automated tests, including hand-checked values, and all 508 extracted values were found on
their stated page by a second, independent PDF reader.

## Use cases

The brief names one pain: applications engineers spend most of the day on the same three questions, and website
visitors email because they can't pick a product. Each use case maps to one of those questions.

| Who asks | What they ask | Example | Demo query |
| --- | --- | --- | --- |
| Website customer | Which product fits my requirements? | Fanless, -20 °C, CAN, 5G | 3 Filter |
| Website customer | What do you recommend for my application? | On-train vision, 4 cameras | 4 Recommend |
| Distributor | How do two parts compare? | Orin NX 16GB vs Orin Nano 8GB | 2 Compare |
| Distributor or customer | What's the value, and where is it in the datasheet? | AGX Orin 32GB bandwidth and power | 1 Look up |
| Anyone | Price, lead time, stock | 500 units of AGX Orin 64GB | 5 Out of scope |
| Internal sales team | Quick answers on a call, end-of-life checks, conflicting vendor figures | Is this box still in production? | Shown inside 3 and 4 |

## Demo queries and answers

Each query is a one-click button on the live demo. The answers below were recorded from the agent on 9 Dec 2026
(Claude model) and every figure was checked against the catalog. Full answers:
[`agent/demo_transcripts.md`](agent/demo_transcripts.md).

### 1. Look up a spec

**Question:** What's the memory bandwidth and power envelope of the Jetson AGX Orin 32GB, and where is that in the
datasheet?

**Answer:** 204.8 GB/s memory bandwidth and a 15 W to 40 W power envelope, both on p.1 of the datasheet.

| Spec | Value | Source |
| --- | --- | --- |
| Memory bandwidth | 204.8 GB/s (32 GB LPDDR5) | p.1 |
| Power envelope (standard) | 15 W to 40 W | p.1 |
| Power envelope (Super mode) | 15 W to 60 W | p.1 |

It added that Super mode needs JetPack 6.2 or later, and that the 80 °C figure is a module thermal limit, not an
ambient operating range.

**Why it matters:** this is the "where is it in the datasheet" question from the brief, answered with the page.

### 2. Compare two products

**Question:** Compare the Jetson Orin NX 16GB and Orin Nano 8GB for a mobile robot: AI performance, memory, power and
DLA.

**Answer:** the Orin NX 16GB is stronger on every point asked about; the Orin Nano 8GB draws less power, which
matters on a battery-powered robot. All values p.1 of each datasheet.

| Spec | Orin NX 16GB | Orin Nano 8GB |
| --- | --- | --- |
| AI performance, base / Super mode | 100 / 157 TOPS | 40 / 67 TOPS |
| Memory | 16 GB LPDDR5 | 8 GB LPDDR5 |
| Memory bandwidth, base / Super mode | 102 / 102 GB/s | 68 / 102 GB/s |
| Power, base / Super mode | 10–25 W / 10–40 W | 7–15 W / 7–25 W |
| DLA engines | 2 | 0 |

It pointed out that the Orin Nano has no DLA, so all inference runs on the GPU, and that 105 °C is a junction limit,
not an operating range.

**Why it matters:** the comparison a distributor makes every day, in a table, with the caveats an applications
engineer would add.

### 3. Filter by requirements

**Question:** I need a fanless edge AI box that runs down to -20 °C, with CAN bus and 5G, and is still in production.
What fits?

**Answer:** the Vecow EAC-2100 is the only system that meets all requirements.

| Product | Fanless | Min temp | CAN | 5G | Lifecycle |
| --- | --- | --- | --- | --- | --- |
| Vecow EAC-2100 | Yes | -20 °C | Yes | Yes | Active |
| Aetina AIB-MN33-S1 | Not stated | -25 °C | Yes | Yes | Active |
| Seeed reComputer Industrial J2012 | Yes | -20 °C | Yes | Yes | **EOL** |
| AI Blox MX1010-1 | Yes | -25 °C | Yes | 4G/LTE only | Not stated |
| Neousys NRU-120S | Fan/Fanless | -25 °C | Yes | 4G/LTE only | **EOL** |

The live app also shows the **close alternatives** (the Aetina: cooling not stated; the Seeed: end-of-life) in their
own box, computed in code.

**Why it matters:** this is the question customers email about today. A keyword search would return the Seeed box;
the agent catches that it is EOL.

### 4. Recommend for a use case

**Question:** We're building an on-train vision system with 4 automotive cameras, powered from the train's DC supply.
What do you recommend?

**Answer:** the Vecow EAC-2100, the only system in the datasheets with 4 automotive-style camera inputs, and the one
listed for railway use.

| Requirement | EAC-2100 | Source |
| --- | --- | --- |
| Camera inputs | 4x GMSL2 (Fakra-Z) | p.1 |
| DC input | 9 V to 50 V | p.1 |
| Rail certifications | EN50155, EN50121-3-2 | p.1 |
| Shock / vibration | MIL-STD-810G, Method 516.7 / 514.7 | p.2 |
| Ambient temperature | -20 °C to 65 °C (depends on power mode) | p.1 |
| AI performance | 21 TOPS (Xavier NX family) | p.2 |

It asked the customer to confirm the cameras are GMSL2 and the supply range including transients, and noted that the
datasheet doesn't name the exact module SKU.

**Why it matters:** the customer described a problem, not a part number. The agent translated "train" into EN50155 and
"automotive cameras" into GMSL.

### 5. A question the catalog can't answer

**Question:** What's the price and lead time for 500 units of the Jetson AGX Orin 64GB?

**Answer:** the datasheet doesn't state pricing or lead time, so it won't estimate them. It sends the customer to the
sales team and lists what the datasheet does state (275 TOPS INT8 sparse, 64 GB LPDDR5 at 204.8 GB/s, 15–60 W, all
p.1).

**Why it matters:** a generic chatbot invents a price. This one hands a qualified lead to sales with the context
attached.

## Why us, not a generic chatbot

A generic chatbot reads PDFs as text and answers from whatever looks similar. These datasheets contain traps that make
that approach give confident wrong answers; our structured catalog catches each one.

| Trap in their datasheets | What a generic chatbot does | What our agent does |
| --- | --- | --- |
| TOPS figures use different bases (INT8 sparse, INT8 dense, FP4 on Thor) | Compares 2,070 with 275 as if they were the same unit | Says which figure it quotes and its basis |
| Modules list a junction or plate limit (80–115 °C), not an operating range | Answers "rated to 105 °C" for a bare module | Separates module limits from system operating ranges |
| The Neousys NRU-120S quotes 22 TOPS for the AGX Xavier 32GB module; NVIDIA's own sheet says 32 TOPS | Repeats whichever number it finds first | Flags the conflict and suggests confirming with the vendor |
| Some products are end-of-life (Seeed J2012, Neousys NRU-120S, Jetson TX2) | Recommends them | Filters them out or warns |
| No prices in the datasheets | Invents or guesses a price | Says so and routes to sales |

The other half of the pitch is ownership: the catalog is their data, in Excel, with a source for every value. Their
applications engineers can review and correct it, and the same pipeline runs again when a datasheet changes.

## Questions for the sales rep

Answers to these would change what we show on Thursday; please reply before the Tuesday dry run.

1. **Who leads on the call?** Is the Director of Applications Engineering the decision maker, or do the two sales
   people carry weight? This decides whether we lead with accuracy (engineering) or with lead capture and website
   conversion (sales).
2. **What questions do they actually get?** Can they share 10–20 real emails from distributors or customers? Running
   those live is far more convincing than our examples.
3. **How big is the full catalog?** About 20 datasheets here; is it hundreds of SKUs in production? This changes how we
   talk about onboarding time.
4. **Do they have data beyond datasheets?** Pricing, stock, lead times, application notes, compatibility matrices
   (which carrier fits which module). Price and availability were the one thing the demo could not answer.
5. **Where would the agent live?** Website chat widget, distributor portal, or an internal tool for their sales team
   first?
6. **Who is the generic chatbot vendor,** and what have they already shown? We can then run the same questions side by
   side.
7. **Any compliance limits?** For example, no answers about export-controlled parts, or legal review of what the agent
   may say about partner products.
8. **Should the agent recommend partner systems** (Aetina, Vecow, Seeed and others), or only NVIDIA modules?
   Marketplaces often have commercial rules about this.

## Assumptions

Where the brief didn't say, the demo assumes the following. Each can change after the rep's answers above.

- **The primary user is a website customer,** an engineer choosing hardware. Answers are written for them: answer
  first, a table, the page reference. The internal sales use is shown through the same queries.
- **The 20 datasheets are the whole truth.** The agent answers only from them, never from general knowledge, even
  where it "knows" a newer spec.
- **Empty means not stated.** If a datasheet doesn't mention HDMI, the agent says so; it doesn't say "no HDMI".
- **Active products are preferred.** End-of-life products are shown with a warning, not hidden, because distributors
  still support installed customers.
- **Prices and lead times belong to sales.** The only price in the datasheets is the $249 Jetson Orin Nano Super
  Developer Kit. The demo uses a placeholder address, sales@nvidia-marketplace.example, for hand-offs.
- **Partner systems are in scope.** The brief calls them part of the prospect's catalog, so the agent recommends them
  alongside NVIDIA modules.
- **English only,** text answers, and no customer login or saved history.
- **The model is swappable.** The demo runs on a free Groq model or on Claude with one setting; the production agent
  would run on Rapidflare's platform. The catalog and the answering rules carry over.

## Running the 30-minute call

| Minutes | Who | What |
| --- | --- | --- |
| 0–5 | Sales | Their problem in their words: repeat questions, customers emailing instead of choosing |
| 5–15 | FDE | Live demo: queries 3 (filter) and 4 (recommend) first, then 2 (compare) |
| 15–20 | FDE | Query 5 (price): the agent refuses to guess. Then open the Excel catalog and hover a cell to show its source page |
| 20–25 | Both | Their own question, typed live. Ask the Director for one |
| 25–30 | Sales | Why us vs the generic vendor (table above); next step: a pilot on their full catalog |

Before the call: open the live demo once so it is awake. Leave about a minute between questions on the free AI tier.

### Known limitations

- The demo covers the 20 supplied datasheets, not their full catalog.
- Some facts live only in summary text (Thor's PCIe Gen5, "pin-compatible" relations). The agent can quote them, but
  they aren't filterable yet.
- TOPS figures can't be made fully comparable: 11 of 15 don't state their basis.
- Answers are generated live, so wording varies between runs. The figures don't, because they come from the catalog;
  the free model is less polished than Claude.
