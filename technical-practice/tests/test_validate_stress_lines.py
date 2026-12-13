import os, sys, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import validate_stress_lines as v

IDX = pd.bdate_range("2000-01-03", periods=4000)

def walk(seed, start=100, vol=0.01):
    return pd.Series(start * np.exp(np.cumsum(np.random.default_rng(seed).normal(0.0002, vol, len(IDX)))), index=IDX)

def test_events_gap():
    f = pd.Series([False, True, True, False] + [False] * 25 + [True], index=IDX[:30])
    assert v.events_from(f) == [IDX[1], IDX[29]]

def test_build_runs_and_verdicts():
    v.N_PERM = 200
    closes = {t: walk(i) for i, t in enumerate(["^GSPC", "HYG", "IEF", "LQD", "^VIX", "^VIX3M", "^MOVE", "DX-Y.NYB", "JPY=X", "BIZD", "BX", "APO", "ARES", "OWL"])}
    fred = {s[3]: walk(i + 40, 4) for i, s in enumerate(v.SPECS) if s[2] == "fred"}
    res = v.build(closes, fred)
    json.dumps(res, allow_nan=False)
    vix = res["items"]["vix"]
    assert vix["robust_n"] == 9 and "by_credit" in vix
    assert vix["verdict"]["label"]
    assert "by_credit" not in res["items"]["hyg"]

def test_crash_is_detected_as_deeper():
    v.N_PERM = 200
    spx = walk(1)
    s = walk(2, 20, 0.02)
    # 指標の急騰日を作り、その後株を10%下げる
    for k in range(300, 3800, 400):
        s.iloc[k] = s.iloc[k - 80:k].max() * 1.5
        spx.iloc[k + 1:] = spx.iloc[k + 1:] * 0.9
    r = v.analyze(s, "down_good", spx)
    assert r["main"]["deeper_share"] > r["main"]["base_deeper_share"]
    assert v.verdict(r)["side"] == "もう一段"
