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
