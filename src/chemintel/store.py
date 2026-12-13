"""Storage and audit trail (SQLite through SQLAlchemy).

Rows are only added. Triggers block edits and deletes, and every row is sealed
into a keyed hash chain, so changes made directly to the file are detected.
The key and the latest seal are kept outside the database.
"""

import hashlib
import hmac
import json
import secrets
from dataclasses import asdict
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

from sqlalchemy import (Column, Integer, MetaData, Table, Text, create_engine, event,
                        insert, select, text)

from . import approval as ap
from .checker import Quote, Rules, check

metadata = MetaData()


def _table(name, *columns):
    return Table(name, metadata, Column("id", Integer, primary_key=True),
                 Column("at", Text), *columns)


quote_table = _table(
    "quote", Column("quote_id", Text), Column("data", Text), Column("entered_by", Text),
    Column("supersedes", Integer, unique=True), Column("correction_reason", Text))
check_table = _table(
    "check_run", Column("chemical_id", Text), Column("as_of", Text),
    Column("inputs", Text), Column("outcome", Text))
decision_table = _table(
    "decision", Column("run_id", Integer), Column("decision", Text),
    Column("reviewer", Text), Column("reason", Text), Column("proposal", Text),
    Column("approval", Text), Column("quote_rows", Text))
export_table = _table(
    "export", Column("decision_id", Integer), Column("on_date", Text),
    Column("allowed", Integer), Column("detail", Text))
point_table = _table(
    "series_point", Column("series_id", Text), Column("period", Text), Column("data", Text))
news_table = _table("news", Column("title_key", Text, unique=True), Column("data", Text))
ledger_table = Table(
    "ledger", metadata, Column("id", Integer, primary_key=True),
    Column("table_name", Text), Column("row_id", Integer), Column("seal", Text))


class TamperError(ap.ApprovalError):
    pass


class Database:
    def __init__(self, path, key_path=None):
        memory = str(path) == ":memory:"
        self.engine = create_engine("sqlite://" if memory else f"sqlite:///{path}")

        # take the write lock at the start, so two users cannot fork the chain
        @event.listens_for(self.engine, "connect")
        def _connect(dbapi_connection, _record):
            dbapi_connection.isolation_level = None

        @event.listens_for(self.engine, "begin")
        def _begin(connection):
            connection.exec_driver_sql("BEGIN IMMEDIATE")

        metadata.create_all(self.engine)
        with self.engine.begin() as c:
            for name in metadata.tables:
                for action in ("UPDATE", "DELETE"):
                    c.execute(text(
                        f"CREATE TRIGGER IF NOT EXISTS {name}_no_{action.lower()} "
                        f"BEFORE {action} ON {name} "
                        f"BEGIN SELECT RAISE(ABORT, 'audit records cannot be changed'); END"))
            has_records = c.execute(select(ledger_table.c.id).limit(1)).first() is not None

        if memory:
            self.key, self.anchor = secrets.token_bytes(32), None
            return
        if key_path is None:
            name = hashlib.sha256(str(Path(path).resolve()).lower().encode()).hexdigest()[:16]
            key_path = Path.home() / ".chemintel" / f"{name}.key"
        key_path = Path(key_path)
        self.anchor = key_path.with_suffix(".anchor")
        if not key_path.exists():
            if has_records:
                raise TamperError(f"audit key not found at {key_path}")
            key_path.parent.mkdir(parents=True, exist_ok=True)
            key_path.write_bytes(secrets.token_bytes(32))
            self.anchor.unlink(missing_ok=True)
        self.key = key_path.read_bytes()

    def close(self):
        self.engine.dispose()

    def _seal(self, previous, table_name, row) -> str:
        message = _dump([previous, table_name, dict(row)]).encode()
        return hmac.new(self.key, message, hashlib.sha256).hexdigest()

    def _verify(self, c) -> None:
        previous, seen, seals = "", set(), []
        for entry in c.execute(select(ledger_table).order_by(ledger_table.c.id)).mappings():
            table = metadata.tables[entry["table_name"]]
            row = c.execute(select(table).where(table.c.id == entry["row_id"])).mappings().first()
            if row is None or self._seal(previous, table.name, row) != entry["seal"]:
                raise TamperError(f"{table.name} record {entry['row_id']} was altered or removed")
            previous = entry["seal"]
            seen.add((table.name, row["id"]))
            seals.append(previous)
        for table in (quote_table, check_table, decision_table, export_table, point_table, news_table):
            for (row_id,) in c.execute(select(table.c.id)):
                if (table.name, row_id) not in seen:
                    raise TamperError(f"{table.name} record {row_id} was added outside the app")
        if self.anchor is None:
            return
        if not self.anchor.exists():
            if seals:
                raise TamperError("latest-seal file is missing")
            return
        count, seal = self.anchor.read_text().split()
        if len(seals) < int(count) or seals[int(count) - 1] != seal:
            raise TamperError("recent records were removed, or an old copy was restored")

    def verify(self) -> None:
        """Raise TamperError if the stored records do not match their seals."""
        with self.engine.begin() as c:
            self._verify(c)

    def _insert(self, c, table, **values) -> int:
        values["at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        row_id = c.execute(insert(table).values(**values)).inserted_primary_key[0]
        row = c.execute(select(table).where(table.c.id == row_id)).mappings().one()
        last = c.execute(select(ledger_table.c.seal)
                         .order_by(ledger_table.c.id.desc()).limit(1)).scalar()
        c.execute(insert(ledger_table).values(
            table_name=table.name, row_id=row_id,
            seal=self._seal(last or "", table.name, row)))
        return row_id

    def _write_anchor(self) -> None:
        if self.anchor is None:
            return
        with self.engine.begin() as c:
            seals = c.execute(select(ledger_table.c.seal).order_by(ledger_table.c.id)).scalars().all()
        if seals:
            self.anchor.write_text(f"{len(seals)} {seals[-1]}")

    def write(self, action):
        """Verify, run action(connection) in one transaction, then update the anchor."""
        with self.engine.begin() as c:
            self._verify(c)
            result = action(c)
        self._write_anchor()
        return result

    def rows(self, table):
        with self.engine.begin() as c:
            return [dict(r) for r in c.execute(select(table).order_by(table.c.id)).mappings()]


def connect(path, key_path=None) -> Database:
    return Database(path, key_path)


def _dump(value) -> str:
    return json.dumps(value, default=str, sort_keys=True)


def _quote(data: str) -> Quote:
    d = json.loads(data)
    if d["observed_on"]:
        d["observed_on"] = date.fromisoformat(d["observed_on"])
    for name in ("price", "quantity_t"):
        if d[name] is not None:
            d[name] = Decimal(d[name])
    return Quote(**d)


def _current(c) -> dict:
    q = quote_table.c
    replaced = select(q.supersedes).where(q.supersedes.is_not(None))
    rows = c.execute(select(q.id, q.quote_id, q.data).where(q.id.not_in(replaced)).order_by(q.id))
    return {r.quote_id: (r.id, _quote(r.data)) for r in rows}


def current_quotes(db) -> dict[str, tuple[int, Quote]]:
    """Latest version of each quote, as quote_id -> (row id, quote)."""
    with db.engine.begin() as c:
        return _current(c)


def add_quotes(db, quotes, entered_by: str) -> int:
    """Add new quotes and return how many. Identical re-imports are skipped."""
    def action(c):  # all or nothing
        added = 0
        for q in quotes:
            if not q.id.strip():
                raise ValueError("every quote needs an id")
            existing = _current(c).get(q.id)
            if existing:
                if existing[1] != q:
                    raise ValueError(f"{q.id} already exists with other values: "
                                     "use a correction")
                continue
            db._insert(c, quote_table, quote_id=q.id, data=_dump(asdict(q)),
                       entered_by=entered_by)
            added += 1
        return added
    return db.write(action)


def correct_quote(db, q: Quote, entered_by: str, reason: str) -> None:
    if not reason.strip():
        raise ValueError("a correction needs a reason")

    def action(c):
        old_row, _ = _current(c)[q.id]
        db._insert(c, quote_table, quote_id=q.id, data=_dump(asdict(q)),
                   entered_by=entered_by, supersedes=old_row, correction_reason=reason)
    db.write(action)


def run_check(db, chemical_id: str, as_of: date, rules: Rules = Rules(), fx=None):
    """Run the checker on current quotes and record it. Returns (run id, result)."""
    def action(c):
        quotes = _current(c)
        result = check([q for _, q in quotes.values()], chemical_id, as_of, rules, fx)
        inputs = {
            "quote_rows": [row for row, _ in quotes.values()],
            "rules": asdict(rules),
            "fx": [[currency, day, rate] for (currency, day), rate in (fx or {}).items()],
        }
        outcome = {
            "groups": [asdict(g) for g in result.groups],
            "excluded": [[q.id, reason] for q, reason in result.excluded],
        }
        run_id = db._insert(c, check_table, chemical_id=chemical_id, as_of=str(as_of),
                            inputs=_dump(inputs), outcome=_dump(outcome))
        return run_id, result
    return db.write(action)


def _replay(c, run_id: int):
    """Rebuild a recorded check from exactly the quote versions it used."""
    run = c.execute(select(check_table).where(check_table.c.id == run_id)).mappings().first()
    if run is None:
        raise ValueError(f"no check run {run_id}")
    inputs = json.loads(run["inputs"])
    rows = {}
    for row_id in inputs["quote_rows"]:
        data = c.execute(select(quote_table.c.data).where(quote_table.c.id == row_id)).scalar_one()
        rows[row_id] = _quote(data)
    rules = inputs["rules"]
    rules["outlier_fraction"] = Decimal(rules["outlier_fraction"])
    rules = Rules(**rules)
    fx = {(c, date.fromisoformat(d)): Decimal(r) for c, d, r in inputs["fx"]}
    result = check(rows.values(), run["chemical_id"], date.fromisoformat(run["as_of"]),
                   rules, fx)
    return result, {q.id: row_id for row_id, q in rows.items()}


def approve(db, run_id: int, group_index: int, reviewer: str, on: date,
            value: Decimal | None = None, override_reason: str = "",
            statements=()) -> int:
    def action(c):
        result, row_of = _replay(c, run_id)
        if on < result.as_of:
            raise ap.ApprovalError("approval cannot be dated before the check")
        proposal = ap.propose(result, result.groups[group_index], value, statements)
        used = [row_of[i] for i in proposal.quote_ids]
        _require_current(c, used)
        signed = ap.approve(proposal, reviewer, on, override_reason,
                            result.rules.approval_days)
        return db._insert(c, decision_table, run_id=run_id, decision="approved",
                          reviewer=reviewer, reason=override_reason,
                          proposal=_dump(asdict(proposal)),
                          approval=_dump(asdict(signed)), quote_rows=_dump(used))
    return db.write(action)


def reject(db, run_id: int, reviewer: str, reason: str) -> int:
    if not reviewer.strip() or not reason.strip():
        raise ap.ApprovalError("a rejection needs a reviewer and a reason")

    def action(c):
        _replay(c, run_id)
        return db._insert(c, decision_table, run_id=run_id, decision="rejected",
                          reviewer=reviewer, reason=reason)
    return db.write(action)


def _require_current(c, quote_rows) -> None:
    current = {row for row, _ in _current(c).values()}
    if not set(quote_rows) <= current:
        raise ap.ApprovalError("a supporting quote was corrected: run the check again")


def _load_record(row):
    p = json.loads(row["proposal"])
    for name in ("value", "median", "low", "high"):
        if p[name] is not None:
            p[name] = Decimal(p[name])
    for name in ("oldest_quote", "newest_quote", "valid_until_limit"):
        p[name] = date.fromisoformat(p[name])
    p["quote_ids"] = tuple(p["quote_ids"])
    p["statements"] = tuple(tuple(s) for s in p["statements"])
    a = json.loads(row["approval"])
    for name in ("approved_on", "expires_on"):
        a[name] = date.fromisoformat(a[name])
    return ap.Proposal(**p), ap.Approval(**a)


def export_summary(db, decision_id: int, on: date) -> str:
    """The only way to get client text. Blocked attempts are recorded too."""
    def action(c):
        row = c.execute(select(decision_table)
                        .where(decision_table.c.id == decision_id)).mappings().first()
        try:
            if row is None or row["decision"] != "approved":
                raise ap.ApprovalError("not approved")
            _require_current(c, json.loads(row["quote_rows"]))
            summary, error = ap.client_summary(*_load_record(row), on), None
        except ap.ApprovalError as blocked:
            summary, error = None, blocked
        db._insert(c, export_table, decision_id=decision_id, on_date=str(on),
                   allowed=int(error is None), detail=summary or str(error))
        return summary, error

    summary, error = db.write(action)
    if error:
        raise error
    return summary


def decisions(db) -> list[dict]:
    return db.rows(decision_table)


def exports(db) -> list[dict]:
    return db.rows(export_table)


def series(db, series_id: str) -> dict[str, dict]:
    """Latest value for each period, as period -> point. Gaps are simply absent."""
    latest = {}
    for row in db.rows(point_table):
        if row["series_id"] == series_id:
            latest[row["period"]] = json.loads(row["data"])
    return dict(sorted(latest.items()))


def add_points(db, points) -> int:
    """Store new or revised series points. Earlier values are kept."""
    def action(c):
        added = 0
        for point in points:
            table = point_table.c
            old = c.execute(select(table.data).where(
                table.series_id == point["series_id"], table.period == point["period"])
                .order_by(table.id.desc()).limit(1)).scalar()
            if old:
                old = json.loads(old)
                if all(old[k] == point[k] for k in ("value", "unit", "estimated")):
                    continue
            db._insert(c, point_table, series_id=point["series_id"],
                       period=point["period"], data=_dump(point))
            added += 1
        return added
    return db.write(action)


def add_news(db, items) -> int:
    """Store headlines not seen before."""
    def action(c):
        added = 0
        for item in items:
            key = news_table.c.title_key
            if c.execute(select(key).where(key == item["key"])).first() is None:
                db._insert(c, news_table, title_key=item["key"], data=_dump(item))
                added += 1
        return added
    return db.write(action)


def news(db) -> list[dict]:
    """Headlines, newest first."""
    items = [json.loads(r["data"]) for r in db.rows(news_table)]
    return sorted(items, key=lambda i: i["first_seen"], reverse=True)
