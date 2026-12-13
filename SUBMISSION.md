# CHEMINTEL AI: submission notes

| What | Where |
|---|---|
| Report (editable) | https://claude.ai/artifact/Y15Ss6xCVxfPFUAuNwY46j |
| Run the app | `README.md` |
| Demo script | `docs/demo_script.md` |
| Demo with mock data | `.venv\Scripts\python run_mock.py` |
| Data quality and terms of use | `docs/data_report.md` |
| Forecast backtest report | `docs/forecast_report.md` |
| Interview notes | `docs/interviews.md` |
| Testing sheet and outreach drafts | `docs/user_testing.md`, `docs/outreach_drafts.md` |
| Tests | Existing suite: `.venv\Scripts\python -m unittest discover tests` (80 passed on the earlier baseline; rerun after the current ML/LLM changes) |

Before submitting
- Do not include `data/raw/` (UN Comtrade's license restricts sharing downloaded data), `data/users.json`, or `.venv/`.
- Add your name, institution and date to the report.
- Be explicit that the quotes are invented and user testing was not done.
