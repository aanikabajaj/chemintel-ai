# Demo script (about 8 minutes, mock data)

Start: `.venv\Scripts\python run_mock.py`, open http://localhost:8503, type your name in the sidebar. Say at the start: **all figures are invented (mock data).** No real trade data is used in this demo.

1. **Problem (30 s).** A client was sent a wrong price: mistyped, outdated, or the wrong grade or unit.
2. **Price agent: read a message (1 min).** Click **Read with rules**. Fields are extracted from the synthetic supplier message. Point out assumptions and require a country when one is missing. Optionally show **Extract with local LLM** when Ollama and a model are configured. Give it a quote reference and review before saving.
3. **Price agent: check before sending (1.5 min).** In the price box try `42250` per t (OK), then `4225` (BLOCK: a digit may be missing), then `42.25` per t (BLOCK: looks like a per-kg price), then `34000` (REVIEW).
4. **Compare and approve (1.5 min).** Tab 2, Compare quotes: groups by delivery terms, an outlier warning, excluded stale and no-currency quotes. Approve the median.
5. **Client summary (45 s).** Tab 3. Generated from the approved record; marked as synthetic.
6. **Cancelled approval (30 s).** Tab 1, correct one supporting price, try the summary again: blocked.
7. **Market history (1 min).** Caustic soda shows a forecast with 80% ranges. Switch to methanol: **no forecast**, because it does not beat "same as last month". Say that on the real downloaded data no product passed.
8. **Overview, Profiles, News, Scenarios (1 min).** Alerts with rule and evidence, mock headlines, buyer and seller calculators. Supplier rankings are withheld until an authorized data source is configured.
9. **Close (30 s).** Built and tested with mock data. Future work: real quotes, official series, user testing.

## Likely questions
- **Is the agent AI?** Price comparison and approval are rule-based and auditable. A local LLM is optional for extraction and article-excerpt analysis; its suggestions require review.
- **Is the forecast real?** No. The mock series were built with trend and season so the screen can be shown. On real import data no product passed the rules.
- **Real data?** No real market figures are used in this mock demo. The default app starts with an empty database for authorized user-provided data.
