"""
stress_ladder.py
================
地合い回復ラダー 1段目「外側のストレス」の数値版(2026-12-13 追加)。

機関投資家が「ここを割るともう一段下げる」と見る外側の指標(信用・恐怖・資金の流れ・
金利・AI投資の資金調達)を集め、指標ごとに2本の線を機械的に引いて
docs/data/stress_ladder.json に書き出す。画面は docs/stress-ladder.js。

線の決め方(自前の数字は置かない。すべてデータから計算する):
  ・悪化線(割れたらもう一段) … 直近60営業日の安値(数値が小さいほど悪い指標)／高値(大きいほど悪い指標)。
                               当日を除いた60日で計算するので「今日割れた」が判定できる。
                               ダウ理論の「安値の切り下げ」をそのまま機械化したもの。
  ・回復線(越えたら回復)       … 50日線(50日平均)。
  ・例外: VIX÷VIX3M は「1を超える＝期間構造の逆転」が定義そのものなので、悪化線を1.0に固定する。

過去5年の検証(簡易):
  各指標が悪化線を割った日(10営業日ぶりの割れ)を拾い、その後20営業日のS&P500(SPY)の
  騰落率を、全営業日の平均と比べる。「この線を割ると本当にもう一段下げてきたか」の確認用。

取得:
  yfinance … HYG, IEF, ^VIX, ^VIX3M, ^MOVE, JPY=X, DX-Y.NYB, SPY, GLD, BTC-USD, BIZD, BX, APO, ARES, OWL
  FRED     … BAMLH0A3HYC(CCC), BAMLH0A0HYM2(HY), BAMLC0A0CM(IG), DGS10, DFII10, DGS2
  (FREDは macro.fetch_fred を使う。FRED_API_KEY があれば公式API)
取得できなかった指標は status="na" で残し、他は止めない。
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS_DATA = os.path.join(HERE, "..", "docs", "data")
OUT_PATH = os.path.join(DOCS_DATA, "stress_ladder.json")
SEED_PATH = os.path.join(os.path.dirname(OUT_PATH), "stress_history_seed.json")  # 2026-12-11〜30の判定(git履歴から起こした固定値)

LOOKBACK_LOW = 60     # 悪化線の計算期間(営業日)
REC_MA = 50           # 回復線(移動平均の日数)
CHART_DAYS = 130      # チャート表示(約半年)
FWD_DAYS = 20         # 検証：割れた後に見る営業日数
EVENT_GAP = 10        # 検証：これだけ割れていない日が続いた後の割れを1回と数える
HIST_PERIOD = "5y"

# key, 群, 表示名, 取得元, ID, 向き, 単位, 追加設定
#   向き: up_good=大きいほど良い / down_good=小さいほど良い
#   単位: price/ratio=%で距離, level=ポイント差, pct=金利・スプレッド(bp差)
SPECS = [
    # A 信用(先行順：弱い所から開く)
    dict(key="ccc_oas", group="A", label="CCC格スプレッド", src="fred", id="BAMLH0A3HYC", dir="down_good", unit="pct"),
    dict(key="hy_oas", group="A", label="ハイイールド債スプレッド", src="fred", id="BAMLH0A0HYM2", dir="down_good", unit="pct"),
    dict(key="hyg_ief", group="A", label="HYG÷IEF(金利の影響を除いた信用)", src="ratio", id=("HYG", "IEF"), dir="up_good", unit="ratio"),
    dict(key="hyg", group="A", label="HYG(ハイイールド債ETF)", src="yf", id="HYG", dir="up_good", unit="price", candle=True),
    dict(key="ig_oas", group="A", label="投資適格債スプレッド", src="fred", id="BAMLC0A0CM", dir="down_good", unit="pct"),
    # B 恐怖
    dict(key="vix_term", group="B", label="VIX÷VIX3M(期間構造)", src="ratio", id=("^VIX", "^VIX3M"), dir="down_good", unit="ratio", fixed_bad=1.0),
    dict(key="vix", group="B", label="VIX", src="yf", id="^VIX", dir="down_good", unit="level"),
    dict(key="move", group="B", label="MOVE指数(債券のボラティリティ)", src="yf", id="^MOVE", dir="down_good", unit="level"),
    # C 資金の流れ
    dict(key="usdjpy", group="C", label="ドル円", src="yf", id="JPY=X", dir="up_good", unit="price"),
    dict(key="dxy", group="C", label="ドル指数", src="yf", id="DX-Y.NYB", dir="down_good", unit="price"),
    dict(key="liquidation", group="C", label="換金売り(株・金・BTCの同時安)", src="liq", id=("SPY", "GLD", "BTC-USD"), dir="up_good", unit="price"),
    # D 金利
    dict(key="us10y", group="D", label="米10年債利回り", src="fred", id="DGS10", dir="down_good", unit="pct"),
    dict(key="real10y", group="D", label="米10年実質金利", src="fred", id="DFII10", dir="down_good", unit="pct"),
    dict(key="us2y", group="D", label="米2年債利回り", src="fred", id="DGS2", dir="info", unit="pct"),
    # E AI投資の資金調達
    dict(key="bizd", group="E", label="BIZD(BDC＝中堅企業向け貸付会社のETF)", src="yf", id="BIZD", dir="up_good", unit="price", candle=True),
    dict(key="alt_managers", group="E", label="プライベートクレジット運用会社(BX・APO・ARES・OWL 均等)", src="basket", id=("BX", "APO", "ARES", "OWL"), dir="up_good", unit="index"),
]

GROUPS = {
    "A": "信用(株より先に動きやすい)",
    "B": "恐怖の度合い(ボラティリティ)",
    "C": "資金の流れ(換金売り・巻き戻し)",
    "D": "金利",
    "E": "AI投資の資金調達",
}

YF_TICKERS = sorted({t for s in SPECS if s["src"] in ("yf", "ratio", "basket", "liq") for t in (s["id"] if isinstance(s["id"], tuple) else (s["id"],))} | {"SPY"})


# ---------------------------------------------------------------- 計算(純粋関数)

def _r(v, n=2):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) or pd.isna(v) else round(float(v), n)


def diff(a, b, unit):
    """a から見た b までの距離。pct=bp差、level=差、その他=%差。"""
    if a is None or b is None or pd.isna(a) or pd.isna(b):
        return None
    if unit == "pct":
        return _r((b - a) * 100, 0)
    if unit == "level":
        return _r(b - a, 2)
    if a == 0:
        return None
    return _r(100 * (b / a - 1), 2)


def typical_move(s: pd.Series, unit: str, window: int = LOOKBACK_LOW):
    """ふだんの1日の動き(直近60営業日の1日の変化の絶対値の平均)。単位は diff と同じ。"""
    prev = s.shift(1)
    d = (s - prev) * 100 if unit == "pct" else (s - prev) if unit == "level" else 100 * (s / prev - 1)
    d = d.abs().dropna().tail(window)
    return _r(d.mean(), 3) if len(d) else None


def is_near(status, dist_to_bad, change_10d, direction, day_move=None) -> bool:
    """接近＝次のどちらか。
    ・悪化線までの距離が、直近10日の変化幅より小さい(1回の10日分の動きで届く)
    ・悪化線までの距離が、ふだんの1日の動きより小さい(明日にも届く。2026-12-31 追加。
      10日の変化がほぼ0だと、線の目の前でも「接近」と出なかったため)
    自前の閾値は置かず、その指標自身の最近の動きの大きさで測る。"""
    if direction == "info" or status in ("break", "na") or dist_to_bad is None:
        return False
    if change_10d and abs(dist_to_bad) <= abs(change_10d):
        return True
    return bool(day_move) and abs(dist_to_bad) <= abs(day_move)


def lines_series(s: pd.Series, direction: str, fixed_bad: float | None = None):
    """各日の悪化線(当日を除く60日の安値/高値)と回復線(50日平均)。"""
    if fixed_bad is not None:
        bad = pd.Series(fixed_bad, index=s.index)
    elif direction == "up_good":
        bad = s.rolling(LOOKBACK_LOW, min_periods=LOOKBACK_LOW).min().shift(1)
    else:
        bad = s.rolling(LOOKBACK_LOW, min_periods=LOOKBACK_LOW).max().shift(1)
    rec = s.rolling(REC_MA, min_periods=REC_MA).mean()
    return bad, rec


def status_series(s: pd.Series, direction: str, fixed_bad: float | None = None) -> pd.Series:
    """break=悪化線割れ / between=未回復 / recovered=回復線の向こう / na"""
    bad, rec = lines_series(s, direction, fixed_bad)
    out = pd.Series("na", index=s.index, dtype=object)
    if direction == "info":
        return out
    ok = bad.notna() & rec.notna() & s.notna()
    if direction == "up_good":
        brk, recd = s < bad, s >= rec
    else:
        brk, recd = s > bad, s <= rec
        if fixed_bad is not None:
            recd = recd & (s < fixed_bad)
    out[ok] = "between"
    out[ok & recd] = "recovered"
    out[ok & brk] = "break"
    return out


def break_events(status: pd.Series) -> list:
    """EVENT_GAP日以上割れていなかった後に、初めて割れた日。"""
    events, last_break = [], None
    for i, (d, st) in enumerate(status.items()):
        if st == "break":
            if last_break is None or i - last_break > EVENT_GAP:
                events.append(d)
            last_break = i
    return events


def forward_check(status: pd.Series, spy: pd.Series | None) -> dict | None:
    """割れた日の後20営業日のSPY騰落率を、全営業日の平均と比べる。"""
    if spy is None or spy.empty:
        return None
    spy = spy.dropna()
    st = status.reindex(spy.index, method="ffill")
    fwd = (spy.shift(-FWD_DAYS) / spy - 1) * 100
    base = fwd.dropna()
    ev = [d for d in break_events(st) if d in fwd.index and pd.notna(fwd.loc[d])]
    if base.empty:
        return None
    vals = fwd.loc[ev] if ev else pd.Series(dtype=float)
    return {
        "events": len(ev),
        "avg_fwd": _r(vals.mean()) if len(vals) else None,
        "neg_share": _r(100 * (vals < 0).mean(), 0) if len(vals) else None,
        "base_avg_fwd": _r(base.mean()),
        "base_neg_share": _r(100 * (base < 0).mean(), 0),
        "last_events": [d.strftime("%Y-%m-%d") for d in ev[-5:]],
        "fwd_days": FWD_DAYS,
        "years": _r((spy.index[-1] - spy.index[0]).days / 365.25, 1),
    }


def evaluate(spec: dict, s: pd.Series | None, ohlc: pd.DataFrame | None = None, spy: pd.Series | None = None) -> dict:
    base = {k: spec[k] for k in ("key", "group", "label", "dir", "unit")}
    base["source"] = f"{'FRED' if spec['src'] == 'fred' else 'Yahoo Finance'} {spec['id'] if isinstance(spec['id'], str) else '/'.join(spec['id'])}"
    if s is None or s.dropna().size < LOOKBACK_LOW + 5:
        return {**base, "status": "na", "error": "データ不足または取得失敗"}
    s = s.dropna().astype(float)
    fixed = spec.get("fixed_bad")
    bad, rec = lines_series(s, spec["dir"], fixed)
    sma200 = s.rolling(200, min_periods=200).mean()
    st = status_series(s, spec["dir"], fixed)
    last = float(s.iloc[-1])
    i10 = -11 if len(s) > 11 else 0
    hist5 = s[s.index >= s.index[-1] - pd.DateOffset(years=5)]
    tail = s.tail(CHART_DAYS)
    chart = {
        "dates": [d.strftime("%Y-%m-%d") for d in tail.index],
        "sma50": [_r(v, 4) for v in rec.loc[tail.index]],
        "sma200": [_r(v, 4) for v in sma200.loc[tail.index]],
        "bad": [_r(v, 4) for v in bad.loc[tail.index]],
    }
    if ohlc is not None and spec.get("candle"):
        o = ohlc.reindex(tail.index)
        chart.update({k: [_r(v, 4) for v in o[col]] for k, col in (("o", "Open"), ("h", "High"), ("l", "Low"), ("c", "Close"))})
    else:
        chart["values"] = [_r(v, 4) for v in tail]
    days_in_state = 0
    for v in reversed(st.tolist()):
        if v != st.iloc[-1]:
            break
        days_in_state += 1
    dist_bad = diff(last, bad.iloc[-1], spec["unit"])
    ch10 = diff(float(s.iloc[i10]), last, spec["unit"])
    day_move = typical_move(s, spec["unit"])
    return {
        **base,
        "near": is_near(st.iloc[-1], dist_bad, ch10, spec["dir"], day_move),
        "day_move": day_move,
        "as_of": s.index[-1].strftime("%Y-%m-%d"),
        "value": _r(last, 4),
        "bad_line": _r(bad.iloc[-1], 4),
        "rec_line": _r(rec.iloc[-1], 4),
        "sma200": _r(sma200.iloc[-1], 4),
        "fixed_bad": fixed,
        "dist_to_bad": dist_bad,
        "dist_to_rec": diff(last, rec.iloc[-1], spec["unit"]),
        "change_10d": ch10,
        "pct_rank_5y": _r(100 * (hist5 <= last).mean(), 0),
        "status": st.iloc[-1],
        "days_in_state": days_in_state,
        "status_10d": st.tail(10).tolist(),
        "check": forward_check(st, spy) if spec["dir"] != "info" else None,
        "chart": chart,
    }


def evaluate_liquidation(spec: dict, closes: dict) -> dict:
    """株・金・BTCがそろって50日線の下＝換金売り。チャートは半年前=100で並べる。"""
    base = {k: spec[k] for k in ("key", "group", "label", "dir", "unit")}
    base["source"] = "Yahoo Finance SPY / GLD / BTC-USD"
    names = {"SPY": "株(SPY)", "GLD": "金(GLD)", "BTC-USD": "BTC"}
    spy = closes.get("SPY")
    if spy is None or any(closes.get(t) is None for t in spec["id"]):
        return {**base, "status": "na", "error": "データ不足または取得失敗"}
    idx = spy.dropna().index
    aligned = {t: closes[t].reindex(idx, method="ffill") for t in spec["id"]}
    below = {}
    ch10 = {}
    for t, s in aligned.items():
        ma = s.rolling(REC_MA, min_periods=REC_MA).mean()
        below[t] = bool(s.iloc[-1] < ma.iloc[-1]) if pd.notna(ma.iloc[-1]) else None
        ch10[t] = diff(float(s.iloc[-11]), float(s.iloc[-1]), "price") if len(s) > 11 else None
    n_below = sum(1 for v in below.values() if v)
    status = "break" if n_below == 3 else "recovered" if n_below == 0 else "between"
    tail_idx = idx[-CHART_DAYS:]
    chart = {"dates": [d.strftime("%Y-%m-%d") for d in tail_idx]}
    for t, s in aligned.items():
        seg = s.loc[tail_idx]
        chart[t] = [_r(100 * v / seg.iloc[0], 2) for v in seg]
    chart["values"] = chart["SPY"]
    return {
        **base, "as_of": idx[-1].strftime("%Y-%m-%d"), "status": status, "near": n_below == 2,
        "below_50": {names[t]: v for t, v in below.items()},
        "change_10d_each": {names[t]: v for t, v in ch10.items()},
        "n_below": n_below, "chart": chart, "check": None,
    }


def cross_reads(items: dict) -> list:
    """指標どうしの突き合わせ。条件はすべて今の値の向きだけで判定する(数字の閾値は置かない)。"""
    g = lambda k, f: (items.get(k) or {}).get(f)  # noqa: E731
    out = []
    hyg, ratio = g("hyg", "change_10d"), g("hyg_ief", "change_10d")
    if hyg is not None and ratio is not None:
        if hyg < 0 and ratio >= 0:
            out.append("HYGは下げているがHYG÷IEFは下げていない＝下げの主因は金利上昇で、信用そのものはまだ傷んでいない。")
        elif hyg < 0 and ratio < 0:
            out.append("HYGもHYG÷IEFも下げている＝金利ではなく信用の悪化で売られている。")
    ccc, hy = g("ccc_oas", "change_10d"), g("hy_oas", "change_10d")
    ccc_v, hy_v = g("ccc_oas", "value"), g("hy_oas", "value")
    if None not in (ccc, hy, ccc_v, hy_v) and ccc > 0 and hy_v:
        # 変化を水準で割って比べる(CCCは元々スプレッドが広いので、bp差のままだと必ず大きく見える)
        if ccc / (ccc_v * 100) > max(hy, 0) / (hy_v * 100):
            out.append("CCC格の開き方がハイイールド全体より速い＝一番弱い企業から資金が引いている(崩れの先行サイン)。")
    vt = g("vix_term", "value")
    if vt is not None:
        out.append("VIX÷VIX3Mが1を超えている＝目先の恐怖が先の恐怖を上回る逆転。売りの中心にいる。" if vt > 1
                   else "VIX÷VIX3Mは1未満＝期間構造は正常。パニックの中心ではない。")
    jpy, vix = g("usdjpy", "change_10d"), g("vix", "change_10d")
    if jpy is not None and vix is not None and jpy < 0 and vix > 0:
        out.append("円高とVIX上昇が同時に進んでいる＝円キャリー取引の巻き戻しが混ざっている可能性。")
    liq = items.get("liquidation") or {}
    if liq.get("status") == "break":
        out.append("株・金・BTCがそろって50日線の下＝何でも売って現金化する動き(換金売り)。")
    u10, rr = g("us10y", "change_10d"), g("real10y", "change_10d")
    if u10 is not None and rr is not None and u10 > 0:
        out.append("10年債利回りの上昇は主に実質金利から＝成長株の評価倍率に直接効く上がり方。" if rr >= u10 * 0.5
                   else "10年債利回りの上昇は主に期待インフレから＝実質金利はそれほど上がっていない。")
    bizd, alts = g("bizd", "status"), g("alt_managers", "status")
    if "break" in (bizd, alts):
        out.append("BDCかプライベートクレジット運用会社が悪化線を割った＝AIデータセンター投資の資金の出し手が傷み始めている。")
    return out


def summarize(items: dict) -> dict:
    judged = [v for v in items.values() if v.get("status") in ("break", "between", "recovered")]
    by = lambda st: [v["key"] for v in judged if v["status"] == st]  # noqa: E731
    groups = {}
    for gk in GROUPS:
        gi = [v for v in judged if v["group"] == gk]
        groups[gk] = {"recovered": sum(v["status"] == "recovered" for v in gi),
                      "break": sum(v["status"] == "break" for v in gi), "total": len(gi)}
    n_rec, n_brk = len(by("recovered")), len(by("break"))
    if not judged:
        state = "na"
    elif n_brk == 0 and n_rec == len(judged):
        state = "ok"
    elif n_brk == 0 and n_rec * 2 >= len(judged):
        state = "partial"
    else:
        state = "ng"
    near = [v["key"] for v in judged if v.get("near")]
    watch = "毎朝" if (n_brk or near) else "週1回"
    return {"state": state, "recovered": by("recovered"), "break": by("break"), "between": by("between"),
            "near": near, "watch": watch, "judged": len(judged), "groups": groups}


def update_history(prev: dict | None, curr: dict, seed: list | None = None, keep: int = 90) -> list:
    """1段目の判定(件数だけ)を日付ごとに積む。回復ラダーの1段目と、段数の推移が読む。(2026-12-31 追加)"""
    rows = {r["date"]: r for r in (seed or []) + ((prev or {}).get("history") or []) if r.get("date")}
    s = curr.get("summary") or {}
    if curr.get("date") and s.get("state") not in (None, "na"):
        rows[curr["date"]] = {"date": curr["date"], "state": s["state"], "recovered": len(s["recovered"]),
                              "break": len(s["break"]), "judged": s["judged"]}
    return [rows[k] for k in sorted(rows)][-keep:]


def load_seed(path: str = SEED_PATH) -> list:
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return []


def slim(d: dict | None) -> dict | None:
    """比較に要る部分だけ(状態・接近・見る頻度)。チャートは持たない。"""
    if not d:
        return None
    return {"date": d.get("date"),
            "items": {k: {"status": v.get("status"), "near": bool(v.get("near"))} for k, v in (d.get("items") or {}).items()},
            "summary": {"watch": (d.get("summary") or {}).get("watch")}}


def compute_changes(prev: dict | None, curr: dict) -> dict:
    """前回の出力からの変化。通知(notify_changes.py)と画面で使う。"""
    p_items = (prev or {}).get("items", {})
    out = {"new_break": [], "new_near": [], "cleared": [], "prev_date": (prev or {}).get("date")}
    if prev is None:
        return out
    for k, it in curr.get("items", {}).items():
        was = p_items.get(k) or {}
        was_brk, was_near = was.get("status") == "break", bool(was.get("near"))
        now_brk, now_near = it.get("status") == "break", bool(it.get("near"))
        if now_brk and not was_brk:
            out["new_break"].append(k)
        elif now_near and not (was_near or was_brk):
            out["new_near"].append(k)
        elif (was_brk or was_near) and not (now_brk or now_near) and it.get("status") in ("between", "recovered"):
            out["cleared"].append(k)
    out["watch_changed"] = (prev.get("summary") or {}).get("watch") != (curr.get("summary") or {}).get("watch")
    return out


# ---------------------------------------------------------------- 取得

def fetch_all() -> tuple[dict, dict, dict, dict]:
    sys.path.insert(0, HERE)
    import macro  # noqa: PLC0415
    from market_climate import download_history  # noqa: PLC0415
    errors = {}
    try:
        hist = download_history(YF_TICKERS, period=HIST_PERIOD, missing_tolerance=0.5)
    except Exception as e:  # noqa: BLE001
        errors["yfinance"] = f"{type(e).__name__}: {e}"[:200]
        hist = {}
    closes = {t: df["Close"].dropna() for t, df in hist.items() if df is not None and not df.empty and df["Close"].dropna().size}
    for t in YF_TICKERS:
        if t not in closes:
            errors[f"Yahoo:{t}"] = "取得できず"
    fred = {}
    for s in SPECS:
        if s["src"] == "fred":
            v = macro.fetch_fred(s["id"])
            if v is not None:
                fred[s["id"]] = v[v.index >= v.index.max() - pd.DateOffset(years=5)]
    errors.update(getattr(macro, "FETCH_ERRORS", {}))
    return hist, closes, fred, errors


def build(hist: dict, closes: dict, fred: dict) -> dict:
    spy = closes.get("SPY")
    items = {}
    for spec in SPECS:
        src, sid = spec["src"], spec["id"]
        s, ohlc = None, None
        if src == "yf":
            s, ohlc = closes.get(sid), hist.get(sid)
        elif src == "fred":
            s = fred.get(sid)
        elif src == "ratio":
            a, b = closes.get(sid[0]), closes.get(sid[1])
            if a is not None and b is not None:
                s = (a / b).dropna()
        elif src == "basket":
            parts = [closes[t] for t in sid if t in closes]
            if len(parts) >= 2:
                df = pd.concat(parts, axis=1).dropna()
                s = (100 * df / df.iloc[0]).mean(axis=1)
        elif src == "liq":
            items[spec["key"]] = evaluate_liquidation(spec, closes)
            continue
        items[spec["key"]] = evaluate(spec, s, ohlc, spy)
    return {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
        "date": max((v.get("as_of") or "") for v in items.values()) or None,
        "rules": {"bad": f"直近{LOOKBACK_LOW}営業日の安値/高値(当日除く)", "rec": f"{REC_MA}日線",
                  "check": f"悪化線割れ後{FWD_DAYS}営業日のSPY騰落率(過去5年)"},
        "groups": GROUPS,
        "order": [s["key"] for s in SPECS],
        "items": items,
        "summary": summarize(items),
        "reads": cross_reads(items),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=OUT_PATH)
    args = ap.parse_args()
    prev = None
    if os.path.exists(args.out):
        try:
            with open(args.out, encoding="utf-8") as f:
                prev = json.load(f)
        except Exception:  # noqa: BLE001
            prev = None
    hist, closes, fred, errors = fetch_all()
    result = build(hist, closes, fred)
    result["fetch_errors"] = errors
    # 同じデータ日の再実行では、前回の「前回」との比較を引き継ぐ(通知の取りこぼし・二重通知を防ぐ)
    if prev and prev.get("date") == result.get("date") and prev.get("changes_base"):
        prev_base = prev["changes_base"]
    else:
        prev_base = prev
    result["changes"] = compute_changes(prev_base, result)
    result["changes_base"] = slim(prev_base)
    result["history"] = update_history(prev, result, load_seed())
    os.makedirs(os.path.dirname(args.out), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    s = result["summary"]
    print(f"[info] stress_ladder: 判定{s['judged']}指標 回復{len(s['recovered'])} 割れ{len(s['break'])} → {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
