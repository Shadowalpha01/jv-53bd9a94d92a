#!/usr/bin/env python3
"""Replies to messages in the AEGISNOVA groups. Stateless: confirms updates with Telegram itself.
Reads the bot token from TG_BOT_TOKEN only."""
import json, os, random, re, sys, html, time, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
TOKEN = os.environ.get("TG_BOT_TOKEN", "").strip()
if not TOKEN: print("TG_BOT_TOKEN is not set"); sys.exit(1)
MAX_AGE = int(os.environ.get("MAX_AGE_MIN", "40"))
cfg = json.load(open(os.path.join(HERE, "schedule.json")))
TZH = cfg.get("timezone_offset_hours", 0)
now = datetime.now(timezone.utc)
local = now + timedelta(hours=TZH)

def api(method, params=None):
    data = urllib.parse.urlencode(params or {}).encode()
    req = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (TOKEN, method), data)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 JarvisResponder"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()

def pick(file):
    items = json.load(open(os.path.join(HERE, "data", file)))
    return random.choice(items)

def calendar_text():
    data = json.loads(get("https://nfs.faireconomy.media/ff_calendar_thisweek.json"))
    out = []
    for e in data:
        if e.get("impact") not in ("High", "Medium"): continue
        try: dt = datetime.fromisoformat(e["date"]).astimezone(timezone.utc) + timedelta(hours=TZH)
        except Exception: continue
        if dt.date() != local.date(): continue
        out.append((dt, e))
    out.sort(key=lambda x: x[0])
    if not out: return "No high or medium impact events today."
    lines = ["%s %s  %s  %s" % ("🔴" if e["impact"] == "High" else "🟠", dt.strftime("%H:%M"), e.get("country", ""), e.get("title", "")) for dt, e in out]
    return "Today, %s (UTC%+d)\n" % (local.strftime("%A %d %b"), TZH) + "\n".join(lines)

HELP = ("I am Jarvis. Ask me or use a command:\n"
        "/calendar - today's high-impact news\n"
        "/lossguard - a risk reminder\n"
        "/lesson - a short lesson\n"
        "/checkin - a health check-in\n"
        "/tip - an Apps Script tip\n"
        "/prompt - an AI prompt idea\n"
        "/quote - a quote\n"
        "/goal - a goals question\n"
        "Replies can take a few minutes.")

DISTRESS = re.compile(r"\b(lost|losing|loss|blown|wiped|depress|sad|tired|hopeless|give up|stressed|burn)", re.I)

def answer(text):
    t = text.strip().lower()
    cmd = re.match(r"/(\w+)", t)
    key = cmd.group(1) if cmd else None
    if not key:
        if DISTRESS.search(t): key = "care"
        elif re.search(r"calendar|news|today|event", t): key = "calendar"
        elif re.search(r"lesson|learn", t): key = "lesson"
        elif re.search(r"quote|motivat", t): key = "quote"
        elif re.search(r"tip|script|automat", t): key = "tip"
        elif re.search(r"prompt", t): key = "prompt"
        elif re.search(r"goal|vision", t): key = "goal"
        elif re.search(r"check.?in|health|workout|train", t): key = "checkin"
        elif re.search(r"risk|stop|guard", t): key = "lossguard"
        elif re.search(r"\b(hi|hello|hey|yo)\b", t): key = "hi"
        else: key = "help"
    if key == "calendar": return calendar_text()
    if key == "lossguard": return pick("loss_guard.json")
    if key == "lesson": return pick("daily_lessons.json")
    if key == "checkin": return pick("daily_checkins.json")
    if key == "tip": return pick("automation_tips.json")
    if key == "prompt": return pick("prompt_library.json")
    if key == "quote": return pick("shadow_council_quotes.json")
    if key == "goal": return pick("goals_prompts.json")
    if key == "hi": return "Hello. I am here. Type /help to see what I can do."
    if key == "care":
        return ("That sounds heavy, and I am glad you said it. Step away from the screen for a bit, drink some water, "
                "and do not trade to win anything back today. Small steps are enough. I am here when you are ready.\n\n" + pick("loss_guard.json"))
    return HELP

res = api("getUpdates", {"timeout": 0, "limit": 100, "allowed_updates": json.dumps(["message"])})
if not res.get("ok"): print("getUpdates failed"); sys.exit(1)
ups = res["result"]
print("updates:", len(ups))
last = None; replied = 0
for u in ups:
    last = u["update_id"]
    m = u.get("message")
    if not m or "text" not in m: continue
    fr = m.get("from") or {}
    anon_admin = fr.get("username") == "GroupAnonymousBot" or (m.get("sender_chat") or {}).get("id") == m["chat"]["id"]
    if fr.get("is_bot") and not anon_admin: continue
    if m["chat"].get("type") not in ("supergroup", "group"): continue
    if now.timestamp() - m["date"] > MAX_AGE * 60: continue
    try:
        body = answer(m["text"])
        p = {"chat_id": m["chat"]["id"], "text": body, "reply_to_message_id": m["message_id"], "disable_web_page_preview": "true"}
        if m.get("message_thread_id"): p["message_thread_id"] = m["message_thread_id"]
        r = api("sendMessage", p)
        replied += 1 if r.get("ok") else 0
        print("replied" if r.get("ok") else "reply not ok")
    except Exception as e:
        print("reply failed (%s)" % str(e).replace(TOKEN, "***"))
    time.sleep(1)
if last is not None:
    api("getUpdates", {"offset": last + 1, "limit": 1, "timeout": 0})
print("done, replied:", replied)
