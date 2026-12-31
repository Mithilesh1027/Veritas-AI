"""10. Human reviewer dashboard: prioritised queue, assignment, decisions, JSON/HTML/HTTP views."""
from __future__ import annotations

import html
import itertools
import json
import threading
from dataclasses import dataclass, field
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Callable, Dict, List, Optional

from .alerts import AlertManager
from .clustering import NarrativeClusterer
from .history import ClaimHistory
from .models import utcnow

DECISIONS = ("confirm", "override", "dismiss", "escalate")


@dataclass
class ReviewTask:
    id: str
    claim_id: str
    reasons: List[str]
    priority: int
    created_at: datetime = field(default_factory=utcnow)
    status: str = "pending"            # pending | assigned | resolved
    assignee: Optional[str] = None
    decision: Optional[str] = None
    new_verdict: Optional[str] = None
    notes: str = ""
    resolved_at: Optional[datetime] = None


class ReviewQueue:
    def __init__(self) -> None:
        self._tasks: Dict[str, ReviewTask] = {}
        self._ids = itertools.count(1)
        self._lock = threading.RLock()
        self._listeners: List[Callable[[ReviewTask], None]] = []

    def add_listener(self, fn: Callable[[ReviewTask], None]) -> None:
        self._listeners.append(fn)

    def enqueue(self, claim_id: str, reason: str, priority: int = 50) -> ReviewTask:
        with self._lock:
            for t in self._tasks.values():
                if t.claim_id == claim_id and t.status != "resolved":
                    if reason not in t.reasons:
                        t.reasons.append(reason)
                    t.priority = max(t.priority, priority)
                    return t
            t = ReviewTask(f"R{next(self._ids)}", claim_id, [reason], priority)
            self._tasks[t.id] = t
            return t

    def get(self, task_id: str) -> Optional[ReviewTask]:
        return self._tasks.get(task_id)

    def pending(self) -> List[ReviewTask]:
        with self._lock:
            return sorted((t for t in self._tasks.values() if t.status == "pending"),
                          key=lambda t: (-t.priority, t.created_at, t.id))

    def next_for(self, reviewer: str) -> Optional[ReviewTask]:
        with self._lock:
            mine = [t for t in self._tasks.values() if t.status == "assigned" and t.assignee == reviewer]
            if mine:
                return mine[0]
            p = self.pending()
            if not p:
                return None
            return self.assign(p[0].id, reviewer)

    def assign(self, task_id: str, reviewer: str) -> ReviewTask:
        with self._lock:
            t = self._tasks[task_id]
            if t.status == "resolved":
                raise ValueError("task already resolved")
            t.status, t.assignee = "assigned", reviewer
            return t

    def resolve(self, task_id: str, reviewer: str, decision: str, notes: str = "",
                new_verdict: Optional[str] = None) -> ReviewTask:
        if decision not in DECISIONS:
            raise ValueError(f"decision must be one of {DECISIONS}")
        if decision == "override" and not new_verdict:
            raise ValueError("override requires new_verdict")
        with self._lock:
            t = self._tasks[task_id]
            if t.status == "resolved":
                raise ValueError("task already resolved")
            t.status, t.assignee, t.decision = "resolved", reviewer, decision
            t.notes, t.new_verdict, t.resolved_at = notes, new_verdict, utcnow()
        for fn in self._listeners:
            fn(t)
        return t

    def stats(self) -> dict:
        with self._lock:
            by = {"pending": 0, "assigned": 0, "resolved": 0}
            decisions: Dict[str, int] = {}
            for t in self._tasks.values():
                by[t.status] += 1
                if t.decision:
                    decisions[t.decision] = decisions.get(t.decision, 0) + 1
            return {**by, "decisions": decisions}


def _task_dict(t: ReviewTask) -> dict:
    return {"id": t.id, "claim_id": t.claim_id, "reasons": t.reasons, "priority": t.priority,
            "status": t.status, "assignee": t.assignee}


class Dashboard:
    def __init__(self, queue: ReviewQueue, alerts: Optional[AlertManager] = None,
                 clusterer: Optional[NarrativeClusterer] = None, history: Optional[ClaimHistory] = None) -> None:
        self.queue, self.alerts, self.clusterer, self.history = queue, alerts, clusterer, history

    def snapshot(self) -> dict:
        snap = {"generated_at": utcnow().isoformat(), "queue": self.queue.stats(),
                "pending": [_task_dict(t) for t in self.queue.pending()[:50]]}
        if self.alerts:
            snap["alerts"] = {"counts": self.alerts.counts(),
                              "open": [{"id": a.id, "kind": a.kind, "severity": a.severity.name,
                                        "message": a.message, "claim_id": a.claim_id}
                                       for a in self.alerts.open_alerts()[:50]]}
        if self.clusterer:
            snap["top_narratives"] = self.clusterer.top(5)
        return snap

    def render_html(self) -> str:
        s, e = self.snapshot(), html.escape
        rows = "".join(f"<tr><td>{e(t['id'])}</td><td>{e(t['claim_id'])}</td><td>{t['priority']}</td>"
                       f"<td>{e('; '.join(t['reasons']))}</td></tr>" for t in s["pending"])
        alerts = "".join(f"<li><b>{e(a['severity'])}</b> {e(a['kind'])}: {e(a['message'])}</li>"
                         for a in s.get("alerts", {}).get("open", []))
        q = s["queue"]
        return ("<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                "<title>Reviewer dashboard</title><body style='font-family:sans-serif;max-width:900px;margin:auto'>"
                f"<h1>Reviewer dashboard</h1><p>Pending {q['pending']} · Assigned {q['assigned']} · "
                f"Resolved {q['resolved']}</p><h2>Review queue</h2><table border=1 cellpadding=4>"
                f"<tr><th>Task</th><th>Claim</th><th>Priority</th><th>Reasons</th></tr>{rows}</table>"
                f"<h2>Open alerts</h2><ul>{alerts}</ul></body>")


def make_server(dash: Dashboard, host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    """GET /, GET /api/snapshot, POST /api/tasks/<id>/claim|resolve, POST /api/alerts/<id>/ack"""

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):  # quiet
            pass

        def _send(self, code, body, ctype="application/json"):
            data = body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path == "/api/snapshot":
                self._send(200, json.dumps(dash.snapshot()))
            elif self.path == "/":
                self._send(200, dash.render_html(), "text/html")
            else:
                self._send(404, '{"error":"not found"}')

        def do_POST(self):
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                parts = self.path.strip("/").split("/")
                if parts[:2] == ["api", "tasks"] and len(parts) == 4:
                    if parts[3] == "claim":
                        t = dash.queue.assign(parts[2], body["reviewer"])
                    elif parts[3] == "resolve":
                        t = dash.queue.resolve(parts[2], body["reviewer"], body["decision"],
                                               body.get("notes", ""), body.get("new_verdict"))
                    else:
                        return self._send(404, '{"error":"not found"}')
                    return self._send(200, json.dumps(_task_dict(t)))
                if parts[:2] == ["api", "alerts"] and len(parts) == 4 and parts[3] == "ack" and dash.alerts:
                    return self._send(200, json.dumps({"ok": dash.alerts.acknowledge(parts[2], body["reviewer"])}))
                self._send(404, '{"error":"not found"}')
            except (KeyError, ValueError) as exc:
                self._send(400, json.dumps({"error": str(exc)}))

    return ThreadingHTTPServer((host, port), H)
