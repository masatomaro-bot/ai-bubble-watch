import os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import stress_ladder as sl

IDX = pd.bdate_range("2021-01-01", periods=1300)

def walk(seed, start=100, vol=0.01, drift=0.0):
    r = np.random.default_rng(seed).normal(drift, vol, len(IDX))
    return pd.Series(start * np.exp(np.cumsum(r)), index=IDX)

def test_lines_exclude_today():
    s = pd.Series(np.r_[np.full(70, 10.0), 5.0], index=IDX[:71])
    st = sl.status_series(s, "up_good")
    assert st.iloc[-1] == "break"           # 当日の5は過去60日の安値10を割った
    bad, _ = sl.lines_series(s, "up_good")
    assert bad.iloc[-1] == 10.0

def test_down_good_mirror_and_fixed():
    s = pd.Series(np.r_[np.full(70, 0.9), 1.05], index=IDX[:71])
    assert sl.status_series(s, "down_good", fixed_bad=1.0).iloc[-1] == "break"
    s2 = pd.Series(np.r_[np.full(70, 0.9), 0.8], index=IDX[:71])
    assert sl.status_series(s2, "down_good", fixed_bad=1.0).iloc[-1] == "recovered"

def test_diff_units():
    assert sl.diff(3.0, 3.25, "pct") == 25
    assert sl.diff(20, 22.5, "level") == 2.5
    assert sl.diff(100, 110, "price") == 10.0

def test_break_events_gap():
    st = pd.Series(["between"] * 5 + ["break"] * 3 + ["between"] * 3 + ["break"] + ["between"] * 20 + ["break"], index=IDX[:33])
    ev = sl.break_events(st)
    assert ev == [IDX[5], IDX[32]]          # 3日後の再割れは同じ1回、20日後は別の回

def test_build_end_to_end():
    closes = {t: walk(i, drift=0.0002) for i, t in enumerate(sl.YF_TICKERS)}
    closes["^VIX"] = walk(90, 18, 0.05); closes["^VIX3M"] = walk(91, 20, 0.03)
    hist = {t: pd.DataFrame({"Open": s, "High": s * 1.01, "Low": s * 0.99, "Close": s}) for t, s in closes.items()}
    fred = {s["id"]: walk(i + 50, 4, 0.01) for i, s in enumerate(sl.SPECS) if s["src"] == "fred"}
    res = sl.build(hist, closes, fred)
    json.dumps(res, allow_nan=False)
    assert set(res["items"]) == {s["key"] for s in sl.SPECS}
    hyg = res["items"]["hyg"]
    assert "o" in hyg["chart"] and len(hyg["chart"]["dates"]) == sl.CHART_DAYS
    assert hyg["check"]["events"] > 0 and hyg["check"]["base_avg_fwd"] is not None
    assert res["items"]["us2y"]["status"] == "na" or res["items"]["us2y"]["dir"] == "info"
    assert res["summary"]["judged"] >= 10
    assert isinstance(res["reads"], list)

def test_missing_series_is_na():
    res = sl.build({}, {}, {})
    assert all(v["status"] == "na" for v in res["items"].values())
    assert res["summary"]["state"] == "na"

def test_is_near_uses_own_10d_move():
    assert sl.is_near("between", 1, -1, "down_good") is True      # 1bp先、10日で1bp動いた
    assert sl.is_near("between", 38, 8, "down_good") is False     # 38bp先、10日で8bp
    assert sl.is_near("break", 0.1, 5, "up_good") is False        # 割れは接近ではない
    assert sl.is_near("na", 1, 5, "info") is False

def test_is_near_when_line_is_within_a_normal_day():
    # 2026-12-30のHYG：悪化線まで0.17%、10日の変化0.01%。ふだんの1日の動きより近ければ接近
    assert sl.is_near("between", -0.17, 0.01, "up_good", 0.25) is True
    assert sl.is_near("between", -0.17, 0.01, "up_good", 0.1) is False
    assert sl.is_near("between", -0.17, 0, "up_good", 0.25) is True
    assert sl.is_near("break", -0.17, 0.01, "up_good", 0.25) is False


def test_history_accumulates_by_date():
    seed = [{"date": "2026-12-29", "state": "ng", "recovered": 7, "break": 2, "judged": 15}]
    summ = {"state": "ng", "recovered": ["a"], "break": [], "judged": 3}
    h = sl.update_history(None, {"date": "2026-12-30", "summary": summ}, seed)
    assert [r["date"] for r in h] == ["2026-12-29", "2026-12-30"] and h[-1]["recovered"] == 1
    again = sl.update_history({"history": h}, {"date": "2026-12-30", "summary": {**summ, "recovered": ["a", "b"]}}, seed)
    assert len(again) == 2 and again[-1]["recovered"] == 2
    assert sl.update_history({"history": h}, {"date": "2026-12-31", "summary": {"state": "na"}}) == h


def test_changes_and_watch():
    base = {"date": "2026-12-10", "items": {"a": {"status": "between", "near": False}, "b": {"status": "between", "near": True}, "c": {"status": "break", "near": False}}, "summary": {"watch": "毎朝"}}
    curr = {"date": "2026-12-11", "items": {"a": {"status": "break"}, "b": {"status": "recovered", "near": False}, "c": {"status": "break"}}, "summary": {"watch": "毎朝"}}
    ch = sl.compute_changes(base, curr)
    assert ch["new_break"] == ["a"] and ch["cleared"] == ["b"] and ch["watch_changed"] is False
    s = sl.slim({**curr, "items": {"a": {"status": "break", "chart": [1, 2]}}})
    assert "chart" not in s["items"]["a"]

def test_summary_watch_mode():
    items = {"x": {"key": "x", "group": "A", "status": "recovered", "near": False}, "y": {"key": "y", "group": "A", "status": "between", "near": True}}
    assert sl.summarize(items)["watch"] == "毎朝"
    items["y"]["near"] = False
    assert sl.summarize(items)["watch"] == "週1回"
