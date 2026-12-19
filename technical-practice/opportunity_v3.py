"""
opportunity_v3.py
=================
機会ウォッチ v3（2026-12-20）の日次データ docs/data/opportunity_v3.json を作る。

中身は、2026-12-19〜20 に Antigravity で検証した「買いの合図の4段のふるい」を
毎日の数字に当てはめたもの（検証のまとめはClaude Docs「200日線割れ×信用×レッテル×RS 検証のまとめ」）。

  1. 局面   : 信用（HYG÷IEF が200日線の下＝信用崩れ）× 金利（10年債利回りが50日線の下＝金利低下）
  2. グループ: 金利で動く成長株（広告・クラウド・半導体・決済）／金利で動かない堀の会社（医薬・銀行・ファンド・消費ブランド）
  3. 安さとRS: レッテルPER（同業と比べた倍率）の直近5年の中の位置、安さの理由（株価の下落か利益の増加か）、
               RS（直近63営業日の騰落率の対SPY・対同業の差）
  4. 物語   : 堀が崩れたかどうか。データでは判定しない（docs/data/story_judgment.json にマサトの判定を書く）

数字の出どころ:
  - 株価   : yfinance の配当調整なしの終値（分割は調整済み）。手順1〜5と同じ。
  - 決算   : 米SEC EDGAR の companyfacts。各数字は提出日（filed）以降にだけ使う（先読みしない）。
             SECの決まりで、環境変数 SEC_USER_AGENT に名前と連絡先が必要。無ければレッテルPERは「計算できず」。
  - 過去の成績: opportunity_v3_config.json の history（Antigravity手順5の表2を写したもの）。

使い方:
  python opportunity_v3.py            # 取得して docs/data/opportunity_v3.json を書く
  python opportunity_v3.py --dry-run  # 書かずに要約を表示
"""

from __future__ import annotations

import argparse
import json
import math
import os
import statistics
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
CONFIG_PATH = os.path.join(HERE, "opportunity_v3_config.json")
OUT_PATH = os.path.join(REPO, "docs", "data", "opportunity_v3.json")

RS_WINDOW = 63            # RSの期間（営業日）
RS_WINDOW_LONG = 126
DECOMP_WINDOW = 126       # 安さの分解で比べる過去（約6か月）
POS_WINDOW = 1260         # レッテルPERの位置を測る期間（直近5年）
POS_MIN = 756             # 位置を出すのに必要な最低日数（3年）
SIGNAL_A = 20.0           # 合図A：位置が下位20%
RESET_A = 50.0            # 合図Aのリセット：位置が50%より上
STATE_LOOKBACK = 400      # 合図Aの状態を決めるためにさかのぼる日数

PROFIT_TAGS = [
    ("OperatingIncomeLoss", "営業利益"),
    ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", "税引前利益で代用"),
    ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments", "税引前利益で代用"),
]
SHARE_TAG = "WeightedAverageNumberOfDilutedSharesOutstanding"
SHARE_FALLBACK_TAG = "CommonStockSharesOutstanding"

REGIME_LABELS = {
    "healthy": "信用健全",
    "broken_falling": "信用崩れ×金利低下",
    "broken_rising": "信用崩れ×金利上昇",
}
COMBO_LABELS = {
    "both_hold": "両方保持",
    "spy_broken": "対SPYだけ崩れ",
    "peer_broken": "対同業だけ崩れ",
    "both_broken": "両方崩れ",
}


# ================================================================ 純粋な計算（テスト対象）

def _d(s: str) -> date:
    return date.fromisoformat(s[:10])


def median_or_none(vals):
    v = [x for x in vals if x is not None and not (isinstance(x, float) and math.isnan(x))]
    return statistics.median(v) if v else None


def quarterly_flows(entries: list[dict]) -> list[dict]:
    """SECの期間データ（start・end・val・filed）から、四半期ごとの値の列を作る。

    - 期間が75〜105日の行を四半期とみなす。同じ期間が何度も出てくるときは最初に提出された値を使う（先読みしない）。
    - 通期（340〜390日）にしか載っていない第4四半期は「通期 − 第1〜第3四半期」で出し、提出日は通期の提出日にする。
    戻り値: [{"end": date, "val": float, "filed": date}]（end の昇順）
    """
    quarters: dict[tuple, dict] = {}
    annuals: dict[tuple, dict] = {}
    for e in entries:
        if not e.get("start") or not e.get("end") or e.get("val") is None or not e.get("filed"):
            continue
        s, en, f = _d(e["start"]), _d(e["end"]), _d(e["filed"])
        days = (en - s).days
        key = (s, en)
        row = {"start": s, "end": en, "val": float(e["val"]), "filed": f}
        if 75 <= days <= 105:
            if key not in quarters or f < quarters[key]["filed"]:
                quarters[key] = row
        elif 340 <= days <= 390:
            if key not in annuals or f < annuals[key]["filed"]:
                annuals[key] = row
    by_end: dict[date, dict] = {}
    for q in quarters.values():
        if q["end"] not in by_end or q["filed"] < by_end[q["end"]]["filed"]:
            by_end[q["end"]] = q
    for a in annuals.values():
        if any(abs((a["end"] - e).days) <= 5 for e in by_end):
            continue
        inside = [q for q in by_end.values() if q["start"] >= a["start"] - timedelta(days=10) and q["end"] < a["end"] - timedelta(days=45)]
        if len(inside) != 3:
            continue
        q4 = a["val"] - sum(q["val"] for q in inside)
        last_end = max(q["end"] for q in inside)
        by_end[a["end"]] = {"start": last_end + timedelta(days=1), "end": a["end"], "val": q4, "filed": a["filed"]}
    return sorted(({"end": r["end"], "val": r["val"], "filed": r["filed"]} for r in by_end.values()), key=lambda r: r["end"])


def ttm_series(quarters: list[dict]) -> list[dict]:
    """連続する4四半期の合計（TTM）。使えるようになる日＝4つのうち最後に提出された日。"""
    out = []
    for i in range(3, len(quarters)):
        win = quarters[i - 3:i + 1]
        gaps = [(win[j + 1]["end"] - win[j]["end"]).days for j in range(3)]
        if not all(80 <= g <= 100 for g in gaps):
            continue
        out.append({"end": win[-1]["end"], "avail": max(q["filed"] for q in win), "ttm": sum(q["val"] for q in win)})
    return out


def fix_share_units(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """株数の単位の付け間違い（千株・百万株のまま「株」として登録された値）を直す。

    前後2年の値の中央値と比べて、ほぼ1000倍・100万倍ずれている値だけを補正する（手順3で見つかったNVDA・MCDの型）。
    戻り値: (補正後の行, 補正した箇所の一覧)
    """
    fixed, notes = [], []
    # 1) 絶対値で明らかにおかしい値：対象は大型株だけなので、株数が10万株未満なら百万株単位、
    #    5,000万株未満なら千株単位のまま登録されたとみなす（MCDは2年間ずっと百万株単位だったため、
    #    前後の値と比べる2)だけでは直らなかった）
    pre = []
    for r in rows:
        v = r["val"]
        factor = 1e6 if 0 < v < 1e5 else 1000.0 if 0 < v < 5e7 else None
        if factor:
            notes.append({"end": r["end"].isoformat(), "raw": v, "factor": factor})
            r = {**r, "val": v * factor}
        pre.append(r)
    rows = pre
    # 2) 前後2年の中央値と比べてずれている値
    for i, r in enumerate(rows):
        near = [x["val"] for j, x in enumerate(rows) if j != i and abs((x["end"] - r["end"]).days) <= 730]
        v = r["val"]
        if len(near) >= 2 and v > 0:
            m = statistics.median(near)
            ratio = m / v
            factor = None
            if 500 <= ratio <= 2000:
                factor = 1000.0
            elif 5e5 <= ratio <= 2e6:
                factor = 1e6
            elif 500 <= 1 / ratio <= 2000:
                factor = 1 / 1000.0
            if factor:
                notes.append({"end": r["end"].isoformat(), "raw": v, "factor": factor})
                r = {**r, "val": v * factor}
        fixed.append(r)
    return fixed, notes


def split_factor_after(splits: list[tuple[date, float]], d: date) -> float:
    """日付 d より後に起きた株式分割の倍率の積（提出時点の株数を今の基準にそろえる）。"""
    f = 1.0
    for sd, ratio in splits:
        if sd > d and ratio and ratio > 0:
            f *= ratio
    return f


def asof(points: list[tuple[date, float]], d: date):
    """points（日付の昇順）のうち、d 以前で最も新しい値。"""
    lo, hi, ans = 0, len(points) - 1, None
    while lo <= hi:
        mid = (lo + hi) // 2
        if points[mid][0] <= d:
            ans = points[mid][1]
            lo = mid + 1
        else:
            hi = mid - 1
    return ans


def percentile_position(window: list[float], x: float) -> float:
    """window の中で x が下から何%か（x以下の割合×100）。"""
    vals = [v for v in window if v is not None]
    if not vals:
        return float("nan")
    return 100.0 * sum(1 for v in vals if v <= x) / len(vals)


def signal_a_state(positions: list[float | None]) -> str:
    """合図Aの今の状態。positions は古い順。

    - 位置が20%以下：「下位20%圏内」
    - 20%以下に入ったあと、まだ50%より上に戻っていない：「50%未満で継続中」
    - それ以外：「圏外」
    """
    fired = False
    for p in positions:
        if p is None or (isinstance(p, float) and math.isnan(p)):
            continue
        if p <= SIGNAL_A:
            fired = True
        elif p > RESET_A:
            fired = False
    last = next((p for p in reversed(positions) if p is not None and not (isinstance(p, float) and math.isnan(p))), None)
    if last is None:
        return "計算できず"
    if last <= SIGNAL_A:
        return "下位20%圏内"
    return "50%未満で継続中" if fired else "圏外"


def decompose_cheapness(p0, p1, s0, s1, e0, e1) -> dict:
    """倍率の変化を「株価」「株数」「利益」に分ける（対数で分解）。

    倍率 = 株価×株数÷利益。倍率の低下 D = ln(p0/p1) + ln(s0/s1) + ln(e1/e0)。
    株価の下落の寄与が半分以上＝価格主導、利益の増加の寄与が半分以上＝利益主導、それ以外＝混合。
    """
    vals = [p0, p1, s0, s1, e0, e1]
    if any(v is None or v <= 0 for v in vals):
        return {"kind": "計算できず"}
    lp, ls, le = math.log(p0 / p1), math.log(s0 / s1), math.log(e1 / e0)
    total = lp + ls + le
    if total <= 0:
        return {"kind": "倍率低下なし", "mult_change_pct": round((math.exp(-total) - 1) * 100, 1)}
    share = {"price": lp / total, "profit": le / total, "shares": ls / total}
    kind = "価格主導" if share["price"] >= 0.5 else "利益主導" if share["profit"] >= 0.5 else "混合"
    return {
        "kind": kind,
        "mult_change_pct": round((math.exp(-total) - 1) * 100, 1),
        "price_share": round(share["price"] * 100, 1),
        "profit_share": round(share["profit"] * 100, 1),
        "shares_share": round(share["shares"] * 100, 1),
        "price_change_pct": round((p1 / p0 - 1) * 100, 1),
        "profit_change_pct": round((e1 / e0 - 1) * 100, 1),
    }


def rs_combo(rs_spy, rs_peer) -> str | None:
    if rs_spy is None:
        return None
    spy_ok = rs_spy >= 0
    if rs_peer is None:
        return "both_hold" if spy_ok else "both_broken"
    peer_ok = rs_peer >= 0
    if spy_ok and peer_ok:
        return "both_hold"
    if not spy_ok and peer_ok:
        return "spy_broken"
    if spy_ok and not peer_ok:
        return "peer_broken"
    return "both_broken"


def regime_key(credit_broken: bool, rate_falling: bool) -> str:
    if not credit_broken:
        return "healthy"
    return "broken_falling" if rate_falling else "broken_rising"


def reading(group: str, regime: str, combo: str | None, rs_spy, deep_limit: float) -> dict:
    """判定表の「過去の読み」。売買の指示ではなく、過去にこの欄で合図が出たときの傾向を言葉にしたもの。"""
    if combo is None:
        return {"tone": "muted", "text": "RSが計算できず"}
    if group == "rate":
        if regime == "broken_falling":
            if combo == "both_hold":
                return {"tone": "good", "text": "一番強い欄"}
            if combo == "both_broken":
                if rs_spy is not None and rs_spy <= deep_limit:
                    return {"tone": "warn", "text": "過去の範囲外（対SPYが−20より弱い）：物語の判定しだい"}
                return {"tone": "ok", "text": "SPYに勝ちやすいが幅は小さい"}
            return {"tone": "good", "text": "SPYに勝ちやすい"}
        if regime == "healthy":
            if combo == "both_broken":
                return {"tone": "ok", "text": "SPYに勝ちやすいが幅は小さい"}
            return {"tone": "good", "text": "強い"}
        if combo == "both_broken":
            return {"tone": "bad", "text": "弱い（金利上昇は成長株の逆風）"}
        return {"tone": "muted", "text": "回数が少なく判断できない"}
    # 金利で動かない堀の会社
    if regime == "healthy":
        if combo == "both_broken":
            return {"tone": "bad", "text": "罠（市場は落ち着いているのに、市場とも同業とも比べて弱い＝物語が疑われている）"}
        if combo == "peer_broken":
            return {"tone": "muted", "text": "SPYとほぼ同じ"}
        return {"tone": "good", "text": "戻りやすい"}
    if regime == "broken_falling":
        if combo == "both_hold":
            return {"tone": "warn", "text": "避難先（不安が晴れると負けやすい）"}
        if combo == "spy_broken":
            return {"tone": "muted", "text": "SPYとほぼ同じ"}
        return {"tone": "good", "text": "戻りやすい"}
    if combo == "both_broken":
        return {"tone": "muted", "text": "SPYとほぼ同じ"}
    return {"tone": "muted", "text": "回数が少なく判断できない"}


def history_cell(history: dict, group: str, regime: str, combo: str | None) -> dict | None:
    if combo is None:
        return None
    cell = (history.get(group) or {}).get(regime, {}).get(combo)
    if not cell:
        return None
    return {**cell, "few": (cell.get("phases") or 0) < 5}


# ================================================================ SEC（ネットワークに出る）

def _sec_get(url: str, ua: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode("utf-8"))


def sec_facts(tickers: list[str], old_ciks: dict, ua: str) -> tuple[dict, list[str]]:
    """銘柄ごとの companyfacts（us-gaap）。旧CIKのデータもつなぐ。"""
    errors = []
    try:
        idx = _sec_get("https://www.sec.gov/files/company_tickers.json", ua)
    except Exception as e:  # noqa: BLE001
        return {}, [f"SECの銘柄一覧を取得できず: {e}"]
    cik_of = {str(v["ticker"]).upper(): str(v["cik_str"]).zfill(10) for v in idx.values()}
    out = {}
    for t in tickers:
        ciks = ([cik_of[t]] if t in cik_of else []) + list(old_ciks.get(t, []))
        merged: dict[str, dict] = {}
        for cik in ciks:
            try:
                j = _sec_get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json", ua)
            except Exception as e:  # noqa: BLE001
                errors.append(f"{t}（CIK{cik}）の決算データを取得できず: {e}")
                continue
            for tag, body in (j.get("facts", {}).get("us-gaap", {}) or {}).items():
                m = merged.setdefault(tag, {"units": {}})
                for unit, rows in (body.get("units") or {}).items():
                    m["units"].setdefault(unit, []).extend(rows)
            time.sleep(0.25)
        if merged:
            out[t] = merged
        else:
            errors.append(f"{t}：SECのus-gaapデータなし")
    return out, errors


def profit_ttm(facts: dict) -> tuple[list[dict], str | None]:
    """TTM利益の列と、その利益の種類（営業利益／税引前利益で代用）。"""
    cands = []
    for tag, label in PROFIT_TAGS:
        rows = ((facts.get(tag) or {}).get("units") or {}).get("USD") or []
        series = ttm_series(quarterly_flows(rows))
        if series:
            cands.append((tag, label, series))
    if not cands:
        return [], None
    latest = max(s[-1]["end"] for _, _, s in cands)
    for tag, label, series in cands:
        if series[-1]["end"] >= latest - timedelta(days=120):
            return series, label
    return cands[0][2], cands[0][1]


def share_points(facts: dict, splits: list[tuple[date, float]], exclude: list[list[str]]) -> tuple[list[tuple[date, float]], list[dict]]:
    """株数（今の分割基準）の列：[(使える日＝提出日, 株数)]。"""
    def rows_of(tag, instant):
        rows = ((facts.get(tag) or {}).get("units") or {}).get("shares") or []
        out = {}
        for e in rows:
            if e.get("val") is None or not e.get("filed") or not e.get("end"):
                continue
            if not instant:
                if not e.get("start"):
                    continue
                days = (_d(e["end"]) - _d(e["start"])).days
                if not 75 <= days <= 105:
                    continue
            key = _d(e["end"])
            f = _d(e["filed"])
            if key not in out or f < out[key]["filed"]:
                out[key] = {"end": key, "val": float(e["val"]), "filed": f}
        return out

    diluted = rows_of(SHARE_TAG, False)
    common = rows_of(SHARE_FALLBACK_TAG, True)
    for end, r in common.items():
        if not any(abs((end - e).days) <= 45 for e in diluted):
            diluted[end] = r
    rows = sorted(diluted.values(), key=lambda r: r["end"])
    ex = [(_d(a), _d(b)) for a, b in exclude]
    rows = [r for r in rows if not any(a <= r["end"] <= b for a, b in ex)]
    rows, notes = fix_share_units(rows)
    pts = sorted(((r["filed"], r["val"] * split_factor_after(splits, r["filed"])) for r in rows), key=lambda x: x[0])
    return pts, notes


# ================================================================ 組み立て

def build(prices, splits_map: dict, facts_map: dict, cfg: dict, errors: list[str]) -> dict:
    """prices: {ticker: pandas.Series（日付→終値）}。SPY・HYG・IEF・^TNX を含む。"""
    import pandas as pd

    def series(t):
        s = prices.get(t)
        return s.dropna() if s is not None else None

    spy = series("SPY")
    hyg, ief, tnx = series("HYG"), series("IEF"), series("^TNX")
    if spy is None or hyg is None or ief is None or tnx is None:
        raise RuntimeError("SPY・HYG・IEF・^TNX の株価が取れず、局面を判定できない")

    ratio = (hyg / ief).dropna()
    rsma = ratio.rolling(200).mean()
    tsma = tnx.rolling(50).mean()
    common = ratio.index.intersection(tnx.index)
    credit_broken = (ratio < rsma).reindex(common)
    rate_falling = (tnx < tsma).reindex(common)
    keys = [regime_key(bool(c), bool(r)) for c, r in zip(credit_broken, rate_falling)]
    now_key = keys[-1]
    since = common[-1]
    for i in range(len(keys) - 1, -1, -1):
        if keys[i] != now_key:
            break
        since = common[i]
    asof_date = spy.index[-1].date().isoformat()
    regime = {
        "key": now_key,
        "label": REGIME_LABELS[now_key],
        "since": since.date().isoformat(),
        "credit": {"ratio": round(float(ratio.iloc[-1]), 4), "sma200": round(float(rsma.iloc[-1]), 4),
                   "gap_pct": round((float(ratio.iloc[-1]) / float(rsma.iloc[-1]) - 1) * 100, 2), "broken": bool(credit_broken.iloc[-1])},
        "rate": {"tnx": round(float(tnx.iloc[-1]), 3), "sma50": round(float(tsma.iloc[-1]), 3),
                 "gap_pt": round(float(tnx.iloc[-1]) - float(tsma.iloc[-1]), 3), "falling": bool(rate_falling.iloc[-1])},
        "series": [[d.date().isoformat(), round(float(ratio.loc[d]), 4), round(float(rsma.loc[d]), 4) if not math.isnan(rsma.loc[d]) else None,
                    round(float(tnx.loc[d]), 3) if d in tnx.index else None, round(float(tsma.loc[d]), 3) if d in tsma.index and not math.isnan(tsma.loc[d]) else None]
                   for d in common[-260:]],
    }

    labels = cfg["labels"]
    rate_labels = set(cfg["rate_sensitive_labels"])
    history = cfg["history"]
    deep_limit = history.get("deep_rs_limit", -20.0)

    # 各銘柄の日次の倍率（SECデータがある銘柄だけ）
    mult = {}
    basis = {}
    last_filed = {}
    unit_notes = {}
    all_tickers = sorted({t for L in labels.values() for t in L["main"] + L["peers"]})
    for t in all_tickers:
        px = series(t)
        f = facts_map.get(t)
        if px is None or f is None or t in cfg.get("exclude_from_label", []):
            continue
        ttm, b = profit_ttm(f)
        sp, notes = share_points(f, splits_map.get(t, []), cfg.get("exclude_share_periods", {}).get(t, []))
        if not ttm or not sp:
            errors.append(f"{t}：利益または株数のデータが足りず、倍率を計算できず")
            continue
        tpts = [(r["avail"], r["ttm"]) for r in sorted(ttm, key=lambda r: r["avail"])]
        vals = []
        for d, p in px.items():
            dd = d.date()
            e = asof(tpts, dd)
            s = asof(sp, dd)
            vals.append(p * s / e if e and s and e > 0 else float("nan"))
        mult[t] = pd.Series(vals, index=px.index)
        basis[t] = b
        last_filed[t] = max(tpts[-1][0], sp[-1][0]).isoformat()
        if notes:
            unit_notes[t] = notes

    rows = []
    for lk, L in labels.items():
        group = "rate" if lk in rate_labels else "moat"
        pool = L["main"] + L["peers"]
        for t in L["main"]:
            px = series(t)
            if px is None:
                errors.append(f"{t}：株価を取得できず")
                continue
            close = float(px.iloc[-1])
            sma200 = px.rolling(200).mean()
            peers = [p for p in pool if p != t]

            def ret(s, n):
                return (float(s.iloc[-1]) / float(s.iloc[-1 - n]) - 1) * 100 if s is not None and len(s) > n else None

            spy_r63, spy_r126 = ret(spy, RS_WINDOW), ret(spy, RS_WINDOW_LONG)
            r63, r126 = ret(px, RS_WINDOW), ret(px, RS_WINDOW_LONG)
            peer63 = median_or_none([ret(series(p), RS_WINDOW) for p in peers])
            peer126 = median_or_none([ret(series(p), RS_WINDOW_LONG) for p in peers])
            rs_spy = round(r63 - spy_r63, 2) if r63 is not None and spy_r63 is not None else None
            rs_peer = round(r63 - peer63, 2) if r63 is not None and peer63 is not None else None
            rsline = (px / spy.reindex(px.index)).dropna()
            rs_dist = round((float(rsline.iloc[-1]) / float(rsline.iloc[-252:].max()) - 1) * 100, 2) if len(rsline) >= 252 else None
            combo = rs_combo(rs_spy, rs_peer)

            label_per = None
            if t in mult:
                m = mult[t]
                floor = pd.concat([mult[p].reindex(m.index) for p in peers if p in mult], axis=1).median(axis=1, skipna=True) if any(p in mult for p in peers) else None
                if floor is not None:
                    rel = (m / floor).where((m > 0) & (floor > 0))
                    rel_vals = rel.tolist()
                    positions = []
                    start = max(0, len(rel_vals) - STATE_LOOKBACK)
                    for i in range(start, len(rel_vals)):
                        x = rel_vals[i]
                        win = [v for v in rel_vals[max(0, i - POS_WINDOW + 1):i + 1] if v is not None and not math.isnan(v)]
                        positions.append(percentile_position(win, x) if x is not None and not math.isnan(x) and len(win) >= POS_MIN else None)
                    pos_now = positions[-1] if positions else None
                    i0 = len(px) - 1 - DECOMP_WINDOW
                    decomp = {"kind": "計算できず"}
                    if i0 >= 0:
                        d0, d1 = px.index[i0].date(), px.index[-1].date()
                        tp = [(r["avail"], r["ttm"]) for r in sorted(profit_ttm(facts_map[t])[0], key=lambda r: r["avail"])]
                        sp, _ = share_points(facts_map[t], splits_map.get(t, []), cfg.get("exclude_share_periods", {}).get(t, []))
                        decomp = decompose_cheapness(float(px.iloc[i0]), close, asof(sp, d0), asof(sp, d1), asof(tp, d0), asof(tp, d1))
                    label_per = {
                        "basis": basis.get(t),
                        "mult": round(float(m.iloc[-1]), 1) if not math.isnan(m.iloc[-1]) else None,
                        "floor": round(float(floor.iloc[-1]), 1) if not math.isnan(floor.iloc[-1]) else None,
                        "rel": round(float(rel.iloc[-1]), 2) if not math.isnan(rel.iloc[-1]) else None,
                        "position": round(pos_now, 1) if pos_now is not None and not math.isnan(pos_now) else None,
                        "state": signal_a_state(positions),
                        "last_filed": last_filed.get(t),
                        "single_peer": len([p for p in peers if p in mult]) == 1,
                        "decomposition": decomp,
                    }

            cell = history_cell(history, group, now_key, combo)
            rows.append({
                "ticker": t,
                "label_key": lk,
                "label_name": L["name"],
                "group": group,
                "close": round(close, 2),
                "sma200_gap_pct": round((close / float(sma200.iloc[-1]) - 1) * 100, 1) if not math.isnan(sma200.iloc[-1]) else None,
                "below_sma200": bool(close < float(sma200.iloc[-1])) if not math.isnan(sma200.iloc[-1]) else None,
                "rs": {"spy63": rs_spy, "peer63": rs_peer,
                       "spy126": round(r126 - spy_r126, 2) if r126 is not None and spy_r126 is not None else None,
                       "peer126": round(r126 - peer126, 2) if r126 is not None and peer126 is not None else None,
                       "combo": combo, "combo_label": COMBO_LABELS.get(combo), "rsline_from_high_pct": rs_dist,
                       "peers": peers},
                "label_per": label_per,
                "history": cell,
                "reading": reading(group, now_key, combo, rs_spy, deep_limit),
            })

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "date": asof_date,
        "regime": regime,
        "rows": rows,
        "history_source": history.get("_source"),
        "deep_rs_note": history.get("deep_rs_note"),
        "unit_corrections": unit_notes,
        "errors": errors,
    }


def fetch_prices(tickers: list[str]):
    from yf_retry import download_with_retry  # ネットワークに出るのはここと SEC だけ
    import yfinance as yf

    df = download_with_retry(tickers, period="8y", interval="1d", auto_adjust=False, progress=False, group_by="column", threads=False)
    close = df["Close"]
    prices = {t: close[t] for t in tickers if t in close.columns}
    splits = {}
    for t in tickers:
        try:
            s = yf.Ticker(t).splits
            splits[t] = [(d.date(), float(r)) for d, r in s.items()]
        except Exception:  # noqa: BLE001
            splits[t] = []
    return prices, splits


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cfg = json.load(open(CONFIG_PATH, encoding="utf-8"))
    stocks = sorted({t for L in cfg["labels"].values() for t in L["main"] + L["peers"]})
    prices, splits = fetch_prices(stocks + ["SPY", "HYG", "IEF", "^TNX"])
    errors: list[str] = []
    ua = " ".join(os.environ.get("SEC_USER_AGENT", "").split())  # 改行や余分な空白が入っていても1行にする
    facts = {}
    if ua:
        facts, errs = sec_facts([t for t in stocks if t not in cfg.get("exclude_from_label", [])], cfg.get("old_ciks", {}), ua)
        errors.extend(errs)
    else:
        errors.append("SEC_USER_AGENT が未設定のため、レッテルPERは計算できず")
    out = build(prices, splits, facts, cfg, errors)
    text = json.dumps(out, ensure_ascii=False, indent=1)
    if args.dry_run:
        print(json.dumps({k: out[k] for k in ("date", "regime")}, ensure_ascii=False)[:600])
        for r in out["rows"]:
            lp = r["label_per"] or {}
            print(r["ticker"], r["rs"]["combo_label"], r["rs"]["spy63"], lp.get("mult"), lp.get("rel"), lp.get("position"), (lp.get("decomposition") or {}).get("kind"), r["reading"]["text"])
        print("errors:", out["errors"])
        return 0
    with open(OUT_PATH, "w", encoding="utf-8") as f:
        f.write(text + "\n")
    print(f"[ok] {OUT_PATH} を書き出し（{len(out['rows'])}銘柄、エラー{len(out['errors'])}件）")
    for e in out["errors"]:
        print("[warn]", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
