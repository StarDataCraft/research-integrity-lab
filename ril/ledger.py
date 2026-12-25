"""Persistent evidence ledger (SQLite, append-only history)."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .model import (Direction, Edge, Evidence, Finding, Kind, Node, Rel, Source, Status,
                    Strength, decide_status)

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(name TEXT PRIMARY KEY, meta TEXT, added TEXT);
CREATE TABLE IF NOT EXISTS nodes(id TEXT PRIMARY KEY, project TEXT, kind TEXT, text TEXT,
    source TEXT, attrs TEXT);
CREATE TABLE IF NOT EXISTS edges(src TEXT, rel TEXT, dst TEXT, note TEXT, UNIQUE(src, rel, dst));
CREATE TABLE IF NOT EXISTS evidence(id TEXT PRIMARY KEY, claim_id TEXT, direction TEXT,
    strength TEXT, summary TEXT, data TEXT, provenance TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS status_history(claim_id TEXT, status TEXT, reason TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS runs(id TEXT PRIMARY KEY, project TEXT, record TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS findings(project TEXT, chk TEXT, src TEXT, reviewer TEXT, body TEXT, at TEXT,
    UNIQUE(project, chk, src, reviewer, body));
"""


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Ledger:
    def __init__(self, path=":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(path))
        self.db.executescript(SCHEMA)

    # -- writing -----------------------------------------------------------
    def add_project(self, name, meta):
        self.db.execute("INSERT OR REPLACE INTO projects VALUES(?,?,?)", (name, json.dumps(meta), now()))
        self.db.commit()

    def add_nodes(self, nodes: list[Node]):
        for n in nodes:
            cur = self.db.execute("INSERT OR IGNORE INTO nodes VALUES(?,?,?,?,?,?)",
                                  (n.id, n.project, n.kind.value, n.text,
                                   json.dumps(n.source.__dict__) if n.source else None, json.dumps(n.attrs)))
            if cur.rowcount and n.kind == Kind.CLAIM:
                self._record_status(n.id)
        self.db.commit()

    def add_edge(self, e: Edge):
        self.db.execute("INSERT OR IGNORE INTO edges VALUES(?,?,?,?)", (e.src, e.rel.value, e.dst, e.note))
        self.db.commit()

    def add_evidence(self, ev: Evidence):
        """Attach evidence. Re-running a check replaces its earlier record; the status
        history keeps what the claim's status used to be."""
        if not self.db.execute("SELECT 1 FROM nodes WHERE id=? AND kind='claim'", (ev.claim_id,)).fetchone():
            raise KeyError(f"unknown claim {ev.claim_id}")
        self.db.execute("INSERT OR REPLACE INTO evidence VALUES(?,?,?,?,?,?,?,?)",
                        (ev.id, ev.claim_id, ev.direction.value, ev.strength.value, ev.summary,
                         json.dumps(ev.data), json.dumps(ev.provenance), now()))
        self._record_status(ev.claim_id)
        self.db.commit()

    def add_run(self, project, record):
        self.db.execute("INSERT OR REPLACE INTO runs VALUES(?,?,?,?)",
                        (record["run_id"], project, json.dumps(record), now()))
        self.db.commit()

    def add_findings(self, project, findings: list[Finding]):
        for f in findings:
            self.db.execute("INSERT OR IGNORE INTO findings VALUES(?,?,?,?,?,?)",
                            (project, f.check, str(f.source or ""), f.reviewer,
                             json.dumps(f.to_dict(), sort_keys=True, default=lambda x: x.item()), now()))
        self.db.commit()

    def _record_status(self, claim_id):
        status, reason = decide_status(self.evidence(claim_id))
        last = self.db.execute("SELECT status, reason FROM status_history WHERE claim_id=? ORDER BY rowid DESC LIMIT 1",
                               (claim_id,)).fetchone()
        if last != (status.value, reason):
            self.db.execute("INSERT INTO status_history VALUES(?,?,?,?)", (claim_id, status.value, reason, now()))

    # -- reading -----------------------------------------------------------
    def projects(self):
        return {n: json.loads(m) for n, m in self.db.execute("SELECT name, meta FROM projects ORDER BY rowid")}

    def nodes(self, project=None, kind: Kind | None = None) -> list[Node]:
        q, a = "SELECT id, project, kind, text, source, attrs FROM nodes WHERE 1=1", []
        if project:
            q += " AND project=?"; a.append(project)
        if kind:
            q += " AND kind=?"; a.append(kind.value)
        return [Node(Kind(k), p, t, Source(**json.loads(s)) if s else None, json.loads(at), i)
                for i, p, k, t, s, at in self.db.execute(q + " ORDER BY rowid", a)]

    def edges(self):
        return [Edge(s, Rel(r), d, n) for s, r, d, n in self.db.execute("SELECT * FROM edges")]

    def evidence(self, claim_id) -> list[Evidence]:
        return [Evidence(c, Direction(d), Strength(s), t, json.loads(da), json.loads(p), i)
                for i, c, d, s, t, da, p, _ in
                self.db.execute("SELECT * FROM evidence WHERE claim_id=? ORDER BY rowid", (claim_id,))]

    def status(self, claim_id):
        s, r, at = self.db.execute("SELECT status, reason, at FROM status_history WHERE claim_id=? "
                                   "ORDER BY rowid DESC LIMIT 1", (claim_id,)).fetchone()
        return Status(s), r, at

    def history(self, claim_id):
        return self.db.execute("SELECT status, reason, at FROM status_history WHERE claim_id=? ORDER BY rowid",
                               (claim_id,)).fetchall()

    def runs(self, project):
        return [json.loads(r) for (r,) in
                self.db.execute("SELECT record FROM runs WHERE project=? ORDER BY rowid", (project,))]

    def findings(self, project):
        out = []
        for (b,) in self.db.execute("SELECT body FROM findings WHERE project=? ORDER BY rowid", (project,)):
            d = json.loads(b)
            d["source"] = Source(**d["source"]) if d["source"] else None
            out.append(Finding(**d))
        return out

    def entry(self, claim_id):
        """The full ledger entry section 12 of the brief asks for."""
        n = next(x for x in self.nodes() if x.id == claim_id)
        ev = self.evidence(claim_id)
        st, reason, at = self.status(claim_id)
        last = self.db.execute("SELECT MAX(at) FROM evidence WHERE claim_id=?", (claim_id,)).fetchone()[0]
        return dict(claim_id=claim_id, text=n.text, source=str(n.source),
                    supporting=[e.summary for e in ev if e.direction in (Direction.SUPPORTS, Direction.PARTIAL)],
                    contradicting=[e.summary for e in ev if e.direction == Direction.CONTRADICTS],
                    threats=[e.summary for e in ev if e.direction == Direction.THREATENS],
                    attempts=len(ev), remaining_uncertainty=n.attrs.get("uncertainty", "") or reason,
                    status=st.value, reason=reason, last_verified=last)
