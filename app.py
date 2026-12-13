"""Price-check screen. Run with: streamlit run app.py"""

import csv
import io
import os
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import altair as alt
import streamlit as st

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from chemintel import agent, alerts, auth, forecast, language_model, mock, preprocess, scenarios, store
from chemintel.ingest import gdelt, series_csv
from chemintel.approval import ApprovalError
from chemintel.checker import PER_TONNE, Quote, check, load_quotes

TODAY = date.today()  # not selectable, so old quotes cannot be made to look fresh
MOCK = os.environ.get("CHEMINTEL_MOCK") == "1"  # set by run_mock.py

st.set_page_config(page_title="CHEMINTEL AI - Price check", layout="wide")
st.title("CHEMINTEL AI: price check")
if MOCK:
    st.error("MOCK DATA: the quotes, series and headlines here are invented for demonstration. "
             "Do not use any figure for a real decision.")
st.caption("The price checker uses auditable rules. Monthly forecasts compare statistical "
           "baselines with an optional Random Forest ML model. Local Ollama LLM tools are "
           "optional and require a model installed on this computer.")

with open(ROOT / "data/seed/chemicals.csv", newline="", encoding="utf-8") as handle:
    CHEMICALS = {r["id"]: r["canonical_name"] for r in csv.DictReader(handle)}


@st.cache_resource
def database(path):
    return store.connect(path)


try:
    # Start with an empty local store: old local databases may contain data
    # whose terms have not been cleared for reuse.
    db = database(os.environ.get("CHEMINTEL_DB", str(ROOT / "data/chemintel_public.db")))
    db.verify()
except store.TamperError as error:
    st.error(f"Records failed the integrity check: {error}. "
             "Nothing can be added or approved until this is investigated.")
    st.stop()

@st.cache_resource
def accounts(path):
    return auth.Users(path)


users = accounts(str(auth.default_path()))
if users.any():
    # accounts exist: the name on every entry and approval is a verified login
    if "user" not in st.session_state:
        with st.sidebar.form("login"):
            login_name = st.text_input("Name")
            login_password = st.text_input("Password", type="password")
            if st.form_submit_button("Sign in"):
                try:
                    found = users.check(login_name, login_password)
                except PermissionError as error:
                    st.error(str(error))
                else:
                    if found:
                        st.session_state["user"] = found
                        st.rerun()
                    st.error("Name or password is wrong.")
    user = st.session_state.get("user", "")
    if user:
        st.sidebar.write(f"Signed in as **{user}**")
        if st.sidebar.button("Sign out"):
            del st.session_state["user"]
            st.rerun()
else:
    user = st.sidebar.text_input("Your name", help="Recorded on entries and approvals").strip()
    st.sidebar.warning("Open mode: names are not verified. Create accounts with add_user.py.")
can_review = not users.any() or users.role(user) == "reviewer"
if user and not can_review:
    st.sidebar.info("Data-entry role: approving and exporting are for reviewers.")
st.sidebar.write(f"Date: {TODAY}")
st.sidebar.success("Audit records intact")
if not user:
    st.info("Sign in (or enter your name) in the sidebar to add quotes or approve prices.")

notice = st.empty()  # always present, so a message does not move the tabs and reset them
if message := st.session_state.pop("message", None):
    notice.success(message)


def done(message):
    """Data changed: any open comparison is out of date."""
    st.session_state.pop("run", None)
    st.session_state["message"] = message
    st.rerun()


def to_csv(rows):
    out = io.StringIO()
    if rows:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        for row in rows:
            # stop spreadsheet programs running typed text as a formula
            writer.writerow({k: f"'{v}" if str(v).startswith(("=", "+", "@")) else v
                             for k, v in row.items()})
    return out.getvalue()


def parse(text):
    try:
        return Decimal(text.replace(",", "").strip())
    except InvalidOperation:
        return None


SERIES = {"281511": "Caustic soda, solid", "281512": "Caustic soda, solution",
          "283620": "Soda ash", "291521": "Acetic acid", "290511": "Methanol"}
CHEMICAL_BY_HS = {"281511": "caustic_soda", "281512": "caustic_soda",
                 "283620": "soda_ash", "291521": "acetic_acid", "290511": "methanol"}


@st.cache_data
def forecast_results(points, today, context_points=None):
    """(problems with the data, backtest result per horizon)."""
    values = forecast.monthly(points)
    exogenous = {}
    if context_points:
        first = forecast.month_index(min(points))
        periods = [forecast.month_name(first + i) for i in range(len(values))]
        exogenous = {name: [float(data[p]["value"]) if p in data else None for p in periods]
                     for name, data in context_points.items()}
    results = forecast.backtest(values, exogenous=exogenous or None) \
        if len(values) >= forecast.MIN_POINTS else []
    return forecast.data_problems(points, today), results


def monthly_context_candidates(target_id, target_points, chemical_id=None):
    """Find fresh monthly series with enough overlap to serve as optional ML context."""
    target_periods = set(target_points)
    candidates = {}
    ids = sorted({row["series_id"] for row in db.rows(store.point_table)})
    for series_id in ids:
        if series_id == target_id or not series_id.startswith(("indicator:", "wpi:", "price_index:")):
            continue
        if chemical_id and chemical_id not in series_id and not series_id.startswith("indicator:all:"):
            continue
        data = store.series(db, series_id)
        if not data or any(len(period) != 7 for period in data):
            continue
        overlap = target_periods & set(data)
        if len(overlap) < 24:
            continue
        if forecast.month_index(max(data)) < TODAY.year * 12 + TODAY.month - 1 - forecast.MAX_AGE_MONTHS:
            continue
        values = forecast.monthly({period: float(row["value"]) for period, row in data.items()})
        longest = gap = 0
        for value in values:
            gap = gap + 1 if value is None else 0
            longest = max(longest, gap)
        if longest <= forecast.MAX_GAP:
            candidates[series_id] = data
    return candidates


overview_tab, agent_tab, profile_tab, quotes_tab, check_tab, client_tab, market_tab, news_tab, scenario_tab, catalogue_tab = st.tabs(
    ["Overview", "Price agent", "Profiles", "1. Quotes", "2. Compare and approve", "3. Client summary and history",
     "4. Market history", "5. News", "6. Scenarios", "Catalogue"])

with agent_tab:
    st.info("The checker is deterministic and auditable. Supplier-message extraction can use "
            "rules or an optional local language model. Every extracted field must be reviewed.")
    st.subheader("1. Read a supplier message")
    message_text = st.text_area("Paste an email or chat message", mock.MESSAGE if MOCK else "",
                                height=120)
    rule_button, ai_button = st.columns(2)
    if rule_button.button("Read with rules", use_container_width=True):
        st.session_state["extracted"] = agent.extract(message_text, TODAY)
        st.session_state["read_number"] = st.session_state.get("read_number", 0) + 1
    if ai_button.button("Extract with local LLM", use_container_width=True):
        try:
            st.session_state["extracted"] = agent.extract_with_local_model(message_text)
            st.session_state["read_number"] = st.session_state.get("read_number", 0) + 1
        except language_model.LanguageModelError as error:
            st.error(str(error))
    st.caption("Local LLM: configure OLLAMA_MODEL and install that model in Ollama. Text stays "
               "on this computer. If unavailable, use the rule-based reader.")
    if found := st.session_state.get("extracted"):
        key = st.session_state["read_number"]
        f = found.fields
        if found.missing:
            st.warning("Not found, fill in before relying on it: " + ", ".join(found.missing))
        if found.assumed:
            st.caption("Assumed, please confirm: " + "; ".join(found.assumed))
        for note in found.notes:
            st.warning(note)
        with st.form(f"extracted-{key}"):
            columns = st.columns(3)
            values = {}
            labels = [("chemical_id", "Chemical"), ("grade", "Grade"), ("form", "Form"),
                      ("price", "Price"), ("currency", "Currency"), ("unit", "Price per"),
                      ("incoterm", "Incoterm"), ("location", "Location"), ("country", "Country"),
                      ("quantity_t", "Quantity (t)"), ("payment_terms", "Payment terms"),
                      ("source", "Supplier")]
            for n, (name, label) in enumerate(labels):
                shown = "" if f[name] is None else str(f[name])
                values[name] = columns[n % 3].text_input(label, shown, key=f"{name}-{key}")
            day = columns[0].date_input("Quote date", f["observed_on"], max_value=TODAY,
                                        key=f"day-{key}")
            tax = columns[1].selectbox(
                "Tax included?", ["yes", "no"], key=f"tax-{key}",
                index={True: 0, False: 1, None: None}[f["tax_included"]])
            reference = columns[2].text_input("Quote reference", key=f"ref-{key}")
            invented = columns[2].checkbox("Invented test data", value=MOCK, key=f"inv-{key}")
            if st.form_submit_button("Save as quote", disabled=not user):
                quote = Quote(**{**values, "id": reference, "observed_on": day,
                                 "price": parse(values["price"]),
                                 "quantity_t": parse(values["quantity_t"]),
                                 "tax_included": {"yes": True, "no": False}.get(tax),
                                 "synthetic": invented})
                if quote.chemical_id not in CHEMICALS:
                    st.error("Chemical must be one of: " + ", ".join(CHEMICALS))
                else:
                    try:
                        store.add_quotes(db, [quote], user)
                        st.success(f"Saved {reference}.")
                    except ValueError as error:
                        st.error(str(error))

    st.subheader("2. Check a price before you send it")
    subject = st.selectbox("Chemical", CHEMICALS, format_func=CHEMICALS.get, key="verify-chemical")
    comparison = check([q for _, q in store.current_quotes(db).values()
                        if q.chemical_id == subject], subject, TODAY,
                       fx=mock.fx(TODAY) if MOCK else None)
    if not comparison.groups:
        st.warning("BLOCK: there are no current quotes to check against.")
    else:
        chosen_group = st.selectbox(
            "Basis", range(len(comparison.groups)), key=f"basis-{subject}",
            format_func=lambda i: "{incoterm} {location}, {grade}, {form}, tax {tax}".format(
                tax="included" if comparison.groups[i].key["tax_included"] else "excluded",
                # matching ignores case; show the words as entered
                **{**comparison.groups[i].key, **{n: getattr(comparison.groups[i].items[0].quote, n)
                                                  for n in ("location", "grade", "form")}})
            + f" ({len(comparison.groups[i].items)} quotes)")
        left, right = st.columns(2)
        proposed = left.text_input("Price you are about to send (INR)")
        unit = right.selectbox("Per", PER_TONNE, key="verify-unit")
        if proposed.strip():
            value = parse(proposed)
            if value is None:
                st.error("The price is not a number.")
            else:
                verdict = agent.check_price(comparison.groups[chosen_group], value, unit)
                show = {"OK": st.success, "REVIEW": st.warning, "BLOCK": st.error}[verdict.status]
                show(f"{verdict.status}: " + " | ".join(verdict.reasons))
        for warning in comparison.groups[chosen_group].warnings:
            st.caption(f"Note on these quotes: {warning}")
        st.caption("This check does not approve anything. Client text still needs a reviewer's "
                   "approval in tab 2.")

with quotes_tab:
    upload = st.file_uploader("Upload quotes (CSV)", type="csv")
    st.caption("Same columns as data/sample/quotes_synthetic.csv")
    if upload and st.button("Import file", disabled=not user):
        try:
            rows = load_quotes(io.StringIO(upload.getvalue().decode("utf-8-sig")))
            done(f"Added {store.add_quotes(db, rows, user)} new quote(s).")
        except (ValueError, TypeError, KeyError) as error:
            st.error(f"Nothing imported: {error}")

    with st.expander("Enter one quote"), st.form("quote"):
        left, middle, right = st.columns(3)
        values = dict(
            id=left.text_input("Quote reference"),
            chemical_id=left.selectbox("Chemical", CHEMICALS, format_func=CHEMICALS.get),
            grade=left.text_input("Grade", "industrial"),
            form=left.text_input("Form (with concentration)"),
            country=left.text_input("Country", "India"),
            location=middle.text_input("Location"),
            observed_on=middle.date_input("Quote date", TODAY, max_value=TODAY),
            currency=middle.text_input("Currency", "INR"),
            unit=middle.selectbox("Price per", PER_TONNE, index=None),
            incoterm=middle.selectbox("Incoterm", ["EXW", "FOB", "CIF", "DAP", "DDP"],
                                      index=None),
            payment_terms=right.text_input("Payment terms"),
            source=right.text_input("Source / supplier"),
        )
        price = right.text_input("Price")
        quantity = right.text_input("Quantity (tonnes, optional)")
        tax = right.selectbox("Tax included?", ["yes", "no"], index=None)
        synthetic = right.checkbox("Invented test data")
        if st.form_submit_button("Save quote", disabled=not user):
            quote = Quote(**{k: v if v is not None else "" for k, v in values.items()},
                          price=parse(price), quantity_t=parse(quantity),
                          tax_included={"yes": True, "no": False}.get(tax),
                          synthetic=synthetic)
            try:
                done(f"Added {store.add_quotes(db, [quote], user)} new quote(s).")
            except ValueError as error:
                st.error(str(error))

    current = store.current_quotes(db)
    if current:
        st.subheader("Current quotes")
        st.dataframe([{k: "" if v is None else str(v) for k, v in vars(q).items()}
                      for _, q in current.values()], hide_index=True)
        st.download_button("Download quotes (CSV)",
                           to_csv([{k: "" if v is None else str(v) for k, v in vars(q).items()}
                                   for _, q in current.values()]), "quotes.csv", "text/csv")
        with st.expander("Correct a price"), st.form("correct"):
            quote_id = st.selectbox("Quote", current)
            new_price = st.text_input("Correct price (same currency and unit)")
            reason = st.text_input("Reason")
            if st.form_submit_button("Save correction", disabled=not user):
                value = parse(new_price)
                if value is None or not value.is_finite() or value <= 0:
                    st.error("Enter a positive price.")
                else:
                    try:
                        old = current[quote_id][1]
                        store.correct_quote(db, Quote(**{**vars(old), "price": value}),
                                            user, reason)
                        done(f"{quote_id} corrected. The old version is kept.")
                    except ValueError as error:
                        st.error(str(error))

with check_tab:
    chemical = st.selectbox("Chemical to compare", CHEMICALS, format_func=CHEMICALS.get)
    rates_text = st.text_area(
        "Exchange rates, if needed (one per line: USD,2026-12-01,83.20)",
        "\n".join(f"{c},{d},{r}" for (c, d), r in mock.fx(TODAY).items()) if MOCK else "")
    if st.button("Compare quotes", type="primary"):
        try:
            fx = {}
            for line in filter(str.strip, rates_text.splitlines()):
                currency, day, rate = (part.strip() for part in line.split(","))
                fx[(currency.upper(), date.fromisoformat(day))] = Decimal(rate)
            st.session_state["run"] = store.run_check(db, chemical, TODAY, fx=fx)
        except (ValueError, InvalidOperation):
            st.error("Exchange rates must look like: USD,2026-12-01,83.20")

    run = st.session_state.get("run")
    if run and run[1].chemical_id == chemical and run[1].as_of == TODAY:
        run_id, result = run
        if not result.groups:
            st.warning("No usable quotes. See the exclusions below.")
        for index, group in enumerate(result.groups):
            key = group.key
            shown = group.items[0].quote  # matching ignores case; show the words as entered
            st.subheader(f"{key['incoterm']} {shown.location}, {shown.country}: "
                         f"{shown.grade}, {shown.form}, "
                         f"tax {'included' if key['tax_included'] else 'excluded'}")
            st.dataframe([{
                "Quote": i.quote.id, "Source": i.quote.source,
                "Date": str(i.quote.observed_on),
                f"{result.rules.currency} per tonne": f"{i.per_tonne:,.2f}",
                "Conversions": "; ".join(i.transformations),
                "Notes": "; ".join(i.warnings)} for i in group.items], hide_index=True)
            if group.median is not None:
                a, b, c = st.columns(3)
                a.metric("Median", f"{group.median:,.2f}")
                b.metric("Lowest", f"{group.low:,.2f}")
                c.metric("Highest", f"{group.high:,.2f}")
            for warning in group.warnings:
                st.warning(warning)
            with st.form(f"approve-{run_id}-{index}"):
                chosen = st.text_input("Price to approve per tonne (blank = median)")
                why = st.text_input("Reason (required if not the median)")
                if st.form_submit_button("Approve this price",
                                         disabled=not (user and can_review)):
                    value = parse(chosen) if chosen.strip() else None
                    if chosen.strip() and value is None:
                        st.error("The price is not a number.")
                    else:
                        try:
                            number = store.approve(db, run_id, index, user, TODAY,
                                                   value, why)
                            st.success(f"Approved as decision {number}. See tab 3.")
                        except ApprovalError as error:
                            st.error(str(error))
        if result.excluded:
            st.subheader("Excluded quotes")
            st.dataframe([{"Quote": q.id, "Reason": r} for q, r in result.excluded],
                         hide_index=True)
        with st.form(f"reject-{run_id}"):
            why = st.text_input("Reason for rejecting this comparison")
            if st.form_submit_button("Reject comparison",
                                     disabled=not (user and can_review)):
                try:
                    store.reject(db, run_id, user, why)
                    st.success("Rejection recorded.")
                except ApprovalError as error:
                    st.error(str(error))

with client_tab:
    decisions = store.decisions(db)
    approved = [d["id"] for d in reversed(decisions) if d["decision"] == "approved"]
    if approved:
        number = st.selectbox("Approved decision", approved)
        if st.button("Create client summary", disabled=not (user and can_review)):
            try:
                st.code(store.export_summary(db, number, TODAY), language=None)
            except ApprovalError as error:
                st.error(f"Blocked: {error}")
    else:
        st.info("No approved prices yet.")
    st.subheader("Decisions")
    st.dataframe([{k: d[k] for k in ("id", "at", "decision", "reviewer", "reason")}
                  for d in decisions], hide_index=True)
    st.subheader("Summary requests")
    st.dataframe([{"decision": e["decision_id"], "at": e["at"],
                   "allowed": bool(e["allowed"]), "detail": e["detail"]}
                  for e in store.exports(db)], hide_index=True)
    if decisions:
        st.download_button("Download decisions (CSV)",
                           to_csv([{k: d[k] for k in ("id", "at", "decision", "reviewer", "reason")}
                                   for d in decisions]), "decisions.csv", "text/csv")

with market_tab:
    code = st.selectbox("Product", SERIES, format_func=SERIES.get)
    if MOCK:
        st.info("MOCK monthly import value, USD per tonne. Invented; not from UN Comtrade.")
    else:
        st.info("Trade unit values, price indices, and producer quotes are different evidence "
                "types. Review the source, definition and unit before using a series; a CIF "
                "import value is not an EXW quote.")
    stored = store.series(db, f"comtrade:IN:import:{code}")
    if not stored:
        st.warning("No series has been imported for this product; nothing has been downloaded "
                   "for this product. Use the validated CSV importer below; the app does not "
                   "invent missing market observations.")
    else:
        unit_label = next(iter(stored.values()))["unit"]
        points = {month: float(p["value"]) for month, p in stored.items()}
        values = forecast.monthly(points)
        first = forecast.month_index(min(points))
        months = [forecast.month_name(first + i) for i in range(len(values))]
        # months that are absent or far from the usual level
        extreme = [months[i] for i in sorted(forecast.clean(values)[1])
                   if values[i] is not None]
        show_all = st.checkbox("Include extreme months", value=False) if extreme else True
        rows = [{"month": f"{m}-01", "value": v if show_all or m not in extreme else None}
                for m, v in zip(months, values)]
        chart = alt.Chart(alt.Data(values=rows)).mark_line(point=True, invalid="break-paths-show-domains").encode(
            x=alt.X("month:T", title="Month"),
            y=alt.Y("value:Q", title=unit_label, scale=alt.Scale(zero=False)),
            tooltip=[alt.Tooltip("month:T", format="%b %Y"),
                     alt.Tooltip("value:Q", title=unit_label)])
        st.altair_chart(chart)
        if extreme:
            st.warning(f"{len(extreme)} extreme month(s), more than 3x from the usual level: "
                       + ", ".join(extreme))
        missing = values.count(None)
        retrieved = max(r["at"] for r in db.rows(store.point_table)
                        if r["series_id"] == f"comtrade:IN:import:{code}")
        st.caption(f"{len(points)} months, {min(points)} to {max(points)}; {missing} gap(s); "
                   f"{sum(p['estimated'] for p in stored.values())} with estimated weight. "
                   f"Last stored {retrieved[:10]}. HS code {code}.")

        context_candidates = monthly_context_candidates(
            f"comtrade:IN:import:{code}", points, CHEMICAL_BY_HS[code])
        selected_context_ids = st.multiselect(
            "Optional monthly context for ML (supply, demand, FX, or index)",
            list(context_candidates), default=list(context_candidates),
            format_func=lambda s: s.replace(":", " / ").replace("_", " "),
            key=f"trade-context-{code}")
        selected_context = {name: context_candidates[name] for name in selected_context_ids}
        if not selected_context:
            st.caption("No context series selected; only the target series and calendar features are used.")
        problems, results = forecast_results(points, TODAY, selected_context)
        passing = [] if problems else [r for r in results if not forecast.accuracy_problems(r)]
        if passing:
            st.subheader("Forecast of the average import value" + (" (MOCK)" if MOCK else ""))
            last = forecast.month_index(max(points))
            table = [{"Month": forecast.month_name(last + r.h), "Forecast": round(r.forecast, 1),
                      "80% low": round(r.low, 1), "80% high": round(r.high, 1),
                      "Model": r.model, "Error cut vs naive": f"{r.skill:.0%}",
                      "Range held in test": f"{r.coverage:.0%}"} for r in passing]
            base = alt.Chart(alt.Data(values=table)).encode(
                x=alt.X("Month:O", title="Month", axis=alt.Axis(labelAngle=0)))
            st.altair_chart(
                base.mark_rule(strokeWidth=4, color="#7aa6d6").encode(
                    y=alt.Y("80% low:Q", title=unit_label, scale=alt.Scale(zero=False)),
                    y2="80% high:Q")
                + base.mark_point(filled=True, size=120, color="#ff7f50").encode(y="Forecast:Q"))
            st.dataframe(table, hide_index=True)
            st.caption(f"Ranges come from past errors, on a {forecast.HOLDOUT}-month test. "
                       + (f"Selected context: {', '.join(selected_context_ids)}. " if selected_context_ids else "")
                       + "This is import value, not a supplier price, and it cannot foresee shocks.")
        refused = problems + [f"{r.h} month(s) ahead: {p}" for r in results
                              for p in forecast.accuracy_problems(r)]
        if refused:
            st.subheader("No forecast" if not passing else "Horizons not shown")
            for reason in refused:
                st.write(f"- {reason}")
        with st.expander("Monthly values and sources"):
            st.dataframe([{"month": m, "value": p["value"], "unit": p["unit"],
                           "estimated weight": p["estimated"], "source": p["source_url"]}
                          for m, p in stored.items()], hide_index=True)
        st.download_button("Download this series (CSV)",
                           to_csv([{"month": m, "value": p["value"], "unit": p["unit"],
                                    "source": p["source_url"]} for m, p in stored.items()]),
                           f"imports_{code}.csv", "text/csv")

    st.subheader("Imported research series")
    indicators = sorted({r["series_id"] for r in db.rows(store.point_table)
                         if not r["series_id"].startswith("comtrade:")})
    with st.expander("Import a series (CSV)"):
        st.caption("Required columns: series_id, period, value, unit, source. Supported IDs: "
                   "indicator:chemical:measure, wpi:CC:item, price_index:CC:item, and "
                   "comtrade:CC:import:HS6. Exact duplicate rows are removed; conflicting "
                   "duplicates and unit changes are blocked.")
        upload_series = st.file_uploader("Series file", type="csv", key="series-file")
        if upload_series:
            try:
                parsed = series_csv.parse(io.StringIO(upload_series.getvalue().decode("utf-8-sig")))
                report = preprocess.inspect_series(parsed)
                st.dataframe([{
                    "Series": row["series_id"], "Observations": row["observations"],
                    "Range": row["period"], "Frequency": row["frequency"],
                    "Unit": row["unit"], "Sources": row["sources"],
                    "Missing periods": ", ".join(row["missing_periods"]) or "none",
                    "Possible outliers": ", ".join(row["possible_outliers"]) or "none",
                } for row in report], hide_index=True)
                st.warning("Potential outliers and gaps are flagged for review, not removed. "
                           "Confirm that source rights, unit, geography and definition are correct.")
                if st.button("Import validated series", disabled=not user):
                    done(f"Added or revised {store.add_points(db, parsed)} observation(s).")
            except (ValueError, UnicodeDecodeError) as error:
                st.error(f"Nothing imported: {error}")
    with st.expander("Source register and data-use status"):
        with open(ROOT / "data/seed/sources.csv", newline="", encoding="utf-8") as handle:
            sources = list(csv.DictReader(handle))
        st.dataframe(sources, hide_index=True, use_container_width=True)
    if not indicators:
        st.write("None imported yet.")
    else:
        picked = st.selectbox("Series", indicators,
                              format_func=lambda s: s.replace(":", " / ").replace("_", " "))
        data = store.series(db, picked)
        unit_name = next(iter(data.values()))["unit"]
        chart_rows = [{"period": p if len(p) > 4 else f"{p}-01",
                       "value": float(v["value"])} for p, v in data.items()]
        st.altair_chart(alt.Chart(alt.Data(values=[
            {**r, "period": r["period"] if len(r["period"]) > 7 else f"{r['period']}-01"}
            for r in chart_rows])).mark_line(point=True).encode(
                x=alt.X("period:T", title="Period"),
                y=alt.Y("value:Q", title=unit_name, scale=alt.Scale(zero=False))))
        loaded_rows = [row for row in db.rows(store.point_table) if row["series_id"] == picked]
        last_loaded = max((row["at"] for row in loaded_rows), default="unknown")
        st.caption(f"Source: {', '.join(sorted({v['source_url'] for v in data.values()}))}"
                   f"; latest observation {max(data)}; loaded into CHEMINTEL {last_loaded}.")
        if all(len(period) == 7 for period in data):
            imported_points = {period: float(row["value"]) for period, row in data.items()}
            context_candidates = monthly_context_candidates(picked, imported_points)
            selected_context_ids = st.multiselect(
                "Optional monthly context series", list(context_candidates),
                default=list(context_candidates),
                format_func=lambda s: s.replace(":", " / ").replace("_", " "),
                key=f"imported-context-{picked}")
            selected_context = {name: context_candidates[name] for name in selected_context_ids}
            problems, results = forecast_results(imported_points, TODAY, selected_context)
            eligible = [] if problems else [r for r in results
                                             if not forecast.accuracy_problems(r)]
            if eligible:
                st.subheader("Three-month experimental forecast")
                st.caption(f"Series: {picked}; unit: {unit_name}. This forecasts the uploaded "
                           "index/indicator series, not a transaction price. "
                           + (f"Context features: {', '.join(selected_context_ids)}." if selected_context_ids
                              else "No context features were selected."))
                last_index = forecast.month_index(max(imported_points))
                st.dataframe([{
                    "Month": forecast.month_name(last_index + result.h),
                    "Forecast": round(result.forecast, 3),
                    "80% low": round(result.low, 3), "80% high": round(result.high, 3),
                    "Selected model": result.model, "Improvement vs naive": f"{result.skill:.0%}",
                    "Backtest interval coverage": f"{result.coverage:.0%}",
                } for result in eligible], hide_index=True)
                st.caption("Experimental estimates only; the latest 12 months were held out "
                           "from model selection. Forecasts cannot anticipate sudden shocks.")
            else:
                reasons = problems + [f"{r.h} month(s) ahead: {issue}" for r in results
                                      for issue in forecast.accuracy_problems(r)]
                st.info("No forecast shown: " + ("; ".join(reasons) or
                                                  "no horizon passed validation."))
        else:
            st.caption("Annual series are shown as history; monthly forecasting is not applied.")

with news_tab:
    st.info("Headlines from GDELT or added by hand, tagged by keywords. They are not verified: "
            "open the original before relying on one. News never changes a price.")
    wanted = st.selectbox("News about", CHEMICALS, format_func=CHEMICALS.get)
    if st.button("Fetch latest news from GDELT", key=f"fetch-news-{wanted}", disabled=MOCK):
        try:
            fresh = gdelt.fetch(wanted, ROOT / "data/raw/gdelt")
            added = store.add_news(db, fresh)
            st.success(f"Fetched {len(fresh)} matching headlines; added {added} new item(s).")
        except (OSError, ValueError, TimeoutError) as error:
            st.error(f"News refresh failed: {error}")
    st.caption("Fetched on demand from the [GDELT Project](https://www.gdeltproject.org/). "
               "Its headlines and dates are discovery signals; verify the original article.")
    if MOCK:
        st.caption("News refresh and manual news entry are disabled in the synthetic demo.")
    with st.expander("Add a headline by hand"), st.form("headline", clear_on_submit=False):
        title = st.text_input("Headline, as published")
        link = st.text_input("Link to the original")
        published = st.date_input("Publication date", None, max_value=TODAY)
        st.caption(f"It will be filed under {CHEMICALS[wanted]}, chosen above.")
        if st.form_submit_button("Save headline", disabled=not user or MOCK):
            try:
                if published is None:
                    raise ValueError("choose the publication date")
                item = gdelt.manual_item(title, link, str(published), wanted, user)
                if store.add_news(db, [item]):
                    st.success("Headline saved.")
                else:
                    st.warning("That headline is already stored.")
            except ValueError as error:
                st.error(str(error))
    items = [i for i in store.news(db) if wanted in i["chemicals"]]
    recent_only = st.checkbox("Only headlines first seen in the last 30 days", value=True)
    only_likely = st.checkbox("Only headlines that also mention an event", value=True)
    shown = [i for i in items
             if (i["relevance"] == "likely" or not only_likely)
             and (not recent_only or 0 <= (TODAY - date.fromisoformat(i["first_seen"])).days <= 30)]
    shown.sort(key=lambda item: item["first_seen"], reverse=True)
    if not shown:
        st.warning("No headlines stored for this choice.")
    else:
        # a table, so headline text is never treated as formatting
        st.dataframe(
            [{"Date": i["first_seen"], "Added": "by hand" if i.get("entered_by") else "GDELT",
              "Headline": i["title"],
              "Event": ", ".join(i["events"]), "Countries": ", ".join(i["countries"]),
              "Why shown": i["why"], "Source": i["domain"], "Link": i["url"]}
             for i in shown],
            column_config={"Link": st.column_config.LinkColumn(display_text="open")},
            hide_index=True)
        st.caption(f"{len(shown)} of {len(items)} stored headlines. "
                   "For GDELT items the date is when it was first seen, which may not be the "
                   "publication date.")
    if items:
        with st.expander("Analyze a news excerpt with the local LLM"):
            st.caption("Paste only text you are authorized to process. The excerpt is sent to "
                       "your local Ollama model, never a cloud API. Analysis is not verified.")
            selected_news = st.selectbox(
                "Headline to analyze", range(len(items)),
                format_func=lambda i: f"{items[i]['first_seen']} — {items[i]['title']}",
                key=f"llm-news-{wanted}")
            excerpt = st.text_area("Paste article excerpt", key=f"llm-excerpt-{wanted}", height=160)
            if st.button("Analyze excerpt", key=f"analyze-news-{wanted}"):
                try:
                    analysis = language_model.analyze_article(
                        items[selected_news]["title"], excerpt)
                    st.session_state[f"news-analysis-{wanted}"] = analysis
                except language_model.LanguageModelError as error:
                    st.error(str(error))
            if analysis := st.session_state.get(f"news-analysis-{wanted}"):
                st.json(analysis)

with scenario_tab:
    st.info("What-if calculations from your own assumptions. They are not forecasts or "
            "recommendations, are not saved, and do not affect approved prices.")
    view = st.radio("View", ["Buyer", "Seller"], horizontal=True)

    def number(label, value, **kwargs):
        return st.number_input(label, value=float(value), **kwargs)

    if view == "Buyer":
        st.caption("All money in INR; quantities in tonnes. Example figures: replace them.")
        left, right = st.columns(2)
        with left:
            inputs = dict(
                price=number("Price per tonne today", 42000, min_value=0.0),
                freight=number("Freight per tonne", 1500, min_value=0.0),
                monthly_demand=number("Monthly demand", 40, min_value=0.0),
                stock=number("Stock on hand", 60, min_value=0.0),
                safety_stock=number("Safety stock to keep", 10, min_value=0.0),
                lead_days=number("Delivery lead time (days)", 10, min_value=0.0))
        with right:
            inputs.update(
                order=number("Order size", 40, min_value=0.0),
                wait_months=number("Months you might wait", 1, min_value=0.0),
                price_change=number("Assumed price change by then (%)", 0),
                holding_cost=number("Holding cost (% of value per month)", 1, min_value=0.0),
                budget=number("Budget for this order (0 = none)", 0, min_value=0.0))
        try:
            out = scenarios.buyer(scenarios.Buyer(**inputs))
        except ValueError as error:
            st.error(str(error))
        else:
            a, b, c = st.columns(3)
            a.metric("Buy now, with holding cost", f"{out['buy_now']:,.0f}")
            b.metric("Buy later", f"{out['buy_later']:,.0f}")
            c.metric("Days of stock above reserve", f"{out['days_of_cover']:.0f}")
            saving = out["saving_by_waiting"]
            if out["order_within_days"] < 0:
                st.error("Stock will fall below the reserve even if you order today.")
            elif out["runs_short"]:
                st.error(f"You cannot wait that long: order within "
                         f"{out['order_within_days']:.0f} days or stock falls below the reserve. "
                         "The cost of buying later is shown for reference only.")
            else:
                st.write(f"On these assumptions, {'waiting' if saving > 0 else 'buying now'} "
                         f"costs INR {abs(saving):,.0f} less. Waiting pays only if the price "
                         f"changes by less than {out['breakeven_change']:+.1f}% "
                         "(negative means a fall).")
            for when in ("now", "later"):
                if out[f"over_budget_{when}"]:
                    st.warning(f"The order is over budget if bought {when}.")

        st.subheader("Compare sources")
        offers = []
        for column, name in zip(st.columns(3), ("A", "B", "C")):
            with column:
                price = number(f"Source {name}: price per tonne", 0, min_value=0.0)
                freight = number(f"Source {name}: freight per tonne", 0, min_value=0.0)
                duty = number(f"Source {name}: import duty (%)", 0, min_value=0.0)
                days = number(f"Source {name}: lead time (days)", 0, min_value=0.0)
            if price > 0:
                offers.append({"Source": name, "Landed per tonne":
                               round(scenarios.landed(price, freight, duty), 2),
                               "Lead time (days)": days})
        if offers:
            st.dataframe(offers, hide_index=True)
            st.caption("Check that grade and terms match before comparing sources.")
    else:
        st.caption("All money in INR; quantities in tonnes. Example figures: replace them.")
        variable = number("Variable cost per tonne", 30000, min_value=0.0)
        fixed = number("Fixed cost per month", 400000, min_value=0.0)
        volume = number("Tonnes sold per month", 100, min_value=0.0)
        margin = number("Target margin (% of selling price)", 15, min_value=0.0, max_value=99.0)
        try:
            base = scenarios.seller(variable, fixed, volume, margin)
        except ValueError as error:
            st.error(str(error))
        else:
            a, b, c = st.columns(3)
            a.metric("Cost per tonne", f"{base['unit_cost']:,.0f}")
            b.metric("Price needed per tonne", f"{base['price']:,.0f}")
            c.metric("Monthly profit", f"{base['monthly_profit']:,.0f}")
            st.write("Price needed per tonne if costs or volume change:")
            st.dataframe([{
                "Variable cost": f"{cost:+.0%}",
                **{f"Volume {v:+.0%}": round(scenarios.seller(
                    variable * (1 + cost), fixed, volume * (1 + v), margin)["price"])
                   for v in (-0.2, 0.0, 0.2)}} for cost in (-0.1, 0.0, 0.1)], hide_index=True)
            st.caption("This is a cost-based figure, not a market price. Compare it with "
                       "current comparable quotes.")

with profile_tab:
    chosen = st.selectbox("Profile of", CHEMICALS, format_func=CHEMICALS.get)
    with open(ROOT / "data/seed/chemicals.csv", newline="", encoding="utf-8") as handle:
        identity = next(r for r in csv.DictReader(handle) if r["id"] == chosen)
    with open(ROOT / "data/seed/profiles.csv", newline="", encoding="utf-8") as handle:
        facts = [r for r in csv.DictReader(handle) if r["chemical_id"] == chosen]
    st.write(f"Also known as: {identity['aliases'].replace(';', ', ')}. "
             f"CAS {identity['cas_number']}. HS {identity['hs_codes'].replace(';', ', ')} "
             f"({identity['hs_revision']}, {identity['hs_status']}). "
             f"{identity['scope_notes']}.")
    suppliers_file = ROOT / "data/processed/suppliers.csv"
    if os.environ.get("CHEMINTEL_COMTRADE_PERMISSION") == "1" and suppliers_file.exists():
        with open(suppliers_file, newline="", encoding="utf-8") as handle:
            supplied = list(csv.DictReader(handle))
        st.subheader("India's main import suppliers")
        for code in identity["hs_codes"].split(";"):
            mine = [r for r in supplied if r["hs_code"] == code]
            if not mine:
                st.write(f"HS {code}: not yet sourced.")
                continue
            st.write(f"{SERIES[code]} (HS {code}), {mine[0]['year']}, by import value")
            st.dataframe([{"Country": r["country"], "USD": f"{int(r['usd']):,}",
                           "Share of India's imports": f"{r['share_percent']}%"} for r in mine],
                         hide_index=True)
            top, three, level = alerts.concentration([float(r["share_percent"]) for r in mine])
            st.write(f"Supplier concentration: **{level}**. Largest supplier {top:.0f}%, "
                     f"top three {three:.0f}%." + (" Line up an alternative source."
                                                   if level == "high" else ""))
            st.caption(f"[UN Comtrade]({mine[0]['source_url']})")
        st.caption("As recorded in India's customs data. This is not a ranking of world "
                   "producers. Check unexpected entries; \"India\" means goods re-imported.")
    else:
        st.info("Import-supplier rankings are disabled until data-use permission and source "
                "terms are confirmed. Add an authorized dataset before showing these figures.")
    st.subheader("Links to other chemicals")
    with open(ROOT / "data/seed/relationships.csv", newline="", encoding="utf-8") as handle:
        links = [r for r in csv.DictReader(handle)
                 if identity["canonical_name"] in (r["from_chemical"], r["to_chemical"])]
    if links:
        st.dataframe([{"From": r["from_chemical"], "Link": r["relation"], "To": r["to_chemical"],
                       "Evidence": r["evidence"], "Source": r["source_url"]} for r in links],
                     column_config={"Source": st.column_config.LinkColumn(display_text="open")},
                     hide_index=True)
        st.caption("Only links with a source page that was read are listed. Substitutes and "
                   "other links are not yet sourced.")
    else:
        st.write("Not yet sourced.")
    for field, heading in (("use", "Uses"), ("industry", "Industries"),
                           ("producer_country", "Major producing countries"),
                           ("buyer_country", "Major buying countries")):
        st.subheader(heading)
        rows = [f for f in facts if f["field"] == field]
        if not rows:
            st.write("Not yet sourced.")
        for fact in rows:
            st.write(fact["text"])
            note = f"[{fact['source_name']}]({fact['source_url']})"
            if fact["period"]:
                note += f", {fact['period']}"
            if fact["checked"] != "page read":
                note += " (**not verified:** taken from a search summary, open the source)"
            st.caption(note)

with catalogue_tab:
    with open(ROOT / "data/seed/catalogue.csv", newline="", encoding="utf-8") as handle:
        entries = list(csv.DictReader(handle))
    with open(ROOT / "data/seed/chemicals.csv", newline="", encoding="utf-8") as handle:
        pilot = {r["cas_number"] for r in csv.DictReader(handle)}
    search = st.text_input("Search by name or CAS number").strip().casefold()
    category = st.selectbox("Category", ["All", *dict.fromkeys(e["category"] for e in entries)])
    found = [e for e in entries
             if (search in e["name"].casefold() or search in e["cas_number"])
             and category in ("All", e["category"])]
    st.dataframe([{"Chemical": e["name"], "CAS number": e["cas_number"],
                   "Category": e["category"], "Identifier": e["identifier_status"],
                   "Data": "Pilot: see Overview" if e["cas_number"] in pilot
                           else "Insufficient: not collected"} for e in found],
                 hide_index=True)
    st.caption(f"{len(found)} of {len(entries)} chemicals. Industrial grade is the intended "
               "scope. Only the pilot chemicals have price or market data.")

# filled last, so it includes anything saved during this run
with overview_tab:
    with open(ROOT / "data/seed/chemicals.csv", newline="", encoding="utf-8") as handle:
        codes = {r["id"]: r["hs_codes"].split(";") for r in csv.DictReader(handle)}
    all_quotes = [q for _, q in store.current_quotes(db).values()]
    headlines = store.news(db)
    table, raised = [], []
    for chemical_id, name in CHEMICALS.items():
        quotes = [q for q in all_quotes if q.chemical_id == chemical_id]
        series = {SERIES[c]: {m: float(p["value"]) for m, p in
                              store.series(db, f"comtrade:IN:import:{c}").items()}
                  for c in codes[chemical_id]}
        state, missing = alerts.coverage(chemical_id, quotes, series, TODAY, count_test=MOCK)
        mine = [i for i in headlines if chemical_id in i["chemicals"]]
        table.append({
            "Chemical": name, "Coverage": state, "Missing": "; ".join(missing),
            ("Quotes (mock)" if MOCK else "Quotes (real)"): sum(MOCK or not q.synthetic for q in quotes),
            "Latest quote": str(max((q.observed_on for q in quotes
                                     if q.observed_on and (MOCK or not q.synthetic)), default="none")),
            "Import data": "; ".join(f"{n}: {len(s)} months to {max(s)}" if s else f"{n}: none"
                                     for n, s in series.items()),
            "Headlines": len(mine)})
        raised += alerts.quote_alerts(chemical_id, quotes, TODAY)
        for series_name, points in series.items():
            raised += alerts.series_alerts(chemical_id, series_name, points, TODAY)
        raised += alerts.news_alerts(chemical_id, mine, TODAY)
    st.subheader("Coverage")
    st.dataframe(table, hide_index=True)
    st.caption("Full: current comparable quotes and a current import series. Partial: some of "
               "this. Insufficient: do not rely on it. "
               + ("In this copy the invented quotes are counted." if MOCK
                  else "Invented test quotes are not counted."))
    st.subheader(f"Alerts ({len(raised)})")
    if raised:
        st.dataframe([{"Chemical": CHEMICALS[a.chemical_id], "Alert": a.kind,
                       "Evidence": a.evidence, "Date": a.date, "Rule": a.rule,
                       "Confidence": a.confidence} for a in raised], hide_index=True)
    else:
        st.write("No alerts under the current rules.")
