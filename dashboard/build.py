#!/usr/bin/env python3
"""Builds the Doorway dashboard data (data.json) from the leads repo and Analytics Engine.

Run by doorway-dashboard.timer. Visit events are archived locally, because
Analytics Engine keeps only about 3 months.
"""
import datetime as dt
import json
import urllib.request
from collections import defaultdict
from pathlib import Path
from zoneinfo import ZoneInfo

HOME = Path.home()
LEADS_REPO = HOME / "project-doorway-leads"
DATA = HOME / ".local/share/doorway"
ARCHIVE = DATA / "events.jsonl"
OUT = HOME / "familysite/doorway/data.json"
CF_TOKEN_FILE = HOME / ".config/cloudflare/api_token"
CF_ACCOUNT_FILE = HOME / "failover/account_id"
PT = ZoneInfo("America/Los_Angeles")
DAYS_CHART = 30


def load(path, default):
    try:
        return json.loads(Path(path).read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def query_events():
    sql = ("SELECT timestamp, blob1 AS slug, blob2 AS kind, blob3 AS agent, blob4 AS device, "
           "blob5 AS country, blob6 AS region, blob7 AS city, blob8 AS visitor, blob10 AS path "
           "FROM doorway_events WHERE timestamp > NOW() - INTERVAL '90' DAY "
           "ORDER BY timestamp ASC LIMIT 100000 FORMAT JSONEachRow")
    account = CF_ACCOUNT_FILE.read_text().strip()
    req = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{account}/analytics_engine/sql",
        data=sql.encode(), headers={"Authorization": f"Bearer {CF_TOKEN_FILE.read_text().strip()}"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return [json.loads(line) for line in r.read().decode().splitlines() if line.strip()]


def merge_archive(fresh):
    key = lambda e: (e["timestamp"], e["slug"], e["kind"], e["visitor"], e.get("path", ""))
    events = {}
    if ARCHIVE.exists():
        for line in ARCHIVE.read_text().splitlines():
            if line.strip():
                e = json.loads(line)
                events[key(e)] = e
    for e in fresh:
        events[key(e)] = e
    ordered = sorted(events.values(), key=lambda e: e["timestamp"])
    ARCHIVE.parent.mkdir(parents=True, exist_ok=True)
    ARCHIVE.write_text("".join(json.dumps(e) + "\n" for e in ordered))
    return ordered


def to_pt(ts):
    """Analytics Engine timestamps are UTC 'YYYY-MM-DD HH:MM:SS'."""
    return dt.datetime.strptime(ts, "%Y-%m-%d %H:%M:%S").replace(tzinfo=dt.timezone.utc).astimezone(PT)


def iso_to_pt(s):
    return dt.datetime.fromisoformat(s).astimezone(PT) if s else None


def fmt(d):
    return d.isoformat(timespec="seconds") if d else None


def main():
    leads = {}
    for f in sorted((LEADS_REPO / "leads").glob("*.json")):
        d = load(f, {})
        a = d.get("address") or {}
        leads[f.stem] = {"id": f.stem, "business": d.get("business_name") or f.stem, "trade": d.get("trade"),
                         "city": ", ".join(x for x in (a.get("city"), a.get("region")) if x),
                         "found_at": (d.get("source") or {}).get("found_at")}

    for lead_id, L in leads.items():
        r = load(LEADS_REPO / "results" / f"{lead_id}.json", {})
        L.update(status=r.get("status", "queued"), revision=r.get("revision"), preview_url=r.get("preview_url"),
                 screenshot=(r.get("screenshots") or {}).get("desktop"),
                 expires_at=r.get("expires_at"), result_at=r.get("updated_at"))
        o = load(LEADS_REPO / "outcomes" / f"{lead_id}.json", {})
        evs = sorted((e for e in o.get("events", []) if isinstance(e, dict) and e.get("type")),
                     key=lambda e: e.get("at", ""))
        L["outcomes"] = [{"type": e["type"], "at": e.get("at"), "note": e.get("note")} for e in evs]
        first = {}
        for e in evs:
            first.setdefault(e["type"], e.get("at"))
        L["emailed_at"] = first.get("emailed")
        L["replied_at"] = first.get("replied")
        L["paid_at"] = first.get("paid")
        L["live_at"] = first.get("live")
        L["declined"] = "declined" in first or "unsubscribed" in first
        L["last_outcome"] = evs[-1]["type"] if evs else None

    try:
        fresh = query_events()
        source_ok = True
    except Exception as e:
        print(f"analytics query failed: {e}")
        fresh, source_ok = [], False
    events = [e for e in merge_archive(fresh) if e["slug"] in leads]

    per = defaultdict(lambda: {"views": 0, "visitors": set(), "opens": 0, "bot_views": 0,
                               "first_view": None, "last_view": None, "first_open": None, "devices": defaultdict(int)})
    daily = defaultdict(lambda: {"views": 0, "visitors": set(), "opens": 0})
    recent = []
    for e in events:
        t = to_pt(e["timestamp"])
        p = per[e["slug"]]
        day = t.date().isoformat()
        if e["kind"] == "view" and e["agent"] == "human":
            p["views"] += 1
            p["visitors"].add(e["visitor"])
            p["devices"][e["device"]] += 1
            p["first_view"] = p["first_view"] or t
            p["last_view"] = t
            daily[day]["views"] += 1
            daily[day]["visitors"].add(e["visitor"])
        elif e["kind"] == "view":
            p["bot_views"] += 1
        elif e["kind"] == "open":
            p["opens"] += 1
            p["first_open"] = p["first_open"] or t
            daily[day]["opens"] += 1
        if e["agent"] != "bot":
            recent.append({"at": fmt(t), "lead": e["slug"], "business": leads[e["slug"]]["business"],
                           "kind": e["kind"], "agent": e["agent"], "device": e["device"],
                           "place": ", ".join(x for x in (e.get("city"), e.get("region")) if x) or e.get("country") or ""})

    for lead_id, L in leads.items():
        p = per.get(lead_id)
        L["clicks"] = p["views"] if p else 0
        L["visitors"] = len(p["visitors"]) if p else 0
        L["opens"] = p["opens"] if p else 0
        L["bot_views"] = p["bot_views"] if p else 0
        L["first_click"] = fmt(p["first_view"]) if p else None
        L["last_click"] = fmt(p["last_view"]) if p else None
        L["first_open"] = fmt(p["first_open"]) if p else None
        L["devices"] = dict(p["devices"]) if p else {}

    built_like = {"built", "expired"}
    rows = list(leads.values())
    totals = {
        "leads": len(rows),
        "built": sum(1 for L in rows if L["status"] in built_like or L["paid_at"] or L["live_at"]),
        "emailed": sum(1 for L in rows if L["emailed_at"]),
        "opened": sum(1 for L in rows if L["emailed_at"] and (L["opens"] or L["clicks"])),
        "clicked": sum(1 for L in rows if L["clicks"]),
        "replied": sum(1 for L in rows if L["replied_at"]),
        "paid": sum(1 for L in rows if L["paid_at"]),
        "live": sum(1 for L in rows if L["live_at"]),
        "declined": sum(1 for L in rows if L["declined"]),
        "clicks": sum(L["clicks"] for L in rows),
        "visitors": sum(L["visitors"] for L in rows),
    }
    status_counts = defaultdict(int)
    for L in rows:
        status_counts[L["status"]] += 1

    today = dt.datetime.now(PT).date()
    chart = []
    for i in range(DAYS_CHART - 1, -1, -1):
        d = (today - dt.timedelta(days=i)).isoformat()
        x = daily.get(d, {"views": 0, "visitors": set(), "opens": 0})
        chart.append({"date": d, "views": x["views"], "visitors": len(x["visitors"]), "opens": x["opens"]})

    out = {
        "generated_at": fmt(dt.datetime.now(PT)),
        "analytics_ok": source_ok,
        "tracking_since": "2026-12-24",
        "totals": totals,
        "status_counts": dict(status_counts),
        "daily": chart,
        "leads": sorted(rows, key=lambda L: L["last_click"] or L["result_at"] or L["found_at"] or "", reverse=True),
        "recent": list(reversed(recent))[:60],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(out, indent=1))
    tmp.replace(OUT)
    print(f"dashboard: {totals['leads']} leads, {totals['clicks']} clicks, {len(events)} events")


if __name__ == "__main__":
    main()
