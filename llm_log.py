#!/usr/bin/env python3
# Log LLM API calls to SQLite (canonical columns + raw body) and report on them.
import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta, timezone

DB = os.path.expanduser(os.environ.get("LLM_LOG_DB", "~/.agent_memory/llm_calls.sqlite"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS api_calls (
  id                INTEGER PRIMARY KEY AUTOINCREMENT,
  ts                TEXT NOT NULL,
  provider          TEXT NOT NULL,
  model             TEXT NOT NULL,
  endpoint          TEXT,
  http_status       INTEGER,
  latency_ms        INTEGER,
  finish_reason     TEXT,
  prompt_tokens     INTEGER,
  completion_tokens INTEGER,
  reasoning_tokens  INTEGER,
  total_tokens      INTEGER,
  cost_amount       REAL,
  cost_currency     TEXT,
  cost_source       TEXT,
  outcome           TEXT NOT NULL,
  error             TEXT,
  request_hash      TEXT,
  body_ref          INTEGER
);
CREATE INDEX IF NOT EXISTS idx_calls_ts       ON api_calls(ts);
CREATE INDEX IF NOT EXISTS idx_calls_outcome  ON api_calls(outcome, ts);
CREATE INDEX IF NOT EXISTS idx_calls_provider ON api_calls(provider, model, ts);
CREATE TABLE IF NOT EXISTS api_bodies (
  call_id INTEGER PRIMARY KEY REFERENCES api_calls(id),
  raw     TEXT NOT NULL,
  created TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
  id         INTEGER PRIMARY KEY,
  ts         TEXT NOT NULL DEFAULT (datetime('now')),
  role       TEXT NOT NULL,
  content    TEXT NOT NULL,
  model      TEXT,
  call_id    INTEGER,
  session_id TEXT
);
CREATE INDEX IF NOT EXISTS idx_messages_ts      ON messages(ts);
CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);
"""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect():
    con = sqlite3.connect(DB)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA foreign_keys=ON")
    return con


def blank():
    return {"finish_reason": None, "prompt_tokens": None, "completion_tokens": None,
            "reasoning_tokens": None, "total_tokens": None, "cost_amount": None,
            "cost_currency": None, "cost_source": None, "outcome": "ok", "error": None}


def num(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def extract(decoded):
    r = blank()
    if not isinstance(decoded, dict):
        r["outcome"] = "parse_error"
        r["error"] = "not_an_object"
        return r
    usage = decoded.get("usage")
    if isinstance(usage, dict):
        r["prompt_tokens"] = num(usage.get("prompt_tokens"))
        r["completion_tokens"] = num(usage.get("completion_tokens"))
        r["total_tokens"] = num(usage.get("total_tokens"))
        ctd = usage.get("completion_tokens_details")
        if isinstance(ctd, dict):
            r["reasoning_tokens"] = num(ctd.get("reasoning_tokens"))
        if r["reasoning_tokens"] is None:
            r["reasoning_tokens"] = num(usage.get("completion_thinking_tokens"))
        for key, cur in (("cost_rub", "RUB"), ("cost", "RUB"), ("credit", "credit")):
            if usage.get(key) is not None:
                try:
                    r["cost_amount"] = float(usage[key])
                except (TypeError, ValueError):
                    continue
                r["cost_currency"] = cur
                r["cost_source"] = "reported"
                break
    choices = decoded.get("choices")
    if not isinstance(choices, list) or not choices:
        r["outcome"] = "unexpected_llm"
        r["error"] = "no_choices"
        return r
    ch = choices[0] if isinstance(choices[0], dict) else {}
    r["finish_reason"] = ch.get("finish_reason")
    msg = ch.get("message") if isinstance(ch.get("message"), dict) else {}
    content = msg.get("content")
    if content is None:
        r["outcome"] = "unexpected_llm"
        r["error"] = "null_content"
    elif not str(content).strip():
        r["outcome"] = "unexpected_llm"
        r["error"] = "empty_content"
    elif r["finish_reason"] == "content_filter":
        r["outcome"] = "unexpected_llm"
        r["error"] = "content_filter"
    if r["outcome"] == "unexpected_llm" and r["finish_reason"]:
        r["error"] = "%s;finish_reason=%s" % (r["error"], r["finish_reason"])
    return r


def cmd_init(a):
    con = connect()
    con.executescript(SCHEMA)
    con.commit()
    con.close()
    print("initialised %s" % DB)


def cmd_log(a):
    raw = ""
    if a.response_file:
        with open(a.response_file, "r", encoding="utf-8", errors="replace") as fh:
            raw = fh.read()
    else:
        raw = sys.stdin.read()
    decoded = None
    if raw.strip():
        try:
            decoded = json.loads(raw)
        except ValueError:
            decoded = None
    if a.http_status is not None and a.http_status != 200:
        r = blank()
        r["outcome"] = "http_error"
        r["error"] = "no_response" if a.http_status == 0 else "http_%d" % a.http_status
    elif decoded is None:
        r = blank()
        r["outcome"] = "parse_error"
        r["error"] = "not_json"
    else:
        r = extract(decoded)

    con = connect()
    con.executescript(SCHEMA)
    cur = con.execute(
        "INSERT INTO api_calls (ts, provider, model, endpoint, http_status, latency_ms,"
        " finish_reason, prompt_tokens, completion_tokens, reasoning_tokens, total_tokens,"
        " cost_amount, cost_currency, cost_source, outcome, error, request_hash, body_ref)"
        " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
        (a.ts or now(), a.provider, a.model, a.endpoint, a.http_status, a.latency_ms,
         r["finish_reason"], r["prompt_tokens"], r["completion_tokens"],
         r["reasoning_tokens"], r["total_tokens"], r["cost_amount"],
         r["cost_currency"], r["cost_source"], r["outcome"], r["error"], a.request_hash))
    call_id = cur.lastrowid
    if raw and not a.no_body:
        con.execute("INSERT INTO api_bodies (call_id, raw, created) VALUES (?,?,?)",
                    (call_id, raw, now()))
        con.execute("UPDATE api_calls SET body_ref = ? WHERE id = ?", (call_id, call_id))
    con.commit()
    con.close()
    print("id=%d outcome=%s error=%s provider=%s model=%s cost=%s %s" % (
        call_id, r["outcome"], r["error"] or "-", a.provider, a.model,
        r["cost_amount"] if r["cost_amount"] is not None else "-",
        r["cost_currency"] or ""))


def cmd_message(a):
    con = connect()
    con.executescript(SCHEMA)
    con.execute(
        "INSERT INTO messages (ts, role, content, model, call_id, session_id)"
        " VALUES (?,?,?,?,?,?)",
        (a.ts or now(), a.role, a.content, a.model, a.call_id, a.session_id))
    con.commit()
    con.close()
    print("message stored")


def cmd_report(a):
    con = connect()
    con.executescript(SCHEMA)
    since = (datetime.now(timezone.utc) - timedelta(days=a.days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    rows = con.execute(
        "SELECT provider, model, outcome, COUNT(*),"
        " SUM(COALESCE(prompt_tokens,0)), SUM(COALESCE(completion_tokens,0)),"
        " SUM(COALESCE(cost_amount,0)), GROUP_CONCAT(DISTINCT cost_currency)"
        " FROM api_calls WHERE ts >= ? GROUP BY provider, model, outcome"
        " ORDER BY provider, model, 4 DESC", (since,)).fetchall()
    if not rows:
        print("no calls in the last %d days" % a.days)
        return
    print("%-10s %-30s %-15s %5s %8s %8s %12s %s" % (
        "provider", "model", "outcome", "n", "prompt", "compl", "cost", "cur"))
    tot = 0
    for p, m, o, n, pt, ct, cost, cur in rows:
        tot += n
        print("%-10s %-30s %-15s %5d %8d %8d %12.6f %s" % (
            p, m[:30], o, n, pt, ct, cost, cur or "-"))
    bad = con.execute("SELECT COUNT(*) FROM api_calls WHERE ts >= ? AND outcome != 'ok'",
                      (since,)).fetchone()[0]
    print("total calls: %d   non-ok: %d (%.1f%%)" % (tot, bad, 100.0 * bad / tot if tot else 0))
    con.close()


def cmd_prune(a):
    con = connect()
    con.executescript(SCHEMA)
    now_dt = datetime.now(timezone.utc)
    body_cut = (now_dt - timedelta(days=a.body_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
    n = con.execute("DELETE FROM api_bodies WHERE created < ?", (body_cut,)).rowcount
    con.execute("UPDATE api_calls SET body_ref = NULL WHERE body_ref IS NOT NULL"
                " AND id NOT IN (SELECT call_id FROM api_bodies)")
    print("dropped %d raw bodies older than %d days" % (n, a.body_days))
    if a.call_days:
        call_cut = (now_dt - timedelta(days=a.call_days)).strftime("%Y-%m-%dT%H:%M:%SZ")
        m = con.execute("DELETE FROM api_calls WHERE ts < ?", (call_cut,)).rowcount
        print("dropped %d call rows older than %d days" % (m, a.call_days))
    con.commit()
    con.execute("VACUUM")
    con.close()


def main():
    ap = argparse.ArgumentParser(description="Log LLM API calls to SQLite.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="create the database")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("log", help="record one API call")
    p.add_argument("--provider", required=True)
    p.add_argument("--model", required=True)
    p.add_argument("--endpoint")
    p.add_argument("--http-status", type=int)
    p.add_argument("--latency-ms", type=int)
    p.add_argument("--response-file")
    p.add_argument("--request-hash")
    p.add_argument("--ts")
    p.add_argument("--no-body", action="store_true", help="do not keep the raw response")
    p.set_defaults(func=cmd_log)

    p = sub.add_parser("prune", help="drop old raw bodies and call rows")
    p.add_argument("--body-days", type=int, default=7,
                   help="keep raw response bodies this many days (default 7)")
    p.add_argument("--call-days", type=int, default=0,
                   help="also drop call rows older than this many days (0 = keep)")
    p.set_defaults(func=cmd_prune)

    p = sub.add_parser("message", help="append one conversation-history row (permanent, never pruned)")
    p.add_argument("--role", required=True, choices=["user", "assistant", "system", "tool"])
    p.add_argument("--content", required=True)
    p.add_argument("--model")
    p.add_argument("--call-id", type=int)
    p.add_argument("--session-id")
    p.add_argument("--ts")
    p.set_defaults(func=cmd_message)

    p = sub.add_parser("report", help="summarise recent calls")
    p.add_argument("--days", type=int, default=7)
    p.set_defaults(func=cmd_report)

    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
