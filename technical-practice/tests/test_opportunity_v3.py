"""opportunity_v3.py のテスト（ネットワークには出ない）。"""

import math
import os
import sys
from datetime import date

import pandas as pd
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import opportunity_v3 as o  # noqa: E402


def q(start, end, val, filed):
    return {"start": start, "end": end, "val": val, "filed": filed}


def test_quarterly_flows_derives_q4_from_annual_and_keeps_first_filed():
    rows = [
        q("2024-01-01", "2024-03-31", 10, "2024-05-01"),
        q("2024-01-01", "2024-03-31", 99, "2025-05-01"),  # 後の修正は使わない
        q("2024-04-01", "2024-06-30", 11, "2024-08-01"),
        q("2024-07-01", "2024-09-30", 12, "2024-11-01"),
        q("2024-01-01", "2024-12-31", 50, "2025-02-15"),  # 通期 → Q4 = 50 − 33 = 17
    ]
    out = o.quarterly_flows(rows)
    assert [r["val"] for r in out] == [10, 11, 12, 17]
    assert out[-1]["filed"] == date(2025, 2, 15)
    ttm = o.ttm_series(out)
    assert len(ttm) == 1 and ttm[0]["ttm"] == 50 and ttm[0]["avail"] == date(2025, 2, 15)


def test_ttm_requires_consecutive_quarters():
    out = [{"end": date(2024, 3, 31), "val": 1, "filed": date(2024, 5, 1)},
           {"end": date(2024, 6, 30), "val": 1, "filed": date(2024, 8, 1)},
           {"end": date(2024, 12, 31), "val": 1, "filed": date(2025, 2, 1)},  # 9月期が抜けている
           {"end": date(2025, 3, 31), "val": 1, "filed": date(2025, 5, 1)}]
    assert o.ttm_series(out) == []


def test_fix_share_units_like_mcd_and_nvda():
    rows = [{"end": date(2023, m, 28), "val": 731.6e6, "filed": date(2023, m, 28)} for m in (3, 6, 9, 12)]
    rows.append({"end": date(2024, 3, 31), "val": 708.3, "filed": date(2024, 5, 1)})  # 百万株単位のまま
    rows.append({"end": date(2024, 6, 30), "val": 730e3, "filed": date(2024, 8, 1)})  # 千株単位のまま
    fixed, notes = o.fix_share_units(rows)
    assert fixed[4]["val"] == pytest.approx(708.3e6)
    assert fixed[5]["val"] == pytest.approx(730e6)
    assert len(notes) == 2


def test_fix_share_units_when_two_years_are_wrong_like_mcd():
    rows = [{"end": date(2023, 12, 31), "val": 731.6e6, "filed": date(2024, 2, 1)}]
    rows += [{"end": date(2024 + i // 4, 3 * (i % 4) + 3, 28), "val": 708.3, "filed": date(2024 + i // 4, 3 * (i % 4) + 3, 28)} for i in range(8)]
    fixed, _ = o.fix_share_units(rows)
    assert all(abs(r["val"] - 708.3e6) < 1 or abs(r["val"] - 731.6e6) < 1 for r in fixed)


def test_split_factor_uses_splits_after_filing():
    splits = [(date(2014, 4, 3), 1.998), (date(2022, 7, 18), 20.0)]
    assert o.split_factor_after(splits, date(2014, 4, 1)) == pytest.approx(39.96)
    assert o.split_factor_after(splits, date(2014, 5, 5)) == pytest.approx(20.0)
    assert o.split_factor_after(splits, date(2022, 7, 28)) == 1.0


def test_decompose_matches_nvda_example():
    # 手順4-1のNVDA：株価−32.3%・株数−0.8%・利益+47.3% → 価格49.6%／利益49.3%／株数1.1%（混合）
    d = o.decompose_cheapness(100, 67.7, 1000, 992, 100, 147.3)
    assert d["kind"] == "混合"
    assert d["price_share"] == pytest.approx(49.6, abs=0.3)
    assert d["profit_share"] == pytest.approx(49.3, abs=0.3)


def test_decompose_profit_led_and_no_decline():
    assert o.decompose_cheapness(100, 92.2, 100, 101.7, 100, 113.6)["kind"] == "利益主導"  # BXの型
    assert o.decompose_cheapness(100, 119.3, 100, 99.7, 100, 111.7)["kind"] == "倍率低下なし"  # LLYの型


def test_signal_a_state():
    assert o.signal_a_state([60, 40, 15]) == "下位20%圏内"
    assert o.signal_a_state([60, 15, 30, 45]) == "50%未満で継続中"
    assert o.signal_a_state([15, 60, 40]) == "圏外"
    assert o.signal_a_state([None, None]) == "計算できず"


def test_rs_combo_and_regime():
    assert o.rs_combo(1, 1) == "both_hold"
    assert o.rs_combo(-1, 1) == "spy_broken"
    assert o.rs_combo(1, -1) == "peer_broken"
    assert o.rs_combo(-1, -1) == "both_broken"
    assert o.regime_key(False, True) == "healthy"
    assert o.regime_key(True, True) == "broken_falling"
    assert o.regime_key(True, False) == "broken_rising"


def test_reading_encodes_verified_rules():
    assert o.reading("moat", "healthy", "both_broken", -5, -20)["tone"] == "bad"            # 罠
    assert "避難先" in o.reading("moat", "broken_falling", "both_hold", 10, -20)["text"]   # 避難先
    assert o.reading("rate", "broken_falling", "both_hold", 5, -20)["text"] == "一番強い欄"
    assert "範囲外" in o.reading("rate", "broken_falling", "both_broken", -31.9, -20)["text"]  # 今のNVDA


def _px(values, start="2018-01-02"):
    idx = pd.bdate_range(start, periods=len(values))
    return pd.Series(values, index=idx, dtype=float)


def test_build_end_to_end_with_synthetic_data():
    n = 1300
    up = [100 + i * 0.05 for i in range(n)]
    prices = {
        "SPY": _px(up), "HYG": _px([80] * (n - 50) + [76] * 50), "IEF": _px([100] * n),
        "^TNX": _px([4.0] * (n - 30) + [3.5] * 30),
        "AAA": _px(up[:-63] + [up[-64] * 0.8] * 63), "BBB": _px(up), "CCC": _px(up),
    }
    def facts(shares):
        quarters = []
        for y in range(2017, 2024):
            for qs, qe, fd in (("01-01", "03-31", "05-01"), ("04-01", "06-30", "08-01"), ("07-01", "09-30", "11-01"), ("10-01", "12-31", None)):
                if fd:
                    quarters.append({"start": f"{y}-{qs}", "end": f"{y}-{qe}", "val": 10.0, "filed": f"{y}-{fd}"})
            quarters.append({"start": f"{y}-01-01", "end": f"{y}-12-31", "val": 40.0, "filed": f"{y + 1}-02-15"})
        sh = [{"start": f"{y}-{a}", "end": f"{y}-{b}", "val": shares, "filed": f"{y}-{c}"}
              for y in range(2017, 2024) for a, b, c in (("01-01", "03-31", "05-01"), ("04-01", "06-30", "08-01"))]
        return {"OperatingIncomeLoss": {"units": {"USD": quarters}}, o.SHARE_TAG: {"units": {"shares": sh}}}
    facts_map = {"AAA": facts(1.0), "BBB": facts(1.0), "CCC": facts(1.0)}
    cfg = {
        "labels": {"x": {"name": "テスト", "main": ["AAA"], "peers": ["BBB", "CCC"]}},
        "rate_sensitive_labels": ["x"],
        "history": {"rate": {"broken_falling": {"both_broken": {"excess_12m": 10.3, "phases": 16}}}, "deep_rs_limit": -20.0},
    }
    out = o.build(prices, {}, facts_map, cfg, [])
    assert out["regime"]["key"] == "broken_falling"
    row = out["rows"][0]
    assert row["rs"]["combo"] == "both_broken"
    assert row["history"] == {"excess_12m": 10.3, "phases": 16, "few": False}
    lp = row["label_per"]
    assert lp["rel"] == pytest.approx(0.8 * up[-64] / up[-1], abs=0.01)
    assert lp["position"] is not None and lp["position"] <= 20
    assert lp["state"] == "下位20%圏内"
    assert lp["decomposition"]["kind"] == "価格主導"
