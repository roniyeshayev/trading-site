#!/usr/bin/env python3
"""תדריך יומי לפני פתיחת המסחר בארה"ב, נשלח לטלגרם.

מושך את לוח האירועים הכלכליים של השבוע (ForexFactory), בוחר את אירועי הדולר
של היום, ושולח הודעה בעברית עם השעות בשעון ישראל.

הגדרות (משתני סביבה):
  TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID  - חובה לשליחה
  FORCE=1        - שלח גם מחוץ לחלון הזמן (להרצה ידנית)
  DRY_RUN=1      - הדפס את ההודעה במקום לשלוח
  CALENDAR_FILE  - קרא את הלוח מקובץ מקומי במקום מהרשת (לבדיקות)
  NOW            - זמן נוכחי בפורמט ISO (לבדיקות)
"""
import html
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, time as dtime, timedelta, timezone
from zoneinfo import ZoneInfo

CAL_URL = "https://nfs.faireconomy.media/ff_calendar_thisweek.json"
NY = ZoneInfo("America/New_York")
IL = ZoneInfo("Asia/Jerusalem")
OPEN_NY = dtime(9, 30)
# שולחים כשנשארו בין 20 ל-80 דקות לפתיחה; ה-cron רץ פעמיים, ורק ריצה אחת נופלת בחלון
WINDOW_MIN, WINDOW_MAX = 20, 80
# אירועים בטווח הזה סביב הפתיחה מקבלים אזהרה מיוחדת
NEAR_OPEN_MIN = 45

DAYS_HE = ["שני", "שלישי", "רביעי", "חמישי", "שישי", "שבת", "ראשון"]


def now_utc():
    s = os.environ.get("NOW")
    return datetime.fromisoformat(s).astimezone(timezone.utc) if s else datetime.now(timezone.utc)


def load_calendar():
    path = os.environ.get("CALENDAR_FILE")
    if path:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(CAL_URL, headers={"User-Agent": "Mozilla/5.0 (daily-brief)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"לא הצלחתי להוריד את לוח האירועים: {last}")


def todays_events(cal, ny_date):
    out = []
    for e in cal:
        if e.get("country") != "USD":
            continue
        try:
            t = datetime.fromisoformat(e["date"]).astimezone(NY)
        except (KeyError, ValueError):
            continue
        if t.date() != ny_date:
            continue
        out.append({**e, "t": t})
    out.sort(key=lambda e: e["t"])
    return out


def fmt_event(e, open_ny):
    t_il = e["t"].astimezone(IL)
    all_day = e["t"].time() == dtime(0, 0) and e.get("impact") == "Holiday"
    when = "כל היום" if all_day else t_il.strftime("%H:%M")
    line = f"<b>{when}</b>  {html.escape(e.get('title', ''))}"
    nums = []
    if e.get("forecast"):
        nums.append(f"צפי {html.escape(e['forecast'])}")
    if e.get("previous"):
        nums.append(f"קודם {html.escape(e['previous'])}")
    if nums:
        line += "  <i>(" + ", ".join(nums) + ")</i>"
    if not all_day and abs((e["t"] - open_ny).total_seconds()) <= NEAR_OPEN_MIN * 60:
        line += "  ⚠️ קרוב לפתיחה"
    return line


def build_message(events, open_ny):
    open_il = open_ny.astimezone(IL)
    day = DAYS_HE[open_il.weekday()]
    head = f"📊 <b>תדריך לפני הפתיחה – יום {day} {open_il.strftime('%d.%m')}</b>\nפתיחת NY: <b>{open_il.strftime('%H:%M')}</b> שעון ישראל"

    holidays = [e for e in events if e.get("impact") == "Holiday"]
    high = [e for e in events if e.get("impact") == "High"]
    med = [e for e in events if e.get("impact") == "Medium"]

    parts = [head]
    if holidays:
        parts.append("🏖 <b>חג בארה\"ב:</b> " + ", ".join(html.escape(h.get("title", "")) for h in holidays)
                     + "\nבדוק שעות מסחר – ייתכן שהשוק סגור או נסגר מוקדם.")
    if high:
        parts.append("🔴 <b>אירועים חזקים</b>\n" + "\n".join(fmt_event(e, open_ny) for e in high))
    if med:
        parts.append("🟠 <b>אירועים בינוניים</b>\n" + "\n".join(fmt_event(e, open_ny) for e in med))
    if not high and not med and not holidays:
        parts.append("✅ אין היום אירועים משמעותיים של הדולר.")

    near = [e for e in high if abs((e["t"] - open_ny).total_seconds()) <= NEAR_OPEN_MIN * 60]
    if near:
        parts.append("⚠️ <b>שים לב:</b> יש נתון חזק סמוך לפתיחה. התנודתיות עלולה להיות חריגה – שקול לחכות שהנר יסגר.")
    elif high:
        parts.append("💡 תכנן מראש: לא להיות בפוזיציה פתוחה ברגע של נתון חזק.")
    return "\n\n".join(parts)


def send_telegram(text):
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat:
        raise RuntimeError("חסרים TELEGRAM_BOT_TOKEN או TELEGRAM_CHAT_ID")
    data = urllib.parse.urlencode({
        "chat_id": chat, "text": text, "parse_mode": "HTML", "disable_web_page_preview": "true",
    }).encode()
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", data=data, timeout=30) as r:
        body = json.load(r)
    if not body.get("ok"):
        raise RuntimeError(f"טלגרם החזיר שגיאה: {body}")


def main():
    now = now_utc()
    ny_today = now.astimezone(NY).date()
    open_ny = datetime.combine(ny_today, OPEN_NY, NY)
    mins_to_open = (open_ny - now).total_seconds() / 60
    force = os.environ.get("FORCE") == "1"

    if ny_today.weekday() >= 5 and not force:
        print("סוף שבוע – לא שולח.")
        return 0
    if not (WINDOW_MIN <= mins_to_open <= WINDOW_MAX) and not force:
        print(f"מחוץ לחלון השליחה ({mins_to_open:.0f} דקות לפתיחה) – לא שולח.")
        return 0

    events = todays_events(load_calendar(), ny_today)
    msg = build_message(events, open_ny)
    if os.environ.get("DRY_RUN") == "1":
        print(msg)
        return 0
    send_telegram(msg)
    print("נשלח.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
