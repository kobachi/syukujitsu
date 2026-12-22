#!/usr/bin/env python3
"""内閣府の syukujitsu.csv を iCalendar (.ics) に変換する。

使い方:
    python3 syukujitsu2ics.py                  # 内閣府のサーバーからダウンロード
    python3 syukujitsu2ics.py syukujitsu.csv   # 手元のCSVを使う

出力はカレントディレクトリの syukujitsu.ics と result.txt。

- サーバーが返す Last-Modified を syukujitsu.ics の中に記録し、次回の実行時に
  比較する。Git はファイルの更新日時を保存しないため、更新日時では比較しない。
- 次の場合は syukujitsu.ics を作成・更新しない。
    - Last-Modified を取得できない、通信や変換に失敗した (終了コード 1)
    - 記録済みの Last-Modified と同じ (終了コード 0)
- 手元のCSVを指定した場合は、常に作り直す。
- result.txt には、成否にかかわらず実行日時と結果を毎回上書きする。
- 元日は毎年の繰り返し予定 1件、それ以外は単発の終日予定にする。
- 名称が「休日」だけの行は、振替休日か国民の休日かを判定する。
"""
import argparse
import csv
import io
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

CSV_URL = "https://www8.cao.go.jp/chosei/shukujitsu/syukujitsu.csv"
OUTPUT = "syukujitsu.ics"
RESULT = "result.txt"
JST = timezone(timedelta(hours=9), "JST")
NEW_YEAR = "元日"
UNNAMED = "休日"
ONE_DAY = timedelta(days=1)
SUNDAY = 6  # date.weekday()


class UpdateError(Exception):
    """syukujitsu.ics を更新できない理由を表す。"""


def parse_last_modified(header):
    """Last-Modified ヘッダーを日時 (UTC) にする。ない・不正なら None。"""
    if not header:
        return None
    try:
        return parsedate_to_datetime(header).astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def utc_stamp(dt):
    return dt.strftime("%Y%m%dT%H%M%SZ")


def format_jst(dt):
    return f"{dt.astimezone(JST):%Y-%m-%d %H:%M:%S} JST"


def recorded_last_modified():
    """既存の出力に記録した Last-Modified ("20260202T003017Z" 形式)。なければ None。"""
    try:
        with open(OUTPUT, encoding="utf-8") as f:
            for line in f:
                if line.startswith("LAST-MODIFIED:"):
                    return line.strip().partition(":")[2]
    except FileNotFoundError:
        pass
    return None


def write_ics(raw, modified=None):
    """CSV の内容を変換して書き出し、予定の件数を返す。"""
    ics = convert(parse(raw), modified)
    with open(OUTPUT, "w", encoding="utf-8", newline="") as f:
        f.write(ics)
    if modified:
        # 書き込むと更新日時が現在時刻になるため、必ず閉じた後に設定する
        os.utime(OUTPUT, (modified.timestamp(), modified.timestamp()))
    return ics.count("BEGIN:VEVENT")


def update_from_url(url):
    """必要な場合だけ CSV をダウンロードして出力を更新し、結果の文を返す。"""
    with urllib.request.urlopen(url, timeout=30) as res:
        # この時点で届いているのはヘッダー。更新不要なら本文は読まない。
        modified = parse_last_modified(res.headers.get("Last-Modified"))
        if modified is None:
            raise UpdateError("Last-Modified を取得できません")
        when = f"CSVの最終更新日時: {format_jst(modified)}"
        if utc_stamp(modified) == recorded_last_modified():
            return f"更新なし（{when}）"
        raw = res.read()
    return f"更新あり（{write_ics(raw, modified)}件、{when}）"


def update_from_file(path):
    with open(path, "rb") as f:
        return f"更新あり（{write_ics(f.read())}件、手元のCSVから作成）"


def write_result(started, result):
    with open(RESULT, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"実行日時: {format_jst(started)}\n結果: {result}\n")


def parse(raw):
    """CSV の内容を読み、{日付: 名称} を日付順で返す。"""
    holidays = {}
    rows = csv.reader(io.StringIO(raw.decode("cp932"), newline=""))
    next(rows)  # 見出し行
    for row in rows:
        if not row or not row[0].strip():
            continue
        y, m, d = map(int, row[0].split("/"))
        holidays[date(y, m, d)] = row[1].strip()
    if not holidays:
        raise ValueError("祝日のデータがありません")
    return dict(sorted(holidays.items()))


def resolve_unnamed(day, holidays):
    """名称が「休日」だけの日について (件名, 説明) を返す。判定不能なら None。"""

    def is_named(d):
        return d in holidays and holidays[d] != UNNAMED

    # 1. 振替休日 (祝日法第3条第2項)
    #    前日から、祝日が途切れない間だけさかのぼり、日曜の祝日を探す。
    #    2007年以降は 5/3(日)・5/4・5/5 → 5/6 のように、振替先が
    #    月曜とは限らないため、前日だけを見るのでは足りない。
    d = day - ONE_DAY
    while is_named(d):
        if d.weekday() == SUNDAY:
            name = holidays[d]
            return (
                f"振替休日（{name}）",
                f"{d.year}年{d.month}月{d.day}日（日）の{name}の振替休日",
            )
        d -= ONE_DAY

    # 2. 国民の休日 (祝日法第3条第3項): 前日と翌日がどちらも祝日
    #    両方に当てはまる日は振替休日が優先なので、必ず 1 の後に判定する。
    prev, nxt = day - ONE_DAY, day + ONE_DAY
    if is_named(prev) and is_named(nxt):
        return (
            "国民の休日",
            f"{prev.month}月{prev.day}日の{holidays[prev]}と"
            f"{nxt.month}月{nxt.day}日の{holidays[nxt]}に挟まれた休日",
        )
    return None


def escape(text):
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\n", "\\n")
    )


def fold(line):
    """1行を75オクテット以内に折り返す。UTF-8 の文字の途中では切らない。"""
    out, size = [], 0
    for ch in line:
        n = len(ch.encode("utf-8"))
        if size + n > 75:
            out.append("\r\n ")
            size = 1
        out.append(ch)
        size += n
    return "".join(out)


def vevent(day, summary, stamp, description=None, rrule=None):
    kind = "yearly" if rrule else "holiday"
    lines = [
        "BEGIN:VEVENT",
        # 日付から決まるUIDなので、再取り込みしても同じ予定として扱える
        f"UID:{day:%Y%m%d}-{kind}@syukujitsu2ics",
        f"DTSTAMP:{stamp}",
        f"DTSTART;VALUE=DATE:{day:%Y%m%d}",
        f"DTEND;VALUE=DATE:{day + ONE_DAY:%Y%m%d}",
    ]
    if rrule:
        lines.append(f"RRULE:{rrule}")
    lines.append(f"SUMMARY:{escape(summary)}")
    if description:
        lines.append(f"DESCRIPTION:{escape(description)}")
    lines += ["TRANSP:TRANSPARENT", "END:VEVENT"]
    return lines


def convert(holidays, modified=None):
    # Last-Modified を使うと、同じCSVからは常に同じ .ics ができ、余分な差分が出ない
    stamp = utc_stamp(modified or datetime.now(timezone.utc))
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//syukujitsu2ics//JA",
        "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH",
        "X-WR-CALNAME:日本の祝日",
    ]
    if modified:
        lines.append(f"LAST-MODIFIED:{stamp}")
    new_year_done = False
    for day, name in holidays.items():
        if name == NEW_YEAR:
            if not new_year_done:  # CSVで最初の元日を起点に1件だけ出力
                lines += vevent(day, name, stamp, rrule="FREQ=YEARLY")
                new_year_done = True
            continue
        description = None
        if name == UNNAMED:
            resolved = resolve_unnamed(day, holidays)
            if resolved:
                name, description = resolved
            else:
                print(f"警告: {day} の「休日」の理由を判定できません", file=sys.stderr)
        lines += vevent(day, name, stamp, description)
    lines.append("END:VCALENDAR")
    return "".join(fold(line) + "\r\n" for line in lines)


def main():
    p = argparse.ArgumentParser(description="syukujitsu.csv を .ics に変換する")
    p.add_argument("source", nargs="?", default=CSV_URL, help="CSVのパスまたはURL")
    args = p.parse_args()

    started = datetime.now(timezone.utc)
    code = 0
    try:
        if args.source.startswith(("http://", "https://")):
            result = update_from_url(args.source)
        else:
            result = update_from_file(args.source)
    except Exception as e:  # 失敗の理由も必ず result.txt に残す
        result = f"失敗（{type(e).__name__}: {e}）".replace("\n", " ")
        code = 1
    write_result(started, result)
    print(result, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
