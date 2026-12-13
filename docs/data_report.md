# Trade data quality: India imports, UN Comtrade

Downloaded 8 December 2026 for October 2021 to September 2026. Values are CIF import unit values in USD per tonne, not price quotes.

| Product (HS code) | Months stored | State |
|---|---|---|
| Caustic soda, solid (281511) | 59 | One extreme value (2025-10) |
| Caustic soda, solution (281512) | 59 | Very erratic; cause not yet known |
| Soda ash (283620) | 59 | No extreme values |
| Acetic acid (291521) | 59 | Completed 9 December 2026 |
| Methanol (290511) | 59 | Completed 9 December 2026 |

All series run from 2021-10 to 2026-08.

Notes
- Weight comes from `netWgt`, or from the quantity in kg when that is empty. Of 116 replies with both, 4 differ by more than 1%; `netWgt` is used for those.
- No data was returned for September 2026.
- Extreme values are kept as reported. Decide how to treat them before forecasting.
- The latest month (August 2026) is older than the plan's 3-month freshness rule for forecasts. Review that rule for trade data.
- **Terms of use (UN Comtrade).** The [license agreement](https://comtrade.un.org/en/license-agreement) (section 5) says that, except as permitted by applicable law, copying, automated browsing or downloading, redistribution or publication of the material is prohibited without the prior written permission of the United Nations. The scripts here downloaded the data automatically, so written permission should be requested (draft in `docs/outreach_drafts.md`). Until it is granted: do not run `fetch_trade.py` or `fetch_suppliers.py` again, do not share the saved files in `data/raw/`, and say so in the report.
- **Terms of use (GDELT).** [GDELT](https://gdeltproject.org/about.html) allows unrestricted use and redistribution but requires a citation to the GDELT Project with a link to https://www.gdeltproject.org/.
