#!/usr/bin/env python3
"""Hourly Telegram poster. Reads the bot token from the TG_BOT_TOKEN environment variable only."""
import json, os, random, sys, time, html, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
FORCE = os.environ.get("FORCE_POST", "") == "1"
if not TOKEN:
    print("TG_BOT_TOKEN is not set"); sys.exit(1)

cfg = json.load(open(os.path.join(HERE, "schedule.json")))
now = datetime.now(timezone.utc)
local = now + timedelta(hours=cfg.get("timezone_offset_hours", 0))
q = cfg.get("quiet_hours_local")
def quiet(h):
    if not q: return False
    a, b = q
    return (a <= h or h <= b) if a > b else (a <= h <= b)
if quiet(local.hour) and not FORCE:
    print("Quiet hours, nothing posted."); sys.exit(0)

hour_no = int(now.timestamp() // 3600)
fails = 0
for job in cfg["jobs"]:
    every = job.get("every_hours", 1)
    if not FORCE and (hour_no - job.get("offset", 0)) % every != 0:
        continue
    items = json.load(open(os.path.join(HERE, job["file"])))
    order = list(range(len(items)))
    random.Random(job["name"]).shuffle(order)          # fixed shuffle, same every run
    n = (hour_no - job.get("offset", 0)) // every
    text = items[order[n % len(items)]]
    body = "<b>%s</b>\n\n%s" % (html.escape(job["title"]), html.escape(text))
    data = {"chat_id": job["chat_id"], "text": body, "parse_mode": "HTML", "disable_web_page_preview": "true"}
    if job.get("thread_id"): data["message_thread_id"] = job["thread_id"]
    req = urllib.request.Request("https://api.telegram.org/bot%s/sendMessage" % TOKEN, urllib.parse.urlencode(data).encode())
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            ok = json.load(r).get("ok")
        print("%s: %s" % (job["name"], "posted" if ok else "not ok"))
        if not ok: fails += 1
    except Exception as e:
        msg = str(e).replace(TOKEN, "***")
        print("%s: failed (%s)" % (job["name"], msg)); fails += 1
    time.sleep(2)
sys.exit(1 if fails else 0)
