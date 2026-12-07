#!/usr/bin/env python3
"""Telegram scheduled poster. Reads the bot token from TG_BOT_TOKEN only."""
import json, os, random, sys, time, html, re, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
FORCE = os.environ.get("FORCE_POST", "") == "1"
ONLY = os.environ.get("ONLY_JOB", "").strip().lower()
if not TOKEN:
    print("TG_BOT_TOKEN is not set"); sys.exit(1)

cfg = json.load(open(os.path.join(HERE, "schedule.json")))
now = datetime.now(timezone.utc)
tzh = cfg.get("timezone_offset_hours", 0)
local = now + timedelta(hours=tzh)
q = cfg.get("quiet_hours_local")
def quiet(h):
    if not q: return False
    a, b = q
    return (a <= h or h <= b) if a > b else (a <= h <= b)
if quiet(local.hour) and not FORCE:
    print("Quiet hours, nothing posted."); sys.exit(0)

def get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 JarvisPoster"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()

def calendar_today():
    """High/medium impact events for today (local date), from the free ForexFactory weekly feed."""
    data = json.loads(get("https://nfs.faireconomy.media/ff_calendar_thisweek.json"))
    out = []
    for e in data:
        if e.get("impact") not in ("High", "Medium"): continue
        try: dt = datetime.fromisoformat(e["date"]).astimezone(timezone.utc) + timedelta(hours=tzh)
        except Exception: continue
        if dt.date() != local.date(): continue
        out.append((dt, e))
    out.sort(key=lambda x: x[0])
    return out

def fmt_cal(events):
    lines = []
    for dt, e in events:
        mark = "🔴" if e["impact"] == "High" else "🟠"
        lines.append("%s %s  %s  %s" % (mark, dt.strftime("%H:%M"), e.get("country", ""), e.get("title", "")))
    return "\n".join(lines)

def rss_items(url, hours):
    root = ET.fromstring(get(url))
    res = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip(); link = (it.findtext("link") or "").strip()
        pub = it.findtext("pubDate")
        try:
            from email.utils import parsedate_to_datetime
            d = parsedate_to_datetime(pub).astimezone(timezone.utc)
        except Exception: continue
        if now - d <= timedelta(hours=hours): res.append((title, link))
    return res

def build(job, n):
    t = job.get("type", "list")
    title = html.escape(job["title"])
    if t == "list":
        items = json.load(open(os.path.join(HERE, job["file"])))
        order = list(range(len(items))); random.Random(job["name"]).shuffle(order)
        return "<b>%s</b>\n\n%s" % (title, html.escape(items[order[n % len(items)]]))
    if t == "calendar":
        ev = calendar_today()
        if not ev: return None if not FORCE else "<b>%s</b>\n\nNo high or medium impact events today." % title
        return "<b>%s</b>\n%s\n\n%s\n\nTimes are UTC%+d. 🔴 high impact, 🟠 medium." % (title, local.strftime("%A %d %b"), html.escape(fmt_cal(ev)), tzh)
    if t == "brief":
        ev = calendar_today(); high = [x for x in ev if x[1]["impact"] == "High"]
        first = ("First big one: %s %s at %s" % (high[0][1].get("country", ""), high[0][1].get("title", ""), high[0][0].strftime("%H:%M"))) if high else "No high-impact news today. Quieter day."
        tip = random.Random(local.date().toordinal()).choice(["Plan first, trade second.", "Smaller size, clearer head.", "Wait for your setup. No setup, no trade.", "Set your stop before you enter.", "Protect your capital first."])
        return "<b>%s</b>\n%s\n\nHigh-impact events today: %d\n%s\n\nFocus: %s\nFull list in ECONOMIC CALENDAR." % (title, local.strftime("%A %d %b"), len(high), html.escape(first), html.escape(tip))
    if t == "news":
        items = rss_items(job["url"], job.get("hours", 6))
        if not items: return None if not FORCE else "<b>%s</b>\n\nNothing new right now." % title
        return "<b>%s</b>\n\n%s" % (title, "\n\n".join('• <a href="%s">%s</a>' % (html.escape(l, quote=True), html.escape(tt)) for tt, l in items[: job.get("max", 3)]))
    if t == "status":
        total = sum(1 for j in cfg["jobs"] if j.get("type") != "status")
        names = ", ".join(sorted({j["name"] for j in cfg["jobs"] if j.get("type") != "status"}))
        return "<b>%s</b>\n%s\n\nPoster is running. %d scheduled posts across the groups.\n%s" % (title, local.strftime("%A %d %b"), total, html.escape(names))
    return None

hour_no = int(now.timestamp() // 3600)
fails = 0
for job in cfg["jobs"]:
    if ONLY and job["name"].lower() != ONLY: continue
    every = job.get("every_hours", 1)
    if not FORCE and (hour_no - job.get("offset", 0)) % every != 0:
        continue
    wd = job.get("weekdays")
    if wd is not None and not FORCE and local.weekday() not in wd:
        continue
    n = (hour_no - job.get("offset", 0)) // every
    try:
        body = build(job, n)
        if body is None:
            print("%s: nothing to post" % job["name"]); continue
        data = {"chat_id": job["chat_id"], "text": body, "parse_mode": "HTML", "disable_web_page_preview": "true"}
        if job.get("thread_id"): data["message_thread_id"] = job["thread_id"]
        req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % TOKEN, urllib.parse.urlencode(data).encode())
        with urllib.request.urlopen(req, timeout=30) as r:
            ok = json.load(r).get("ok")
        print("%s: %s" % (job["name"], "posted" if ok else "not ok"))
        if not ok: fails += 1
    except Exception as e:
        print("%s: failed (%s)" % (job["name"], str(e).replace(TOKEN, "***"))); fails += 1
    time.sleep(2)
sys.exit(1 if fails else 0)
