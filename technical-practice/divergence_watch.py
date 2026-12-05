"""
divergence_watch.py
===================
懸念台帳(docs/data/concern_ledger.json)の銘柄について「逆行日カウント」を毎営業日計算し、
docs/data/divergence.json に書き出す。(2026-12-05 追加)

ねらい(2026-12 MSFTの反省):
  OpenAIの売上未達の記事(12/3夜)より前に、MSFTは「指数が上がる日に下がる」日を重ねていた
  (11/30・12/1・12/3)。ニュースを毎日読めなくても、この数え方で「誰かが静かに売っている」
  ことは分かる。逆に、指数が下がる日に上がる日が増えたら、売り手が尽きてきた合図になる。

計算(直近10営業日):
  逆行日   : 指数(bench)が上がった日に、銘柄が下がった日の数
  底堅い日 : 指数が下がった日に、銘柄が上がった日の数
  10日相対 : (銘柄の10日騰落) ÷ (指数の10日騰落) − 1   [%]

判定(たたき台。結果を見て直す。docs/LEDGER.md):
  静かな売り : 逆行日が3日以上 かつ 10日相対が −3%以下
  底堅い     : 底堅い日が3日以上 かつ 10日相対がプラス
  注意       : 逆行日が3日以上で10日相対がマイナス、または10日相対が −3%以下
  平常       : それ以外
  ※低ベータの銘柄(MAなど)は指数と逆に動く日が多いので、逆行日の数だけでは判定しない。

使い方:
  python divergence_watch.py            # yfinance から取得して書き込む
  python divergence_watch.py --dry-run  # 書き込まずに結果だけ表示
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
DOCS_DATA = os.path.join(os.path.dirname(HERE), "docs", "data")
LEDGER_PATH = os.path.join(DOCS_DATA, "concern_ledger.json")
OUT_PATH = os.path.join(DOCS_DATA, "divergence.json")

WINDOW = 10          # 数える営業日
KEEP_DAYS = 20       # 画面に並べる日数
INV_MIN = 3          # 逆行日・底堅い日の目安(たたき台)
REL_WARN_PCT = -3.0  # 10日相対の警戒線(たたき台)


# ---------------------------------------------------------------- 純粋な計算

def day_flags(closes: list[float], bench: list[float]) -> list[dict]:
    """同じ日付に揃えた終値(古い順)から、日ごとの騰落と逆行・底堅いの印を作る。"""
    n = min(len(closes), len(bench))
    c, b = closes[-n:], bench[-n:]
    out = []
    for i in range(1, n):
        r = c[i] / c[i - 1] - 1
        rb = b[i] / b[i - 1] - 1
        flag = ""
        if rb > 0 and r < 0:
            flag = "逆行"
        elif rb < 0 and r > 0:
            flag = "底堅い"
        out.append({"ret_pct": round(r * 100, 2), "bench_ret_pct": round(rb * 100, 2), "flag": flag})
    return out


def judge(inv: int, firm: int, rel_pct: float | None) -> str:
    if rel_pct is None:
        return "不明"
    if inv >= INV_MIN and rel_pct <= REL_WARN_PCT:
        return "静かな売り"
    if firm >= INV_MIN and rel_pct > 0:
        return "底堅い"
    if (inv >= INV_MIN and rel_pct < 0) or rel_pct <= REL_WARN_PCT:
        return "注意"
    return "平常"


def summarize(closes: list[float], bench: list[float], dates: list[str]) -> dict | None:
    """直近 WINDOW 営業日の逆行日・底堅い日・10日相対と判定を返す。データ不足なら None。"""
    n = min(len(closes), len(bench), len(dates))
    if n < WINDOW + 1:
        return None
    closes, bench, dates = closes[-n:], bench[-n:], dates[-n:]
    days = day_flags(closes, bench)
    for d, dt in zip(days, dates[1:]):
        d["date"] = dt
    last = days[-WINDOW:]
    inv = sum(1 for d in last if d["flag"] == "逆行")
    firm = sum(1 for d in last if d["flag"] == "底堅い")
    rel = (closes[-1] / closes[-1 - WINDOW]) / (bench[-1] / bench[-1 - WINDOW]) - 1
    rel_pct = round(rel * 100, 1)
    return {
        "date": dates[-1],
        "inverse_days": inv,
        "firm_days": firm,
        "rel10_pct": rel_pct,
        "judge": judge(inv, firm, rel_pct),
        "inverse_dates": [d["date"] for d in last if d["flag"] == "逆行"],
        "days": days[-KEEP_DAYS:],
    }


# ---------------------------------------------------------------- 取得と入出力

def fetch_closes(sym: str):
    from yf_retry import download_with_retry  # ネットワークに出るのはここだけ

    df = download_with_retry(sym, period="3mo", interval="1d", auto_adjust=True, progress=False)
    if df is None or df.empty:
        return None
    if hasattr(df.columns, "nlevels") and df.columns.nlevels > 1:
        df = df.droplevel(1, axis=1)
    return df["Close"].dropna()


def build(ledger: dict, fetch=fetch_closes) -> dict:
    out: dict = {"window": WINDOW, "rule": {"inverse_min": INV_MIN, "rel_warn_pct": REL_WARN_PCT}, "items": {}, "errors": {}}
    cache: dict[str, object] = {}
    for it in ledger.get("items", []):
        t, sym, bsym = it.get("ticker"), it.get("yf"), it.get("bench")
        if not (t and sym and bsym):
            continue
        try:
            s = fetch(sym)
            if bsym not in cache:
                cache[bsym] = fetch(bsym)
            b = cache[bsym]
        except Exception as e:  # noqa: BLE001  yfinance は多様な例外を投げる
            out["errors"][t] = str(e)[:200]
            continue
        if s is None or b is None:
            out["errors"][t] = "データが空"
            continue
        joined = s.to_frame("s").join(b.to_frame("b"), how="inner")
        res = summarize(joined["s"].tolist(), joined["b"].tolist(), [ix.date().isoformat() for ix in joined.index])
        if res is None:
            out["errors"][t] = "日数が足りない"
            continue
        res["bench"] = bsym
        out["items"][t] = res
    dates = [v["date"] for v in out["items"].values()]
    out["asof"] = max(dates) if dates else None
    out["updated_at"] = datetime.utcnow().strftime("%Y-%m-%dT%H:%MZ")
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="懸念台帳の銘柄の逆行日カウントを更新する")
    ap.add_argument("--ledger", default=LEDGER_PATH)
    ap.add_argument("--out", default=OUT_PATH)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)

    with open(args.ledger, encoding="utf-8") as fp:
        ledger = json.load(fp)
    data = build(ledger)
    for t, v in data["items"].items():
        print(f"[info] {t} vs {v['bench']}: 逆行 {v['inverse_days']} / 底堅い {v['firm_days']} / 10日相対 {v['rel10_pct']}% → {v['judge']}")
    for t, e in data["errors"].items():
        print(f"[warn] {t}: {e}", file=sys.stderr)
    if not data["items"]:
        print("[warn] 1銘柄も計算できなかったため書き込まない", file=sys.stderr)
        return 0
    if args.dry_run:
        return 0
    with open(args.out, "w", encoding="utf-8") as fp:
        json.dump(data, fp, ensure_ascii=False, indent=1)
        fp.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
