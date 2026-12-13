# Forecast backtest report

**Historical report only.** This was generated before the current ML and holdout-selection changes from a local UN Comtrade dataset whose reuse is blocked pending written permission. Do not distribute the underlying dataset or use these old scores as current model validation. The clean app starts without this data; regenerate a report only from an authorized dataset.

Generated 2026-12-13. Series: India CIF import unit value, USD per tonne (not a price quote).

Method: rolling origin from month 36; the model is chosen before the last 12 months and scored on them, against the better of the two naive forecasts. Months more than 3x from the previous 12-month median are replaced for modelling and not scored.

## Caustic soda, solid (HS 281511)

59 months, 2021-10 to 2026-08.
Months not scored: 2025-10.

| Months ahead | Model | Error | Naive error | Improvement | Range held | Tests | Accuracy rules |
|---|---|---|---|---|---|---|---|
| 1 | seasonal trend | 384.6 | 162.2 (naive) | -137% | 45% | 11 | does not beat the naive forecast by 5%; 80% range held 45% of actuals |
| 2 | seasonal trend | 412.4 | 137.6 (naive) | -200% | 45% | 11 | does not beat the naive forecast by 5%; 80% range held 45% of actuals |
| 3 | seasonal trend | 438.2 | 180.6 (naive) | -143% | 36% | 11 | does not beat the naive forecast by 5%; 80% range held 36% of actuals |

**No forecast shown:** latest data is 4 months old (limit 3).

## Soda ash (HS 283620)

59 months, 2021-10 to 2026-08.
Months not scored: none.

| Months ahead | Model | Error | Naive error | Improvement | Range held | Tests | Accuracy rules |
|---|---|---|---|---|---|---|---|
| 1 | smoothing | 11.4 | 11.7 (naive) | +2% | 83% | 12 | does not beat the naive forecast by 5% |
| 2 | smoothing | 13.5 | 13.7 (naive) | +2% | 83% | 12 | does not beat the naive forecast by 5% |
| 3 | smoothing | 14.0 | 14.3 (naive) | +2% | 58% | 12 | does not beat the naive forecast by 5%; 80% range held 58% of actuals |

**No forecast shown:** latest data is 4 months old (limit 3).

## Acetic acid (HS 291521)

59 months, 2021-10 to 2026-08.
Months not scored: none.

| Months ahead | Model | Error | Naive error | Improvement | Range held | Tests | Accuracy rules |
|---|---|---|---|---|---|---|---|
| 1 | drift | 34.0 | 30.7 (naive) | -11% | 33% | 12 | does not beat the naive forecast by 5%; 80% range held 33% of actuals |
| 2 | drift | 55.7 | 49.4 (naive) | -13% | 42% | 12 | does not beat the naive forecast by 5%; 80% range held 42% of actuals |
| 3 | smoothing | 59.1 | 59.1 (naive) | +0% | 50% | 12 | does not beat the naive forecast by 5%; 80% range held 50% of actuals |

**No forecast shown:** latest data is 4 months old (limit 3).

## Methanol (HS 290511)

59 months, 2021-10 to 2026-08.
Months not scored: none.

| Months ahead | Model | Error | Naive error | Improvement | Range held | Tests | Accuracy rules |
|---|---|---|---|---|---|---|---|
| 1 | drift | 56.9 | 56.3 (naive) | -1% | 42% | 12 | does not beat the naive forecast by 5%; 80% range held 42% of actuals |
| 2 | seasonal trend | 115.6 | 91.5 (naive) | -26% | 50% | 12 | does not beat the naive forecast by 5%; 80% range held 50% of actuals |
| 3 | seasonal trend | 121.6 | 119.3 (naive) | -2% | 50% | 12 | does not beat the naive forecast by 5%; 80% range held 50% of actuals |

**No forecast shown:** latest data is 4 months old (limit 3).
