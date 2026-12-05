"""divergence_watch.py(逆行日カウント)の単体テスト。ネットワークには出ない。"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pandas as pd

import divergence_watch as dw

# 2026-11-19〜12-04 の実データ(TradingView の日足終値)。12/5 にMSFTで確かめた値。
QQQ = [645.04, 608.45, 651.03, 638.1, 633.93, 650.99, 658.15, 670.01, 666.26, 672.16, 654.41]
MSFT = [498.3, 484.52, 492.5, 496.13, 489.93, 492.85, 487.2, 475.46, 476.54, 467.11, 450.0]
DATES = ["2026-11-19", "2026-11-20", "2026-11-23", "2026-11-24", "2026-11-25", "2026-11-27",
         "2026-11-30", "2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04"]


def test_msft_quiet_selling():
    res = dw.summarize(MSFT, QQQ, DATES)
    assert res["inverse_days"] == 3
    assert res["inverse_dates"] == ["2026-11-30", "2026-12-01", "2026-12-03"]
    assert res["firm_days"] == 2
    assert res["rel10_pct"] == -11.0
    assert res["judge"] == "静かな売り"


def test_judge_rules():
    assert dw.judge(3, 0, -3.0) == "静かな売り"
    assert dw.judge(3, 4, 4.8) == "底堅い"          # 低ベータ株(MA)は逆行日が多くても売りとは見ない
    assert dw.judge(3, 1, -1.0) == "注意"
    assert dw.judge(1, 0, -4.7) == "注意"           # 逆行日は少ないが指数より大きく弱い(NVDA)
    assert dw.judge(2, 2, -2.2) == "平常"
    assert dw.judge(0, 0, None) == "不明"


def test_too_short():
    assert dw.summarize(MSFT[:5], QQQ[:5], DATES[:5]) is None


def test_build_with_fake_fetch():
    idx = pd.to_datetime(DATES)
    series = {"MSFT": pd.Series(MSFT, index=idx), "QQQ": pd.Series(QQQ, index=idx)}

    def fake(sym):
        if sym == "BAD":
            raise RuntimeError("boom")
        return series[sym]

    ledger = {"items": [
        {"ticker": "MSFT", "yf": "MSFT", "bench": "QQQ"},
        {"ticker": "X", "yf": "BAD", "bench": "QQQ"},
        {"ticker": "NOBENCH", "yf": "MSFT"},
    ]}
    out = dw.build(ledger, fetch=fake)
    assert out["items"]["MSFT"]["judge"] == "静かな売り"
    assert out["items"]["MSFT"]["bench"] == "QQQ"
    assert "X" in out["errors"]
    assert "NOBENCH" not in out["items"]
    assert out["asof"] == "2026-12-04"
