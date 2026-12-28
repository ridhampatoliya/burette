# Burette — Backend

AI process discovery. Phase 1 (skeleton + DB) + Phase 2 (synthetic data) done.

## Prerequisites
- Docker (Postgres + Redis)
- Python 3.12+

## Setup

```bash
cd backend

# 1. Start Postgres + Redis
docker compose up -d

# 2. Python env + deps
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 3. Config
cp .env.example .env        # defaults match docker-compose; edit if needed

# 4. Create tables from canonical schema.sql (repo root)
python -m scripts.init_db

# 5. Seed synthetic invoice-approval data (~165 events, known bottleneck)
python -m app.seed.synthetic

# 6. Run the API
uvicorn app.main:app --reload
```

Check it: `curl localhost:8000/health` → should report `companies` and `events` counts.

## Layout
```
app/
  main.py            # FastAPI + /health
  config.py          # env settings
  db.py              # asyncpg pool
  seed/synthetic.py  # fake invoice process w/ known bottleneck (= eval ground truth)
scripts/init_db.py   # apply ../schema.sql
docker-compose.yml   # postgres + redis
```

## Build order (next)
- Phase 3 — Claude client + prompt cache + Pydantic graph schema
- Phase 4 — discovery agent (events → process graph)
- **Phase 4.5 — eval harness (score graph vs synthetic ground truth)**
- Phase 5 — bottleneck agent
- Phase 6 — API routes
- Phase 7 — Redis queue (if needed)

## Notes
- `schema.sql` (repo root) is canonical DDL. SQLAlchemy ORM deferred — raw SQL for now, no drift.
- Synthetic data is also Phase 4.5 ground truth: we know the real process, so we can score the agent.
