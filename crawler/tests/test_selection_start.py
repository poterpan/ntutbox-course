"""選課窗口開始時刻補正（selection_start）。標題與說明欄都取自校方行事曆的真實事件。"""
import datetime as dt
from pathlib import Path

import pytest

from models import CalendarEvent
from ntut_catalog.calendar_events import parse_calendar_events
from ntut_catalog.ics import TAIPEI, parse_ics, sort_key
from ntut_catalog.selection_start import correct_opening, correct_openings

SNAPSHOT_ICS = Path(__file__).parent / "fixtures" / "calendar" / "gcal-basic.ics"


def all_day(summary, start, end, description=None):
    return CalendarEvent(uid=f"u-{summary}-{start}", summary=summary, all_day=True,
                         start_date=start, end_date=end, description=description)


def timed(summary, start_at, end_at, description=None):
    return CalendarEvent(uid=f"u-{summary}-{start_at}", summary=summary, all_day=False,
                         start_at=start_at, end_at=end_at, description=description)


def last_day(ev: CalendarEvent) -> dt.date:
    """事件涵蓋的最後一天（與 App 的 lastDay 同義：結束在 00:00 → 前一天）。"""
    if ev.all_day:
        return dt.date.fromisoformat(ev.end_date)
    end = dt.datetime.fromisoformat(ev.end_at).astimezone(TAIPEI)
    return (end - dt.timedelta(seconds=1)).date()


# ----------------------------------------------------------------- 補正

@pytest.mark.parametrize("ev, start_at, end_at", [
    # 全天、標題寫部別 → 日 09:00／夜 15:00；結束＝inclusive 迄日隔天 00:00
    (all_day("加選及無紀錄退選(日間部17:00截止)", "2020-09-14", "2020-09-25"),
     "2020-09-14T09:00:00+08:00", "2020-09-26T00:00:00+08:00"),
    (all_day("加選及無紀錄退選(進修部21:00截止)", "2020-09-14", "2020-09-26"),
     "2020-09-14T15:00:00+08:00", "2020-09-27T00:00:00+08:00"),
    (all_day("進修部 111 學年度第 2 學期網路選課(21:00 截止)", "2022-12-26", "2023-01-07"),
     "2022-12-26T15:00:00+08:00", "2023-01-08T00:00:00+08:00"),
    # 標題沒寫部別：看說明欄的部別／截止時刻
    (all_day("加選及無紀錄退選", "2024-09-09", "2024-09-21", "進修部 21:00 截止"),
     "2024-09-09T15:00:00+08:00", "2024-09-22T00:00:00+08:00"),
    (all_day("加選及無紀錄退選、全民國防教育免修申請", "2024-09-09", "2024-09-20", "日間部 17:00 截止"),
     "2024-09-09T09:00:00+08:00", "2024-09-21T00:00:00+08:00"),
    (all_day("進修部113學年度第2學期網路選課", "2024-12-23", "2025-01-04", "21:00 截止"),
     "2024-12-23T15:00:00+08:00", "2025-01-05T00:00:00+08:00"),
    # 標題只有截止時刻
    (all_day("111 學年度第 1 學期網路選課(17:00 截止)", "2022-06-06", "2022-06-17"),
     "2022-06-06T09:00:00+08:00", "2022-06-18T00:00:00+08:00"),
    # 什麼線索都沒有 → 全校／日間部
    (all_day("112 學年度第 2 學期網路選課", "2023-12-25", "2024-01-05"),
     "2023-12-25T09:00:00+08:00", "2024-01-06T00:00:00+08:00"),
    # 單日全天
    (all_day("加選及無紀錄退選(日間部 17:00 截止)", "2022-09-12", "2022-09-12"),
     "2022-09-12T09:00:00+08:00", "2022-09-13T00:00:00+08:00"),
    # 有時刻、開始 00:00 → 只改開始，結束原樣
    (timed("115學年度第2學期網路選課(日間部/全校)", "2026-12-07T00:00:00+08:00",
           "2026-12-18T17:00:00+08:00", "17:00截止"),
     "2026-12-07T09:00:00+08:00", "2026-12-18T17:00:00+08:00"),
    (timed("進修部115學年度第2學期網路選課", "2026-12-07T00:00:00+08:00",
           "2026-12-19T21:00:00+08:00", "21:00截止"),
     "2026-12-07T15:00:00+08:00", "2026-12-19T21:00:00+08:00"),
    (timed("加選及無紀錄退選(進修部)", "2027-02-22T00:00:00+08:00",
           "2027-03-05T21:00:00+08:00", "21:00截止"),
     "2027-02-22T15:00:00+08:00", "2027-03-05T21:00:00+08:00"),
    # 沒寫部別，事件結束時刻 17:00 → 日間部
    (timed("加選及無紀錄退選", "2019-09-09T00:00:00+08:00", "2019-09-24T17:00:00+08:00"),
     "2019-09-09T09:00:00+08:00", "2019-09-24T17:00:00+08:00"),
    # 新生網路預選
    (timed("新生網路預選(日間部)", "2026-08-19T00:00:00+08:00", "2026-09-01T17:00:00+08:00",
           "17:00截止"),
     "2026-08-19T09:00:00+08:00", "2026-09-01T17:00:00+08:00"),
    (all_day("新生網路預選(進修部 21:00 截止) ", "2022-08-24", "2022-09-07"),
     "2022-08-24T15:00:00+08:00", "2022-09-08T00:00:00+08:00"),
    # 一筆涵蓋兩個部別 → 取較早開放的日間部 09:00；結束原樣（截止仍是進修部的 21:00）
    (all_day("新生網路預選(日間部 17:00 截止) (進修部 21:00 截止)", "2023-08-23", "2023-09-05"),
     "2023-08-23T09:00:00+08:00", "2023-09-06T00:00:00+08:00"),
    (all_day("新生網路預選", "2024-08-21", "2024-09-03", "日間部 17:00 截止；進修部 21:00 截止"),
     "2024-08-21T09:00:00+08:00", "2024-09-04T00:00:00+08:00"),
    (all_day("加選及無紀錄退選(日間部 17:00 截止，進修部 21:00 截止)", "2022-02-21", "2022-03-07"),
     "2022-02-21T09:00:00+08:00", "2022-03-08T00:00:00+08:00"),
    (timed("加選及無紀錄退選(日間部 17:00 截止，進修部 21:00 截止)、全民國防教育免修申請",
           "2026-02-23T00:00:00+08:00", "2026-03-09T21:00:00+08:00"),
     "2026-02-23T09:00:00+08:00", "2026-03-09T21:00:00+08:00"),
    (all_day("加選及無紀錄退選、全民國防教育免修申請", "2025-02-17", "2025-03-03",
             "(日間部 17:00 截止，進修部 21:00 截止)"),
     "2025-02-17T09:00:00+08:00", "2025-03-04T00:00:00+08:00"),
    # 結束在午夜（end-exclusive 寫法）也照補
    (timed("108-2網路選課", "2019-12-23T00:00:00+08:00", "2020-01-04T00:00:00+08:00"),
     "2019-12-23T09:00:00+08:00", "2020-01-04T00:00:00+08:00"),
])
def test_corrects_opening(ev, start_at, end_at):
    got = correct_opening(ev)
    assert (got.all_day, got.start_at, got.end_at) == (False, start_at, end_at)
    assert got.start_date is None and got.end_date is None
    # 其他欄位一個都不動
    assert got.model_dump(exclude={"all_day", "start_date", "end_date", "start_at", "end_at"}) \
        == ev.model_dump(exclude={"all_day", "start_date", "end_date", "start_at", "end_at"})
    # 涵蓋的日期範圍不變（不多一天也不少一天）
    first = ev.start_date or ev.start_at[:10]
    assert got.start_at[:10] == first
    assert last_day(got) == last_day(ev)


# ----------------------------------------------------------------- 不動

@pytest.mark.parametrize("ev", [
    # 已經有真實時刻
    timed("110 學年度第 2 學期網路選課(17:00截止)", "2022-01-03T09:00:00+08:00",
          "2022-01-14T17:00:00+08:00"),
    timed("加選及無紀錄退選(進修部21:00 截止) ", "2021-09-13T15:00:00+08:00",
          "2021-10-02T21:00:00+08:00"),
    # 沒有來源的窗口類型
    all_day("全民國防教育免修申請", "2026-09-07", "2026-09-18"),
    all_day("免修英文課程申請(大學部及五專部)", "2026-08-24", "2026-09-04"),
    all_day("期中撤選開始", "2026-10-05", "2026-10-05"),
    # 非選課事件
    all_day("開學", "2026-09-07", "2026-09-07"),
    timed("暑修集中繳費", "2019-06-04T13:30:00+08:00", "2019-06-04T16:30:00+08:00"),
])
def test_leaves_untouched(ev):
    assert correct_opening(ev) is ev


def test_does_not_create_inverted_range():
    """當天就結束、而且在開放時刻之前 → 資料不合理，不補。"""
    ev = timed("115學年度第2學期網路選課", "2026-12-07T00:00:00+08:00", "2026-12-07T08:00:00+08:00")
    assert correct_opening(ev) is ev


def test_idempotent_and_sorted():
    evs = [all_day("開學", "2026-12-07", "2026-12-07"),
           timed("進修部115學年度第2學期網路選課", "2026-12-07T00:00:00+08:00",
                 "2026-12-19T21:00:00+08:00"),
           timed("115學年度第2學期網路選課(日間部/全校)", "2026-12-07T00:00:00+08:00",
                 "2026-12-18T17:00:00+08:00")]
    once = correct_openings(sorted(evs, key=sort_key))
    assert once == sorted(once, key=sort_key)
    assert [e.start_at for e in once] == [None, "2026-12-07T09:00:00+08:00",
                                          "2026-12-07T15:00:00+08:00"]
    assert correct_openings(once) == once


# ----------------------------------------------------------------- 整份真實快照

def test_snapshot_only_selection_windows_change():
    text = SNAPSHOT_ICS.read_text(encoding="utf-8")
    raw = {e.uid: e for e in parse_ics(text)}
    feed = parse_calendar_events(text, today=dt.date(2026, 9, 16))
    changed = [(raw[e.uid], e) for e in feed.events if e != raw[e.uid]]
    assert len(feed.events) == len(raw)
    assert len(changed) == 63           # 全天 40＋開始 00:00 的 23
    for before, after in changed:
        assert any(k in before.summary for k in ("網路選課", "加選及無紀錄退選", "新生網路預選")), \
            before.summary
        assert after.start_at[11:19] in ("09:00:00", "15:00:00"), after
        text = before.summary + (before.description or "")
        evening_only = (("進修部" in text or "21:00" in text or (before.end_at or "")[11:16] == "21:00")
                        and "日間部" not in text and "17:00" not in text)
        assert (after.start_at[11:19] == "15:00:00") == evening_only, before.summary
        assert after.start_at[:10] == (before.start_date or before.start_at[:10])
        assert last_day(after) == last_day(before)
        if not before.all_day:
            assert after.end_at == before.end_at
    # 2026-12-07 的 115-2 預選
    by_summary = {e.summary: e for e in feed.events if e.start_at and e.start_at.startswith("2026-12-07")}
    assert by_summary["115學年度第2學期網路選課(日間部/全校)"].start_at == "2026-12-07T09:00:00+08:00"
    assert by_summary["進修部115學年度第2學期網路選課"].start_at == "2026-12-07T15:00:00+08:00"
