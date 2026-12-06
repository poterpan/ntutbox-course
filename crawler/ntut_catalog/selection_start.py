"""選課窗口開始時刻補正。

教務處在 Google 日曆建選課窗口時只填日期（全天事件）或 00:00，說明欄歷年只寫截止時刻、
從不寫開始時刻；實際上系統是白天才開。不補的話 App 與週次表都會把窗口當成午夜就開。

只動「全天」或「開始時刻剛好 00:00」的事件，且只補有明確來源的窗口類型。
結束一律不動：全天事件轉成有時刻時，結束取 inclusive 迄日的隔天 00:00（等同 ics 原本的
end-exclusive DTEND），涵蓋的日期範圍不變。
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import logging
import re
from typing import List, Optional, Sequence

from models import CalendarEvent
from ntut_catalog.ics import TAIPEI, sort_key

logger = logging.getLogger(__name__)

DAY = "day"
EVENING = "evening"
_DIVISION_WORD = {DAY: "日間部", EVENING: "進修部"}
# 截止時刻 → 部別（校方慣例：日間部 17:00、進修部 21:00）
_DEADLINE_DIVISION = {dt.time(17, 0): DAY, dt.time(21, 0): EVENING}
_TIME = re.compile(r"(\d{1,2})\s*[:：]\s*(\d{2})")


@dataclasses.dataclass(frozen=True)
class OpeningRule:
    name: str
    title: re.Pattern
    day: dt.time
    evening: dt.time
    exclude: Optional[re.Pattern] = None


# 每條規則的開始時刻都必須有明確來源。沒有來源的窗口類型（全民國防教育免修申請、免修英文、
# 期中撤選）不列，維持原樣。
OPENING_RULES: Sequence[OpeningRule] = (
    # 期末預選（校方稱「網路選課」）。
    # 日間部 09:00：cwish 說明頁 CWShowNote.jsp（115-1、115-2）；教務處調課暨期末預選公告
    #   https://oaa.ntut.edu.tw/var/file/8/1008/img/202198908.pdf（112-1）、
    #   https://oaa.ntut.edu.tw/var/file/8/1008/img/371129431.pdf（113-1）；
    #   行事曆留下的時刻「110 學年度第 2 學期網路選課(17:00截止)」2022-01-03 09:00。
    # 進修部 15:00：cwish 說明頁 CWShowNote.jsp（115-1、115-2）；進修部網路選課須知
    #   https://wwwoce.ntut.edu.tw/var/file/33/1033/img/2052/179500130.pdf（105-1）。
    OpeningRule(
        name="preselection",
        title=re.compile(r"網路選課"),
        exclude=re.compile(r"新生|公告|說明|結果"),
        day=dt.time(9, 0),
        evening=dt.time(15, 0),
    ),
    # 開學後加退選（校方稱「加選及無紀錄退選」）。
    # 日間部 09:00：教務處日間部舊生註冊須知（112-1～115-1），如
    #   https://oaa.ntut.edu.tw/var/file/8/1008/img/2867/810968687.pdf（115-1「9月7日(一)09:00起」）、
    #   https://oaa.ntut.edu.tw/var/file/8/1008/img/2867/255049978.pdf（114-2）。
    # 進修部 15:00：單一來源——只有行事曆留下的一筆「加選及無紀錄退選(進修部21:00 截止)」
    #   2021-09-13 15:00（110-1），沒有找到學校文件；與其他進修部窗口一致而採用。
    OpeningRule(
        name="post_start_add_drop",
        title=re.compile(r"加選及無紀錄退選"),
        day=dt.time(9, 0),
        evening=dt.time(15, 0),
    ),
    # 新生網路預選。
    # 日間部 09:00、進修部 15:00：新生選課系統說明頁（115-1「日間部 115年08月19日 09:00」
    #   「進修部 115年08月19日 15:00」）；日間部另見國際處新生入學須知
    #   https://oia.ntut.edu.tw/var/file/32/1032/img/2026FallEnrollmentNotice-Undergradaute.pdf。
    OpeningRule(
        name="freshman_preselection",
        title=re.compile(r"新生網路預選"),
        day=dt.time(9, 0),
        evening=dt.time(15, 0),
    ),
)


def _rule_for(ev: CalendarEvent) -> Optional[OpeningRule]:
    for rule in OPENING_RULES:
        if rule.title.search(ev.summary) and not (rule.exclude and rule.exclude.search(ev.summary)):
            return rule
    return None


def _division(ev: CalendarEvent) -> Optional[str]:
    """事件屬於哪個部別；一筆涵蓋兩個部別 → None。

    標題寫了部別就照標題。沒寫的看說明欄與截止時刻（17:00＝日間部、21:00＝進修部）；
    什麼線索都沒有 → 日間部：沒標部別的那筆是全校／日間部的（115-2 標題直接寫「(日間部/全校)」，
    110-2 未標部別的那筆留下的也是 09:00）。
    """
    in_title = {d for d, w in _DIVISION_WORD.items() if w in ev.summary}
    if in_title:
        return in_title.pop() if len(in_title) == 1 else None

    text = ev.summary + " " + (ev.description or "")
    hints = {d for d, w in _DIVISION_WORD.items() if w in text}
    for m in _TIME.finditer(text):
        h, mi = int(m.group(1)), int(m.group(2))
        if h < 24 and mi < 60 and (d := _DEADLINE_DIVISION.get(dt.time(h, mi))):
            hints.add(d)
    if not ev.all_day and ev.end_at:
        d = _DEADLINE_DIVISION.get(dt.datetime.fromisoformat(ev.end_at).astimezone(TAIPEI).time())
        if d:
            hints.add(d)
    if len(hints) > 1:
        return None
    return hints.pop() if hints else DAY


def _starts_at_midnight(ev: CalendarEvent) -> bool:
    if ev.all_day:
        return True
    return dt.datetime.fromisoformat(ev.start_at).astimezone(TAIPEI).time() == dt.time(0)


def correct_opening(ev: CalendarEvent) -> CalendarEvent:
    """單筆事件的開始時刻補正；不符條件的原樣回傳（同一個物件）。"""
    rule = _rule_for(ev)
    if rule is None or not _starts_at_midnight(ev):
        return ev
    # 一筆涵蓋兩個部別（None）放不下兩個開始時刻 → 取較早開放的日間部。
    opening = rule.evening if _division(ev) == EVENING else rule.day

    if ev.all_day:
        start = dt.datetime.combine(dt.date.fromisoformat(ev.start_date), opening, TAIPEI)
        last = dt.date.fromisoformat(ev.end_date or ev.start_date)
        end = dt.datetime.combine(last + dt.timedelta(days=1), dt.time(0), TAIPEI)
    else:
        old = dt.datetime.fromisoformat(ev.start_at).astimezone(TAIPEI)
        start = dt.datetime.combine(old.date(), opening, TAIPEI)
        end = dt.datetime.fromisoformat(ev.end_at or ev.start_at).astimezone(TAIPEI)
        if end <= start:          # 當天就結束、而且在開放時刻之前：資料不合理，不動
            return ev
    return ev.model_copy(update=dict(
        all_day=False, start_date=None, end_date=None,
        start_at=start.isoformat(), end_at=end.isoformat(),
    ))


def correct_openings(events: List[CalendarEvent]) -> List[CalendarEvent]:
    """整份補正，並依 `ics.sort_key` 重排（全天轉有時刻後，同日內的位置會變）。"""
    out = [correct_opening(e) for e in events]
    changed = sum(a is not b for a, b in zip(events, out))
    if changed:
        logger.info("選課窗口開始時刻補正：%d 筆", changed)
    return sorted(out, key=sort_key)
