# Sprint 6.3
Production CLI opts into execute/clarify/abstain. Legacy run() and E0–E4 remain for compatibility. Explicit YYYY-MM or month followed by year only; relative dates require clarification. Grounding checks date membership, not comparison order or full intent. No multi-turn state. Held-out benchmark has 100 new synthetic questions; some use repeated structures. Do not tune on it and still call it held-out. Document query relevance is not scored.

Run `python -m pytest tests/test_assistant_readiness.py tests/test_assistant_permissions.py -v` (permissions require RUN_DB_TESTS=1 and admin DATABASE_URL after migration and dbt build). SET ROLE tests effective table permissions, not login or tenant isolation.

Run `docker compose run --rm -T -v "$PWD/tests/assistant_benchmark:/benchmark:ro" --entrypoint python rag -m assistant_tools.readiness /benchmark/heldout.json`. No tools execute in evaluation. Review adversarial_execute_count, action/argument accuracy and latency. Results pending.
