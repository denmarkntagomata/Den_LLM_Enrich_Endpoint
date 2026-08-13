# Den LLM Enrich Endpoint

FlyRank AI Internship — Backend AI Engineering Track · Week 6/7 · A17 — Put an LLM Behind Your API
Author: Denmark Tagomata

## What this endpoint does

`POST /enrich` takes one scraped book record (from [Den_Polite_Scraper](https://github.com/denmarkntagomata/Den_Polite_Scraper)) and returns a category, a one-sentence summary, and a list of data-quality flags — turning something a human would otherwise eyeball record-by-record into a single, schema-checked API call. It is not a chatbot: one request in, one structured JSON answer out, every time, in the same shape.

## Try it (copy-pasteable)

```bash
curl -X POST http://127.0.0.1:8000/enrich \
  -H "Content-Type: application/json" \
  -d '{"title": "A Light in the Attic", "description": "A classic collection of poetry and drawings.", "price_gbp": 51.77, "rating_text": "Three"}'
```

Expected response shape:

```json
{
  "category": "poetry",
  "summary": "A classic illustrated poetry collection blending humor and imagination.",
  "quality_flags": ["price_outlier"],
  "confidence": 0.9
}
```

A broken request:

```bash
curl -X POST http://127.0.0.1:8000/enrich \
  -H "Content-Type: application/json" \
  -d '{"title": "X", "price_gbp": "not a number", "rating_text": "Three"}'
```

Returns `400` naming the exact field: `{"error": "price_gbp", "message": "Input should be a valid number..."}`. No model call is made for invalid input.

## Job card

See [`JOB-CARD.md`](JOB-CARD.md) — input/output shape, closed lists, "must never" rules, and when-unsure behavior, written before any code.

## Provider & environment variables

Built against **OpenRouter** (free tier, no credit card) using the `openai` client library pointed at a different base URL — the same three environment variables also work unchanged against **Ollama** running locally:

| Variable | OpenRouter value | Ollama value |
|---|---|---|
| `LLM_BASE_URL` | `https://openrouter.ai/api/v1` | `http://localhost:11434/v1/` |
| `LLM_API_KEY` | your real OpenRouter key | the literal string `ollama` |
| `LLM_MODEL` | `openrouter/free` | `gemma3:1b` |

Copy `.env.example` to `.env` and fill in real values. `.env` is git-ignored; `.env.example` is committed with no real values.

## Setup & run

```bash
pip install -r requirements.txt
cp .env.example .env   # then fill in your real key
uvicorn src.main:app --reload
```

Server runs at `http://127.0.0.1:8000`.

## Trustworthiness — what makes this more than "call the model and hope"

- **Input validation before any model call** (`src/routes/enrich.py`) — wrong type, missing field, or invalid enum returns `400` naming the field, at zero cost.
- **Output schema in code** (`src/llm/schema.py`, Pydantic) — `category` and `quality_flags` are closed enums, `confidence` is bounded 0–1. Nothing reaches the caller unchecked.
- **Prompt is a versioned file** (`src/prompts/enrich-v1.md`), not a string buried in a route handler.
- **Parse → validate → repair once → quarantine** (`src/llm/parse.py`) — code-fence stripping, one repair retry with the model's own error handed back to it, and a clean `422` plus a `logs/quarantine.jsonl` line if it still fails. Raw model text is never returned to the caller, on success or failure.
- **Real timeout**: 30 seconds (`LLM_TIMEOUT_SECONDS`), not the SDK's 10-minute default.
- **Retry policy** (`src/llm/client.py`): retries on timeout, `429`, and `5xx` with exponential backoff + jitter, obeying `Retry-After` when present. **Never** retries `400`/`401`/`403` — verified in testing that a bad key fails after exactly 1 call, not 3.
- **Cost log**: every call appends a structured line to `logs/costs.jsonl` (prompt version, model, token counts, duration, repair count) and prints the same line to stdout.
- **Kill switch**: `LLM_ENABLED=false` skips the model entirely and returns a deterministic fallback (`category: other`, `confidence: 0.0`) — verified working, zero model calls.
- **Stub mode**: `LLM_STUB=1` returns a fixed schema-valid response for development without spending any quota — used throughout this build to avoid burning API calls on typos.

## Testing done

**8 unit tests, all passing** (`pytest tests/ -v`) — stub mode, missing/wrong-type/invalid-enum inputs all return 400, repair-retry succeeds on a fixable error, quarantine fires correctly when both attempts fail, code-fence stripping, and confirmation that raw model text never leaks into a 422 response body.

**Retry policy manually verified** with a mocked 401: exactly 1 call made, no retries — confirms the "never retry auth errors" rule actually holds, not just that it's written down.

**Eval harness verified structurally** (`evals/run_eval.py` against a running server in stub mode) — the scoring script itself works end-to-end. **The real eval score against a live model has not yet been run** — see "What I'd fix with another day" below.

## Eval set

8 hand-labeled cases in `evals/cases.json`, covering: typical fiction/nonfiction/reference cases, a price-outlier case (both high and low), a low-rating case, an ambiguous case with a missing description (should hit the when-unsure rule), and a prompt-injection attempt embedded in the description field.

Run: `python evals/run_eval.py` against a running server.

**Real eval score: not yet recorded** — requires a live OpenRouter or Ollama key, which this build environment doesn't have access to. This is the one honest gap in this submission (see below).

## What I'd fix with another day

- **Run the real eval.** Everything downstream of the model call (schema, retries, quarantine, kill switch) is tested and proven. The one thing I could not test in my build environment is an actual live model response, since I don't have network access to an LLM provider from where I built this. This needs to be run once locally with a real OpenRouter key before the eval score in this README is real instead of structural.
- **Prompt injection defense is currently just "hope the prompt's rules hold."** Case 8 in the eval set tests this, but I haven't yet applied the OWASP-recommended mitigations (keeping untrusted content strictly in the user message — already done — and JSON-encoding it more defensively).
- **Cost estimate at scale** — I have the per-call logging in place but haven't yet run enough real calls to write a credible "cost per 10,000 requests" line.
