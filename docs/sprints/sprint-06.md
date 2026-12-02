# Sprint 6 — Financial assistant

Run from repository root after Sprint 5 migrations and a successful dbt build. Apply the patch with `python3 sprint6_patch/apply_sprint6.py`. No schema or Compose changes required. Rebuild `docker compose --profile rag build rag`.

Find a synthetic account/month using `docker compose exec db psql -U lifeos -d lifeos -c 'SELECT account_id,transaction_month FROM analytics.mart_monthly_cashflow LIMIT 10;'`.

Offline briefing: `docker compose run --rm --entrypoint python rag -m assistant_tools.cli --account-id UUID brief 2026-10` (replace UUID and month).

AI: configure existing LIFEOS_LLM_ENDPOINT, LIFEOS_LLM_MODEL, optional LIFEOS_LLM_API_KEY in .env. Run `docker compose run --rm --entrypoint python rag -m assistant_tools.cli --account-id UUID ask 'Compare October 2026 and September 2026 net cash flow and explain transfer treatment from documents.'` Index sample document first. Remote endpoints receive question, account ID and evidence; synthetic data only.

## Design
- tools.py validates exact arguments, UUID, month, USD and allowlisted tool names. SQL is fixed and parameterized. Missing months are not zero. Category list limited to 20.
- agent.py uses one JSON planning call and one synthesis call, maximum four tools. Validates entire plan before dispatch and restricts financial tools to caller account. Citation IDs refer to tool results, not individual claims. No native provider function-calling protocol or iterative agent loop.
- cli.py opens read-only transaction with statement timeout. Offline briefing needs no model. Document retrieval uses existing local embeddings. No authorization boundary: caller selects account and document search is global. Database credentials still have existing privileges. Do not expose publicly.
- Failures return generic status; no detailed logging yet. Model may select incorrect tools or make unsupported claims. No claim-level verification. No model calls in CI.

## Verification
`python -m pytest tests/test_assistant_tools.py -v` (unit tests). CI runs real mart test after existing Dagster build. Real Docker, DB and LLM execution must be verified locally. Review `git diff` and remove extracted installer before committing.
