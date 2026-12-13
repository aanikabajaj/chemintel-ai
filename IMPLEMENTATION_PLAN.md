# CHEMINTEL AI: Implementation Plan

Based on `CHEMINTEL_AI_Project_Plan.docx` (baseline 8 December 2026). Where it differs from `CHEMINTEL_AI_SCOPE.md`, this plan follows the .docx.

**Assumptions to correct if wrong:** 1–2 people, about 16 weeks, no paid data, an academic (MBA) prototype that runs on one laptop, India as the first geography. Numeric thresholds below are proposed defaults, not figures from the project plan.

## 1. What the analysis found

**Strengths**
- Evidence types (quote, index, trade unit value, news) are kept separate.
- The price checker is a clear differentiator, tied to a real problem (wrong prices sent to a client).
- "Insufficient data" and "no forecast" are valid outcomes.

**Gaps to resolve**

| Gap | Why it matters | Proposed resolution |
|---|---|---|
| No public EXW history | The forecast has no EXW series to predict | Forecast an index or trade unit value, labelled as such. Never label it a price quote. |
| WPI base change (2011–12 to 2022–23) | The older series may have stopped, and linking at item level may be unreliable | Check in week 2. This can change the pilot list. |
| Checker has no data without quotes | It is the main feature | Collect permitted quotes from week 1. Use clearly marked synthetic quotes for tests and demo only. |
| 8 phases and 7 modules | Too much for a small team | Use the priority tiers in section 2. |
| "Agent" is undefined | An LLM deciding comparability is hard to audit | The price decision remains rule-based. Optional local LLM functions only extract quote fields or analyze user-provided article excerpts; a person confirms output. |
| Thresholds have not been validated with more users | Rules still need real-world refinement | Proceed with clearly labeled, editable defaults. User interviews are optional follow-up and do not block implementation. |
| One interview (R01) | Cannot claim all segments share the same needs | Use R01 as an initial signal; treat product priorities as project-owner assumptions until optional feedback is available. |
| Scope draft says 10–15 chemicals, plan says 3–5 | Conflicting targets | Use 4: caustic soda, soda ash, acetic acid, methanol. |

## 2. Priority tiers

| Tier | Contents |
|---|---|
| **Must** | Catalogue, data store with lineage, quote upload, price checker, approval and audit, chemical profile with coverage and freshness labels |
| **Should** | Authorized index/trade history, baseline and Random Forest forecasts with chronological backtests, on-demand news timeline, stale and discrepancy alerts |
| **Could** | Buyer and seller scenarios, relationship map, extra forecast features |
| **Later** | Pricing for all 120+, licensed feeds, supplier concentration analysis |

If time runs short, cut from the bottom. The 120+ catalogue is a names-and-identifiers list with "Insufficient" coverage for non-pilot items.

## 3. Architecture

| Layer | Choice | Reason |
|---|---|---|
| Language | Python 3.13 (already installed) | One language for data, models and UI |
| Storage | SQLite through SQLAlchemy | No server; can move to PostgreSQL |
| Ingestion | `httpx`, `pandas`, `openpyxl` | Official files are mostly Excel or CSV |
| Validation | `pydantic` | Rejects malformed records at entry |
| Forecasting | Statistical baselines plus scikit-learn Random Forest | Compare ML to simple methods and show it only if holdout rules pass |
| Language model | Optional local Ollama HTTP API | No cloud API dependency; user chooses and installs a model |
| UI | Streamlit and Plotly | Fastest route to a working demo |
| Tests | `pytest` | Checker rules need fixed examples |

```
sources -> raw files (never edited) -> parsers -> normalized observations -> database
                                                                              |
                                   checker / forecast / news / alerts <-------+
                                                      |
                                                  Streamlit UI
```

```
chemintel/
  data/raw/            downloaded files, by source and date
  data/seed/           chemicals.csv, sources.csv, hs_map.csv
  src/chemintel/
    db/                models, migrations
    ingest/            one module per source
    normalize/         units, currency, dates
    checker/           rules, statistics, explanations
    forecast/          baselines, backtest, eligibility
    news/              fetch, dedupe, tag, optional local LLM analysis
    alerts/
    app/               Streamlit pages
  tests/
  docs/                data dictionary, source matrix, interviews
```

Keep checker and forecast logic out of the UI so it can be tested and reused.

## 4. Data model

| Table | Key fields |
|---|---|
| `chemical` | id, canonical_name, cas_number, category, grade, form, scope_notes |
| `alias` | chemical_id, alias |
| `hs_map` | chemical_id, hs_code, hs_revision, scope_note |
| `source` | id, name, url, evidence_type, cadence, licence_terms, redistribution_allowed |
| `raw_record` | id, source_id, file_path, sha256, retrieved_at |
| `quote` | chemical_id, grade, form, country, location, observed_on, price, currency, unit, incoterm, quantity, payment_terms, tax_included, raw_record_id |
| `series` / `series_point` | series type (index, trade_unit_value, production), definition, base, geography; period, value, published_on, retrieved_at, provisional |
| `fx_rate` | date, currency pair, rate, source |
| `news_event` | title, url, published_at, event_type, countries, chemicals, confidence, duplicate_of |
| `check_run` | inputs, rule_version, included, excluded with reasons, statistics, warnings |
| `approval` | check_run_id, approved_value, reviewer, decision, override_reason, timestamp |

Rules:
- Quotes and series live in separate tables, so an index cannot enter a quote average.
- Store the original value, unit and currency beside the normalized ones.
- Corrections add a new row that supersedes the old one. Nothing is overwritten.

## 5. Price checker

**Steps**
1. Validate required fields. Missing fields exclude the quote, with a reason.
2. Match hard fields: chemical, grade, form (solid or solution and concentration), Incoterm, country or location.
3. Normalize unit and currency, using the FX rate on the observation date. Record each conversion.
4. Check freshness, quantity band, payment terms and tax treatment.
5. Compute count, median and range for comparable quotes only.
6. Flag outliers and show every exclusion.
7. Send to a reviewer to approve, reject or override with a reason.

**Default rules**

| Rule | Default |
|---|---|
| Stale quote | Older than 15 days: warn. Older than 30 days: exclude. |
| Minimum comparable quotes | 3 for a median; with 1–2, list them only |
| Outlier | More than 10% from the median; flag, do not delete |
| Incoterm mismatch | Separate group, no conversion |
| Low quote | Review flag, never auto-selected |

Keep thresholds in a config file and record the version on each check.

**Test cases to write first**
- Four matching quotes give a median and range.
- An EXW and CIF mix gives two groups with an explanation.
- Per-kg and per-tonne quotes normalize correctly.
- Caustic soda solid and solution are not compared.
- A missing currency is excluded.
- A stale quote is excluded.
- One quote far below the others is flagged.
- Fewer than 3 quotes gives no median.
- A client-facing export without approval is blocked.
- An expired approval cannot be exported.
- Any change after approval requires approval again.
- The client summary matches the approved record in every field.

**Client output safeguards**

These cover errors that happen after a correct comparison, in response to R01's report that wrong prices and information were sent to a client.
- Generate the client-ready summary directly from the approved record, so nothing is retyped.
- Show grade, form, unit, currency, Incoterm, location and price date with every price.
- Give each approval an expiry date (default 7 days, and never beyond the point where a supporting quote turns stale).
- Lock the approved record. A change creates a new version that needs its own approval.
- Include only sourced statements in other information sent to the client, and have the reviewer approve them with the price.

The system cannot stop someone retyping a figure outside it. Ask R01 how the error happened, then revisit these rules.

## 6. Forecasting

**Target:** one monthly series per chemical (index or trade unit value). Output is in that series' units.

**Models:** naïve, seasonal naïve, drift, exponential smoothing, damped/seasonal trend, and a scikit-learn Random Forest using lag, rolling-level, and seasonal features. Keep the Random Forest as a candidate; chronological holdout rules decide whether it is shown.

**Backtest:** rolling origin, first training window of 36 months, horizons 1, 2 and 3 scored separately. Hold back the last 6–12 months from model selection as a final check, and report that this sample is small.

**Eligibility (all required)**
- At least 60 monthly points from one definition and base
- No gap longer than 2 months
- Latest point no more than 3 months old
- Error (MAE) at least 5% below the best naïve baseline at that horizon
- 80% intervals contain 70–90% of actual values in the backtest

If any rule fails, show history and the reason there is no forecast.

**Language model:** Ollama-compatible local model only. It may extract fields from supplier text and analyze an excerpt pasted by the user. Unknown fields remain blank. It cannot compare prices, choose a reasonable price, approve a quote, or change a forecast. The user reviews output before saving or sharing it.

## 7. Schedule

Implementation does not depend on recruiting interviewees. Continue from the existing prototype using the sequence below; user feedback can refine it later.

| Weeks | Work | Exit check |
|---|---|---|
| 1–2 | Source and terms audit; pilot definitions; empty default database; quote workflow | **Gate A:** every displayed data type has a definition, source and permission status |
| 3 | Catalogue cleanup, source register, data dictionary | Registry and coverage labels are clear |
| 4–6 | Authorized data import, normalization, quote entry and provenance | Each value traces to its source; import does not create duplicate observations |
| 7–9 | Checker, reviewer approval, client summary and audit | **Gate B:** representative quote scenarios complete without mixing grades or delivery terms |
| 10–11 | Forecast baselines and backtests | **Gate C:** forecasts appear only when the defined data and accuracy rules pass |
| 12 | On-demand news retrieval, deduplication, keyword tagging; sourced profiles | Every headline links to its original; retrieval time and date meaning are clear |
| 13–14 | UI, coverage states, alerts and scenarios | One end-to-end workflow runs on authorized inputs |
| 15 | Optional user tasks and fixes | Feedback recorded if available; absence does not block the build |
| 16 | Report, demo, limitations and roadmap | Deliverable explains data and model limitations plainly |

Build a thin UI for the checker in week 7 so users can react early. Write report sections as each gate passes.

This plan assumes one project owner can proceed independently. Interviews and additional reviewers are useful later, but are not prerequisites.

## 8. Sources

| Data | Source | Check before use |
|---|---|---|
| Price index | Office of the Economic Adviser WPI | Current item coverage, base year, provisional months |
| Trade | A permitted trade source; UN Comtrade only after written permission for the intended use | Terms, scope, mapping, cadence and missing months |
| Production | Department of Chemicals reports | Format, continuity |
| FX | Reserve Bank of India reference rates or similar | Terms of use |
| News | GDELT, then the original story | Relevance, duplicates; do not store full articles without rights |
| Quotes | User-authorized uploads | Written permission, supplier anonymization |

## 9. UI pages

1. **Overview:** pilot chemicals with coverage, freshness and open alerts
2. **Chemical profile:** identity, uses, countries (with ranking metric), series charts, forecast, news
3. **Price check:** upload or enter quotes, see groups, exclusions, statistics
4. **Review queue:** approve or override, audit history
5. **Scenarios:** separate buyer and seller views with visible assumptions
6. **Sources:** terms, cadence, last successful update

## 10. Risks

| Risk | Response |
|---|---|
| No current item-level index | Use trade unit values, or swap the chemical at Gate A |
| No real quotes obtained | Demonstrate with marked synthetic data and state the limitation |
| No forecast beats naïve | Report it as a finding; show history only |
| No user interviews | Proceed with stated assumptions and the R01 signal; mark thresholds unvalidated and invite feedback later |
| Scope grows | Hold to the tiers; new ideas go to the roadmap |

## 11. First two weeks

- [ ] Confirm deadline, team size and marking criteria
- [ ] Keep the default local database free of data without confirmed usage rights
- [ ] Confirm WPI coverage and permission before importing a series
- [ ] Use quote entry with authorized user-provided quotations; do not present them as market-wide prices
- [ ] Use on-demand GDELT headlines as discovery context, with links to originals
- [ ] Create the repository, seed CSV files and first checker tests
