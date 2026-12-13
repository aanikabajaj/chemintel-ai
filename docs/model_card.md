# CHEMINTEL AI model and data card

## Current implementation

| Component | Method | Inputs | Output | Gate / human role |
|---|---|---|---|---|
| Quote comparison | Deterministic matching, unit conversion, median/range and outlier rules | User-entered or authorized supplier quotes | Comparable groups, exclusions, review flags | Reviewer approves before client summary |
| Message extraction | Regex rules, with optional Ollama local LLM suggestions | Supplier text pasted by a user | Candidate chemical, grade, form, date, price and terms | User confirms every field; missing fields stay blank |
| Forecast | Naive baselines, smoothing/trend baselines, optional scikit-learn Random Forest | One target monthly series; optionally selected monthly context series | 1–3 month estimates plus empirical interval | Five years of monthly values, freshness, gap and chronological backtest thresholds |
| News tags | Explainable keyword rules; optional local LLM excerpt analysis | GDELT headline or user-provided excerpt | Commodity/event tags and a cautious summary | Open original article; LLM output is unverified and never changes price/forecast |

## Forecasting design

The univariate ML candidate uses lagged observations, 3/6/12-month rolling means, and calendar season features. Users may additionally select fresh monthly supply, demand, FX or index series as context. The contextual candidate uses each feature's latest known value, trailing 3/12-month averages, and the age of its latest observation. At each rolling origin, context is truncated to observations available by that point; later data is never used to score earlier forecasts. Context is optional and univariate models remain available. News text is not a numeric model feature.

For each horizon, candidates are compared using rolling-origin validation. The final 12 months are held out from candidate and baseline selection. The baseline comparator is also selected before the holdout, preventing the held-out period from influencing model choice. A candidate is shown only when it improves MAE by at least 5% over that selected naive baseline and its empirical 80% interval covers 70–90% of holdout observations.

At least 60 monthly target observations are required. Context series need at least 24 overlapping monthly observations and must be fresh with limited gaps. Context features are optional; data quality and comparability still depend on the user selecting sources with aligned definitions, geography and units. Series with missing months, stale observations, mixed units or inconsistent definitions should not be forecast. Observations flagged as extreme are not silently deleted; the existing model cleaning step records skipped points and uses past-only values. Forecasts cannot predict geopolitical shocks, shutdowns or sudden policy changes.

## Language-model design

The LLM integration is optional and local-only. The app calls an Ollama API on a loopback address; non-loopback endpoints are rejected. The model name is supplied by the user through `OLLAMA_MODEL`. The project does not bundle model weights, select a model license for the user, or send data to a cloud LLM. No model call occurs unless a user presses an LLM action.

The model receives a supplier message or article excerpt as untrusted input, is prompted to return structured JSON, and does not receive credentials or tools. It can still make extraction or summarization mistakes. Its suggestions are displayed for human review and do not directly approve a quote, set a reasonable price, produce a client summary, or alter a forecast. Only paste source text you are allowed to process.

## Data and evaluation status

- The demonstration database uses synthetic values and must remain marked MOCK.
- The normal database starts empty. It contains no verified current EXW series.
- User-imported inputs retain their source string, period and unit; the import screen reports gaps and possible outliers without silently correcting them.
- UN Comtrade downloads already present in the workspace are not part of the default app or mock demo and remain restricted pending written permission.
- No real-data forecast has been evaluated in this clean configuration. An eligible mock forecast demonstrates software behavior only, not market accuracy.
- Statistical and ML thresholds are engineering defaults, not validated with procurement users.

## Intended use and prohibited interpretation

Use the system as a research and quote-review aid. Do not treat an index or trade unit value as an EXW spot price, infer missing prices from a forecast, or use synthetic values in a real commercial decision. A user or reviewer must verify source terms, product grade, geography, units and delivery terms.
