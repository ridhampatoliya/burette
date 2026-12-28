# Burette

**Find the bottleneck in a business process, then automate the slowest manual step.**

Burette is two connected agents built on Claude:

1. **Process discovery.** It reads raw activity events (messages, documents, approvals, tool usage) and reconstructs the actual process as a graph: steps, owners, tools, hand-offs and wait times. It then ranks the steps worth automating by impact versus effort.
2. **Execution: procurement spend consolidation.** This is the first automation it ships. It takes the messy spend file a group purchasing organization (GPO) receives from a member, with tens of thousands of lines, inconsistent units of measure, part numbers sometimes missing and mixed price bases. It turns that into a cleaned, consolidated, supplier-routed working file plus per-supplier target-price files. An analyst does this job by hand over days.

All company data in this repo is **synthetic**.

## Architecture

```mermaid
flowchart LR
    subgraph Discovery
      E[(Activity events)] --> D[Discovery agent<br/>Claude, structured output]
      D --> G[Process graph<br/>steps · owners · waits]
      G --> B[Bottleneck agent<br/>top-3 automations + ROI]
    end
    subgraph Execution
      F[Member spend file<br/>.xlsx / .csv] --> C[Classifier]
      C --> M[Schema mapper<br/>cached per header layout]
      M --> P[Deterministic pass<br/>pandas: normalize, parse UoM,<br/>group by part # / description]
      P --> R[LLM reconcile<br/>small residue only]
      R --> W[Working file + target files<br/>live Excel formulas]
      W --> H{Analyst approval}
      H --> O[Supplier outreach drafts]
      K[(Correction catalog)] --> P
      H -. corrections .-> K
    end
```

### Design choices

- **Code for the bulk work, the LLM only for judgment.** Pandas collapses about 50K rows into a few hundred candidate groups with no LLM calls. Claude handles only what code can't: canonical names, categories, merging near-duplicates ("Glove S" vs "Gloves Small" with no part number), and units-per-box when the description doesn't say. Totals are then recomputed at **row level**, so merges and units the LLM supplied produce correct spend numbers.
- **Schema mapping is cached.** Every member sends a different column layout. The LLM maps a layout once, and the mapping is reused for free whenever the same header signature appears again.
- **Flagged, never silent.** Rows where the units were inferred, a currency isn't USD, or a match is ambiguous get flagged for review, and nothing goes out without analyst approval.
- **Accuracy improves with use.** Analyst corrections (e.g. confirmed units-per-pack) go into a catalog that the next run uses (`scripts/run_flywheel.py`).
- **Auditable output.** Generated workbooks use real Excel formulas (`=F*G`, `VLOOKUP` routing, `SUMIFS` summaries), not pasted values, so analysts can check every number.
- **Cost tracking.** Every agent run logs token usage and dollar cost, including prompt-cache reads and writes (the static system prompt is cached).

## Evaluation

The discovery agent is scored against synthetic scenarios with **known ground truth** (`app/seed/scenarios.py`):

| Scenario | What it tests |
|---|---|
| Invoice approval | Single known bottleneck |
| Employee onboarding | Multi-team hand-offs |
| Expense reports | **No bottleneck**: the agent must not invent one (false-positive test) |
| Freight, GPO sourcing | Domain-specific processes |

- **Rule-based scorer** (`app/eval/scorer.py`, no LLM, so it costs nothing to run): checks owners, step order, bottleneck location and timing, not label wording.
- **Hard eval** (`scripts/run_hard_eval.py`): runs each scenario on clean events and again on *messified* events (name variants, missing events, dropped fields; `app/eval/messify.py`), and reports the accuracy drop.
- **Consolidation ground truth**: `app/execution/raw_generator.py` generates messy procurement lines from known canonical products, so recovered prices and units can be checked exactly.

## Run it

```bash
# Backend: Postgres + Redis, API
cd backend
docker compose up -d
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # add ANTHROPIC_API_KEY
python -m scripts.init_db         # apply ../schema.sql
python -m app.seed.synthetic      # seed synthetic scenarios
uvicorn app.main:app --reload

# Frontend: process map, candidates, pre-processing runs
cd ../frontend
cp .env.example .env.local
npm install && npm run dev        # http://localhost:3000
```

Useful scripts (run from `backend/`):

| Command | What it does |
|---|---|
| `python -m scripts.run_eval` | Discovery eval across all scenarios |
| `python -m scripts.run_hard_eval 2` | Clean vs. messified accuracy, 2 runs each |
| `python -m scripts.run_preprocess` | Full pre-processing run on `samples/Keystone_Industrial_MRO_Spend_v2.xlsx` |
| `python -m scripts.run_watcher --demo` | Drop a generated file in `watch/inbox/` and watch the cleaned file appear |
| `python -m scripts.run_flywheel` | Two runs on the same file, before and after analyst corrections |

## Layout

```
backend/app/
  agents/        discovery + bottleneck agents
  claude/        client (structured output, cost tracking), prompts, schemas
  execution/     classifier, schema mapper, consolidation engine, pipeline,
                 preprocess (Excel builder), outreach, watcher, run service
  eval/          scorer, harness, messify
  seed/          synthetic scenarios with ground truth
frontend/        Next.js UI
docs/            static demo pages (before/after, execution workflow, product UX)
samples/         synthetic member spend files
schema.sql       canonical Postgres DDL
```

## Status

Prototype. Discovery runs on seeded synthetic events. The OAuth connectors for Slack and Google Workspace are designed (`docs/oauth-scopes.md`) but not built yet.
