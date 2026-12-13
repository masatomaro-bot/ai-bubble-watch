"""
validate_stress_lines.py
========================
1段目(外側のストレス)の「悪化線割れ」が、株の「もう一段」の合図か「反発」の合図かを
別の角度から検証する(2026-12-13 追加)。結果は docs/data/stress_ladder_validation.json。

stress_ladder.py の簡易検証(過去5年・20日後の平均だけ)を、次の5点で強める:
  1. 長い履歴 … S&P500(^GSPC)と各指標を取れる限り過去まで(VIXは1990年〜)。
                2008年・2020年・2022年の下落相場を含める。
  2. 結果の物差しを割合に … 「割れた後N日で株が下にあった割合」と
                「割れた後20日以内に、割れた日からさらに5%下げた割合」(＝もう一段)。
                どちらも「全営業日」の割合と比べる。
  3. 条件を変えても同じ向きか … 悪化線の期間(20/60/120日)×見る日数(5/20/60日)の9通りで、
                平時より悪い(もう一段)/良い(反発)のどちらに出たかを数え、同じ向きの割合を出す。
  4. 偶然でないか … 同じ回数の日をランダムに選ぶ試行を5,000回行い、
                実際の結果より極端になる割合(p値)を出す。重なりを避け、割れは20営業日に1回まで数える。
  5. 時期を分けても同じか … 2015年より前/以降で別々に集計する。
加えて「信用が崩れていない時の恐怖・金利の急騰」と「信用も崩れている時」を分けて集計する
(信用の判定は長い履歴がある Moody's Baa社債と10年債の差 BAA10Y の悪化線)。
"""

from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_PATH = os.path.join(HERE, "..", "docs", "data", "stress_ladder_validation.json")

LOOKBACKS = [20, 60, 120]
HORIZONS = [5, 20, 60]
MAIN_LB, MAIN_H = 60, 20
DD_PCT = 5.0       # 「もう一段」= 割れた日から20日以内にさらに5%下げた
EVENT_GAP = 20     # 割れは20営業日に1回まで(重なり除去)
N_PERM = 5000
SPLIT = "2015-01-01"
RNG = np.random.default_rng(20261213)

# key, 名前, 取得元, ID, 向き(up_good=小さいほど悪い / down_good=大きいほど悪い), グループ
SPECS = [
    ("baa10y", "Baa社債−10年債(長期の信用)", "fred", "BAA10Y", "down_good", "credit"),
    ("hy_oas", "ハイイールド債スプレッド", "fred", "BAMLH0A0HYM2", "down_good", "credit"),
    ("ccc_oas", "CCC格スプレッド", "fred", "BAMLH0A3HYC", "down_good", "credit"),
    ("ig_oas", "投資適格債スプレッド", "fred", "BAMLC0A0CM", "down_good", "credit"),
    ("hyg", "HYG", "yf", "HYG", "up_good", "credit"),
    ("hyg_ief", "HYG÷IEF", "ratio", ("HYG", "IEF"), "up_good", "credit"),
    ("lqd_ief", "LQD÷IEF(投資適格の信用)", "ratio", ("LQD", "IEF"), "up_good", "credit"),
    ("vix", "VIX", "yf", "^VIX", "down_good", "fear"),
    ("vix_term", "VIX÷VIX3M", "ratio", ("^VIX", "^VIX3M"), "down_good", "fear"),
    ("move", "MOVE", "yf", "^MOVE", "down_good", "fear"),
    ("us10y", "米10年債利回り", "fred", "DGS10", "down_good", "rates"),
    ("real10y", "米10年実質金利", "fred", "DFII10", "down_good", "rates"),
    ("dxy", "ドル指数", "yf", "DX-Y.NYB", "down_good", "flow"),
    ("usdjpy", "ドル円(円高方向)", "yf", "JPY=X", "up_good", "flow"),
    ("bizd", "BIZD", "yf", "BIZD", "up_good", "ai_funding"),
    ("alt_managers", "運用会社4社(BX・APO・ARES・OWL)", "basket", ("BX", "APO", "ARES", "OWL"), "up_good", "ai_funding"),
]


def _r(v, n=1):
    return None if v is None or pd.isna(v) else round(float(v), n)


def break_flags(s: pd.Series, direction: str, lb: int) -> pd.Series:
    if direction == "up_good":
        bad = s.rolling(lb, min_periods=lb).min().shift(1)
        return s < bad
    bad = s.rolling(lb, min_periods=lb).max().shift(1)
    return s > bad


def events_from(flags: pd.Series, gap: int = EVENT_GAP) -> list:
    out, last = [], None
    idx = list(flags.index)
    for i, f in enumerate(flags.values):
        if f and (last is None or i - last > gap):
            out.append(idx[i])
            last = i
    return out


def outcomes(spx: pd.Series, h: int) -> tuple[pd.Series, pd.Series]:
    """各日の h日後騰落率(%) と 『20日以内にさらに5%下げた』フラグ。"""
    fwd = (spx.shift(-h) / spx - 1) * 100
    fut_min = spx[::-1].rolling(20, min_periods=20).min()[::-1].shift(-1)
    dd = ((fut_min / spx - 1) * 100 <= -DD_PCT).where(fut_min.notna())
    return fwd, dd


def perm_p(sample: np.ndarray, pool: np.ndarray, stat) -> float | None:
    """同じ件数をランダムに選んだとき、実際以上に平時から離れる割合(両側)。"""
    if len(sample) < 3 or len(pool) < 50:
        return None
    base = stat(pool)
    obs = abs(stat(sample) - base)
    draws = np.array([stat(RNG.choice(pool, size=len(sample), replace=False)) for _ in range(N_PERM)])
    return float((np.abs(draws - base) >= obs).mean())


def analyze(s: pd.Series, direction: str, spx: pd.Series, credit_break: pd.Series | None = None) -> dict:
    s = s.dropna()
    s = s[~s.index.duplicated()]
    common = spx.index[(spx.index >= s.index[0]) & (spx.index <= s.index[-1])]
    s = s.reindex(common, method="ffill").dropna()
    sp = spx.reindex(s.index)
    res = {"start": s.index[0].strftime("%Y-%m-%d"), "end": s.index[-1].strftime("%Y-%m-%d"),
           "years": _r((s.index[-1] - s.index[0]).days / 365.25)}

    # 3. 9通りの頑健性
    grid, signs = [], []
    for lb in LOOKBACKS:
        flags = break_flags(s, direction, lb)
        ev = events_from(flags)
        for h in HORIZONS:
            fwd, _ = outcomes(sp, h)
            pool = fwd.dropna()
            vals = fwd.reindex(ev).dropna()
            if len(vals) < 3:
                continue
            down_ev, down_base = 100 * (vals < 0).mean(), 100 * (pool < 0).mean()
            sign = "もう一段" if down_ev > down_base else "反発"
            signs.append(sign)
            grid.append({"lookback": lb, "horizon": h, "events": len(vals),
                         "down_share": _r(down_ev), "base_down_share": _r(down_base),
                         "avg": _r(vals.mean(), 2), "base_avg": _r(pool.mean(), 2), "side": sign})
    res["grid"] = grid
    if signs:
        main_side = max(set(signs), key=signs.count)
        res["robust_side"] = main_side
        res["robust_share"] = _r(100 * signs.count(main_side) / len(signs), 0)
        res["robust_n"] = len(signs)

    # 1・2・4. 主条件(60日線・20日後)
    flags = break_flags(s, direction, MAIN_LB)
    ev = events_from(flags)
    fwd, dd = outcomes(sp, MAIN_H)
    pool_f, pool_d = fwd.dropna(), dd.dropna().astype(float)
    vf, vd = fwd.reindex(ev).dropna(), dd.reindex(ev).dropna().astype(float)
    main = {"events": len(vf)}
    if len(vf):
        main.update({
            "down_share": _r(100 * (vf < 0).mean()), "base_down_share": _r(100 * (pool_f < 0).mean()),
            "deeper_share": _r(100 * vd.mean()) if len(vd) else None, "base_deeper_share": _r(100 * pool_d.mean()),
            "avg": _r(vf.mean(), 2), "base_avg": _r(pool_f.mean(), 2),
            "p_down": _r(perm_p((vf < 0).astype(float).values, (pool_f < 0).astype(float).values, np.mean), 3),
            "p_deeper": _r(perm_p(vd.values, pool_d.values, np.mean), 3) if len(vd) >= 3 else None,
            "dates": [d.strftime("%Y-%m-%d") for d in ev],
        })
    res["main"] = main

    # 5. 時期分け
    halves = {}
    for name, sel in (("before_2015", lambda d: d < pd.Timestamp(SPLIT)), ("since_2015", lambda d: d >= pd.Timestamp(SPLIT))):
        e = [d for d in ev if sel(d)]
        v = fwd.reindex(e).dropna()
        p = pool_f[[sel(d) for d in pool_f.index]]
        if len(v) >= 3:
            halves[name] = {"events": len(v), "down_share": _r(100 * (v < 0).mean()), "base_down_share": _r(100 * (p < 0).mean())}
    res["halves"] = halves

    # 信用の状態で分ける(恐怖・金利・資金の流れのみ)
    if credit_break is not None:
        cb = credit_break.reindex(s.index, method="ffill").fillna(False)
        split = {}
        for name, want in (("credit_ok", False), ("credit_broken", True)):
            e = [d for d in ev if bool(cb.loc[d]) == want]
            v, w = fwd.reindex(e).dropna(), dd.reindex(e).dropna().astype(float)
            if len(v) >= 3:
                split[name] = {"events": len(v), "down_share": _r(100 * (v < 0).mean()),
                               "deeper_share": _r(100 * w.mean()) if len(w) else None,
                               "p_down": _r(perm_p((v < 0).astype(float).values, (pool_f < 0).astype(float).values, np.mean), 3)}
        res["by_credit"] = split
    return res


def verdict(r: dict) -> dict:
    """最後は割合で言い切る：もう一段/反発/どちらとも言えない。"""
    m = r.get("main") or {}
    if not m.get("events"):
        return {"label": "データ不足", "confidence": None}
    side = "もう一段" if m["down_share"] > m["base_down_share"] else "反発"
    agree = r.get("robust_share") if r.get("robust_side") == side else (100 - (r.get("robust_share") or 0))
    p = m.get("p_down")
    halves = r.get("halves", {})
    same_both = all((h["down_share"] > h["base_down_share"]) == (side == "もう一段") for h in halves.values()) if len(halves) == 2 else None
    strong = p is not None and p < 0.10 and agree is not None and agree >= 78 and same_both is not False
    weak = agree is not None and agree >= 67
    label = f"{side}(強い)" if strong else f"{side}(弱い)" if weak else "どちらとも言えない"
    return {"label": label, "side": side, "agree_share": _r(agree, 0), "p_down": p, "same_in_both_halves": same_both}


def fetch():
    sys.path.insert(0, HERE)
    import macro  # noqa: PLC0415
    from yf_retry import download_with_retry  # noqa: PLC0415
    tickers = sorted({"^GSPC"} | {t for _, _, src, i, _, _ in SPECS if src in ("yf", "ratio", "basket") for t in (i if isinstance(i, tuple) else (i,))})
    raw = download_with_retry(tickers, period="max", interval="1d", group_by="ticker", auto_adjust=True, progress=False, threads=True)
    closes = {}
    for t in tickers:
        try:
            c = raw[t]["Close"].dropna()
            if len(c):
                c.index = pd.to_datetime(c.index).tz_localize(None)
                closes[t] = c
        except Exception:  # noqa: BLE001
            pass
    fred = {}
    for _, _, src, i, _, _ in SPECS:
        if src == "fred":
            v = macro.fetch_fred(i)
            if v is not None:
                fred[i] = v
    return closes, fred, dict(getattr(macro, "FETCH_ERRORS", {}))


def series_for(spec, closes, fred):
    _, _, src, i, _, _ = spec
    if src == "yf":
        return closes.get(i)
    if src == "fred":
        return fred.get(i)
    if src == "ratio":
        a, b = closes.get(i[0]), closes.get(i[1])
        return (a / b).dropna() if a is not None and b is not None else None
    if src == "basket":
        parts = [closes[t].pct_change() for t in i if t in closes]
        if not parts:
            return None
        ret = pd.concat(parts, axis=1).mean(axis=1, skipna=True).dropna()  # 加わった日から均等に入る
        return 100 * (1 + ret).cumprod()
    return None


def build(closes, fred) -> dict:
    spx = closes.get("^GSPC")
    if spx is None:
        raise RuntimeError("S&P500が取得できない")
    baa = fred.get("BAA10Y")
    credit_break = None
    if baa is not None:
        b = baa.dropna()
        credit_break = break_flags(b, "down_good", MAIN_LB).rolling(20, min_periods=1).max().astype(bool)  # 直近20日に信用の割れ
    items = {}
    for spec in SPECS:
        key, label, _, _, direction, group = spec
        s = series_for(spec, closes, fred)
        if s is None or len(s.dropna()) < 300:
            items[key] = {"label": label, "group": group, "error": "データ不足または取得失敗"}
            continue
        r = analyze(s, direction, spx, credit_break if group in ("fear", "rates", "flow") else None)
        r.update({"label": label, "group": group})
        r["verdict"] = verdict(r)
        items[key] = r
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "method": {"benchmark": "S&P500(^GSPC)", "main": f"悪化線＝直近{MAIN_LB}営業日の安値/高値、{MAIN_H}営業日後",
                   "deeper": f"割れた日から{MAIN_H}営業日以内にさらに{DD_PCT:.0f}%下げた", "grid": "悪化線20/60/120日×5/20/60日後の9通り",
                   "perm": f"同件数のランダム抽出{N_PERM}回(両側)", "gap": f"割れは{EVENT_GAP}営業日に1回まで",
                   "credit_split": "直近20日にBaa−10年債スプレッドが60日高値を上抜けたか"},
        "items": items,
    }


def main() -> int:
    closes, fred, errors = fetch()
    result = build(closes, fred)
    result["fetch_errors"] = errors
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1, allow_nan=False)
    for k, v in result["items"].items():
        print(k, v.get("verdict"), (v.get("main") or {}).get("events"), v.get("start"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
