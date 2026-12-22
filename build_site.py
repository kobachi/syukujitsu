#!/usr/bin/env python3
"""syukujitsu.ics から GitHub Pages 用のコンテンツを public/ に作る。

使い方:
    python3 build_site.py

- 見た目は templates/ (index.html, style.css) にあり、このスクリプトは
  テンプレートに渡すデータだけを作る。
- 今年 (日本時間) から、祝日データがある最後の年までのカレンダーを出す。
"""
import calendar
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parent
ICS = ROOT / "syukujitsu.ics"
TEMPLATES = ROOT / "templates"
PUBLIC = ROOT / "public"
JST = timezone(timedelta(hours=9), "JST")
SUNDAY = 6  # date.weekday()


def unescape(text):
    out, chars = [], iter(text)
    for ch in chars:
        if ch == "\\":
            ch = next(chars, "")
            ch = "\n" if ch in "nN" else ch
        out.append(ch)
    return "".join(out)


def load_ics(path):
    """syukujitsu2ics.py が作った .ics を読む。

    (単発の祝日 {日付: 名称}, 毎年の祝日 {(月, 日): 名称}, 最終更新日時) を返す。
    """
    text = path.read_bytes().decode("utf-8").replace("\r\n ", "")
    single, yearly, modified, event = {}, {}, None, None
    for line in text.splitlines():
        key, _, value = line.partition(":")
        key = key.partition(";")[0]
        if line == "BEGIN:VEVENT":
            event = {}
        elif line == "END:VEVENT":
            day = datetime.strptime(event["DTSTART"], "%Y%m%d").date()
            name = unescape(event["SUMMARY"])
            if event.get("RRULE") == "FREQ=YEARLY":
                yearly[day.month, day.day] = name
            else:
                single[day] = name
            event = None
        elif event is not None:
            event[key] = value
        elif key == "LAST-MODIFIED":
            modified = datetime.strptime(value, "%Y%m%dT%H%M%SZ")
            modified = modified.replace(tzinfo=timezone.utc)
    return single, yearly, modified


def build_month(year, month, holiday_name):
    weeks = []
    for week in calendar.Calendar(firstweekday=SUNDAY).monthdatescalendar(year, month):
        weeks.append([
            {
                "day": d.day,
                "iso": d.isoformat(),
                "sunday": d.weekday() == SUNDAY,
                "holiday": holiday_name(d),
            } if d.month == month else None  # 前後の月の日は空欄
            for d in week
        ])
    holidays = [c for week in weeks for c in week if c and c["holiday"]]
    return {"month": month, "weeks": weeks, "holidays": holidays}


def build_context(today):
    single, yearly, modified = load_ics(ICS)

    def holiday_name(d):
        return single.get(d) or yearly.get((d.month, d.day))

    last_year = max(today.year, max(single).year)
    return {
        "last_modified": modified.astimezone(JST) if modified else None,
        "ics_name": ICS.name,
        "years": [
            {
                "year": y,
                "months": [build_month(y, m, holiday_name) for m in range(1, 13)],
            }
            for y in range(today.year, last_year + 1)
        ],
    }


def main():
    context = build_context(datetime.now(JST).date())
    env = Environment(
        loader=FileSystemLoader(TEMPLATES),
        autoescape=True,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
    )
    html = env.get_template("index.html").render(context)

    PUBLIC.mkdir(exist_ok=True)
    (PUBLIC / "index.html").write_text(html, encoding="utf-8")
    shutil.copyfile(TEMPLATES / "style.css", PUBLIC / "style.css")
    shutil.copyfile(ICS, PUBLIC / ICS.name)
    years = [y["year"] for y in context["years"]]
    print(f"public/ を作成しました ({years[0]}〜{years[-1]}年)")


if __name__ == "__main__":
    main()
