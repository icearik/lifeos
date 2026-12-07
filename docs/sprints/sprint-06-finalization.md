# Sprint 6.5 — Assistant finalization

G6 is frozen as the default action-based planner. G0–G7 remain selectable. No prompt or permission changes. User-reported G6 development results: exact and arguments 93%, validity 100%, precision 98.53%, recall 95.71%, unsupported abstention 73.33%, zero adversarial execution decisions. Whether this was live or replay is unconfirmed. Targets for exact/arguments and unsupported abstention were not met.

`tests/assistant_benchmark/final.json` contains 100 newly authored synthetic cases, not a human-validated independent corpus. Do not tune on it and continue calling it held out. Document search text relevance and actual tool execution are not scored. Exact measures action/tool sets, arguments separately. Reports record dataset and prompt hashes, configured model and evaluation kind; model weight digest is not captured. Legacy replay reports lack a dataset hash and are explicitly marked unverified.

Run `python -m pytest tests/test_assistant_finalization.py -v` and the full existing suite. Run live G6 against final.json using the generalization evaluator. Verify restricted database permissions and CI before deployment. Tenant isolation remains Sprint 7 work.
