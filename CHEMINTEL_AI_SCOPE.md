# CHEMINTEL AI — Initial Product Scope

**Status:** Prototype scope; initial pilot set to four chemicals  
**Purpose:** Define the working research prototype and longer-term product boundary.

## 1. Product statement

CHEMINTEL AI is a chemical commodity intelligence platform that brings together comparable price history, short-term price forecasts, market context, and source freshness for chemical commodities. Its long-term catalogue target is at least 120 commodities. The first release is a data-validated pilot; it will not claim complete or equally current coverage for all 120 commodities until sources have been verified.

## 2. Intended users and decisions

### Primary users

- Students, analysts, and commercial teams researching chemical markets.
- Procurement or sales users comparing price direction and market context.

### Intended decisions supported

- Understand a commodity's historical price movement and near-term outlook.
- Review reported production, trade, supply/demand context, and relevant news.
- Identify the source, definition, and freshness behind each displayed value.

The platform is an informational research aid. It does not make purchasing decisions or guarantee future prices.

## 3. Scope by release

### Working prototype and pilot

- A 143-chemical catalogue with four pilot commodities: caustic soda, soda ash, acetic acid, and methanol.
- Commodity search and an individual commodity profile.
- Monthly history from authorized imports or synthetic demonstration data; synthetic rows are visibly labeled and are never market evidence.
- A three-month forecast only when history and chronological holdout rules pass.
- Industry uses, major producer/supplier country, major buyer country, selected supply/demand indicators, and related geopolitical or market news where credible sources are available.
- Per-field source attribution, data period, last-updated timestamp, unit/currency, and a coverage or confidence label.
- Clear missing-data and stale-data states.
- Rule-based quote checking and reviewer approval, with optional local LLM field extraction and article-excerpt analysis.
- Statistical baselines compared with a scikit-learn Random Forest candidate for monthly-series forecasting.

### Long-term product target

- Expand toward 120+ commodities in reviewed batches.
- Add commodities only when their identity, price definition, source rights, data quality, and forecast readiness have been assessed.
- Coverage may differ by field and commodity; the product must represent this accurately.

## 4. Commodity data definition

Each commodity record should identify:

- Canonical name and common aliases.
- Grade, purity, or product specification where relevant.
- Identifier where a reliable identifier is available.
- Price unit and currency.
- Producer country and the metric used to call it “major” (for example, production or export share).
- Buyer country and the metric used to call it “major” (for example, import volume or value).
- Industry uses and their sources.
- Supply/demand indicators, including each indicator's unit, geography, source, and period.

Country rankings must state their basis. Production, exports, imports, and consumption are different measures and must not be presented as interchangeable.

## 5. Price and forecast definitions

### AI boundaries

- Deterministic rules decide quote comparability, outlier flags, approvals, and client-summary eligibility.
- A local language model may propose fields from supplier text or summarize a user-provided news excerpt. It cannot invent missing values, decide the reasonable price, approve output, or change a forecast.
- The Random Forest is a forecast candidate, not a default authority. It competes with simple baselines on a chronological holdout and is hidden if it fails the eligibility rules.
- Synthetic data exercises the interface and pipeline only. It must never be represented as observed market data or used in client decisions.

### Historical price

The preferred price concept is an EXW (Ex Works) price for a defined grade and location/benchmark in the selected producer country. Each series must record its source, quote date or period, currency, unit, and definition. Monthly values must use a documented aggregation rule. Original source values should remain traceable if normalized into a common unit or currency.

If a source does not provide a genuinely comparable EXW value, the platform must label the available benchmark accurately rather than silently presenting it as EXW.

### Forecast

- Horizon: next three monthly periods.
- Output: point estimate plus an uncertainty interval and model/data quality label.
- Display: observed prices and forecast values must be visually distinct.
- Eligibility: show forecasts only with 60 monthly observations from one definition, no gap longer than two months, data no more than three months old, at least 5% MAE improvement over a preselected naive baseline, and empirical interval coverage between 70% and 90%.
- Each forecast must include its generation date, model version, and evaluation status.

Forecasts are estimates, not guarantees or trading advice.

## 6. Freshness and “real time”

“Real time” is not a single service-wide promise. Different sources refresh at different rates. The product will show an update timestamp and expected cadence for every data area. The actual freshness target for prices, news, and trade/supply-demand information will be set after source review. A value that is delayed or stale must be marked as such rather than described as current.

## 7. Core user journey

1. User searches for or selects a chemical.
2. User sees a summary of price status, coverage, freshness, and key market indicators.
3. User reviews monthly history and, where eligible, the next three months of forecast with uncertainty.
4. User reviews uses, producer/buyer country context, supply/demand indicators, and related news.
5. User can inspect the source, definition, unit, period, and last update for each item.

## 8. In scope for the pilot

- Commodity catalogue and profile pages.
- Data ingestion and normalization for selected pilot sources.
- Source and license review for data displayed in the product.
- Historical price chart and eligible three-month forecast.
- Market context and news association where supported by sources.
- Data freshness, provenance, coverage, and quality indicators.
- Forecast backtesting and documented quality rules.

## 9. Out of scope for the pilot

- A claim that all 120+ commodities have complete, live EXW prices.
- Guaranteed price forecasts or automated buy/sell recommendations.
- Automated trading, procurement, or order execution.
- Unqualified claims of causation between news events and price changes.
- A universal supply/demand score unless its definition and validation are established.
- Fully automated ingestion from every source before its terms and reliability are checked.

## 10. Pilot acceptance criteria

The pilot is ready for user review when:

- Every pilot commodity has a documented identity and price definition.
- Every displayed value includes source, unit/period, and freshness information where applicable.
- Historical gaps, stale data, and unavailable fields are visible to users.
- Forecasts are shown only for eligible commodities and include uncertainty and validation context.
- Backtests compare candidate forecasts with simple baselines using chronological evaluation.
- Country rankings identify the metric and period used.
- News items have a source, publication date, and an explainable commodity/country association.
- Reviewers familiar with chemical markets can verify the interpretation of the displayed prices and indicators.

## 11. Current implementation decisions

These defaults let implementation proceed without recruiting interviewees:

1. **Pilot chemicals:** caustic soda, soda ash, acetic acid, and methanol; expand only after source and definition review.
2. **Geographic focus:** India first, with global context only where the source and HS mapping are clear.
3. **Price source strategy:** authorized quotes or sources with reuse rights; synthetic data for demos. No paid price feed is configured.
4. **Freshness:** per-source timestamps and cadences; no blanket real-time promise.
5. **Forecast rules:** the thresholds in section 5 are the current engineering defaults and are not user-validated.
6. **AI:** rules determine quote comparability and approval; Random Forest is one forecast candidate; optional Ollama local LLM only proposes extraction and article analysis.
7. **User audience:** researchers and commercial/procurement users; validation feedback can be gathered later but is not a build prerequisite.

## 12. Ongoing scope activity

Maintain the source register, inspect each import, and expand coverage only after source rights, data definitions, freshness, and forecast eligibility are known.
