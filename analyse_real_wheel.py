#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
analyse_real_wheel.py — deme_wheel.py の series.csv を読んで実物車輪ランの
駆動フェーズを要約する。smoke v9 (生成メッシュ, rp=2.5mm) の検証値と並べて
出すので、実物メッシュ (ラグ 2mm・幅 43mm) への切替で何が変わったか一目で
分かる。比較用の2本目の series.csv を渡すと収束確認 (rp 違い) も出す。

使い方 (ホスト fish, ~/deme-test に結果がある想定):
  python3 analyse_real_wheel.py ~/deme-test/DemoOutput_RealWheel_rp10/series.csv
  python3 analyse_real_wheel.py ~/deme-test/DemoOutput_RealWheel_rp10/series.csv \
      ~/deme-test/DemoOutput_RealWheel_rp125/series.csv

series.csv の列: t,wheel_x,wheel_z,sinkage_mm,dp_N,vertical_N,torque_Nm
(v11 以降は vx_mms, slip 列も付く。slip 列があれば平均スリップも出す)
駆動フェーズの集計はスクリプト本体と同じく後半 1/2 を使う。
"""
import csv
import sys
from pathlib import Path

# smoke v9 検証値 (2026-12-06, 生成メッシュ ラグ5mm・幅30mm, rp=2.5mm, slip 0.3)
# drive-phase means: vertical 0.407 N, DP +0.144 N, sinkage 1.69 mm,
# torque -0.0081 N·m, DP oscillation -0.02..+0.26 N
REF = {"label": "smoke v9 (生成メッシュ, rp=2.5mm)",
       "vertical_N": 0.407, "dp_N": 0.144, "sinkage_mm": 1.69,
       "torque_Nm": -0.0081, "dp_min": -0.02, "dp_max": 0.26}
LOAD_N = 0.4  # 荷重の公称値。vertical の平均がここから大きく外れたら読取を疑う


def load(path):
    rows = []
    with open(path, newline="") as fh:
        for r in csv.DictReader(fh):
            rows.append({k: float(v) for k, v in r.items()})
    if not rows:
        raise ValueError(f"empty series: {path}")
    return rows


def summarise(rows, label):
    drv = rows[len(rows) // 2:]
    n = len(drv)
    def mean(key):
        return sum(r[key] for r in drv) / n
    def rng(key):
        vs = [r[key] for r in drv]
        return min(vs), max(vs)
    travel_mm = (rows[-1]["wheel_x"] - rows[0]["wheel_x"]) * 1000.0
    sink_m, sink_M = rng("sinkage_mm")
    dp_m, dp_M = rng("dp_N")
    out = {
        "label": label, "frames": len(rows),
        "travel_mm": travel_mm,
        "sink_mean": mean("sinkage_mm"), "sink_min": sink_m, "sink_max": sink_M,
        "dp_mean": mean("dp_N"), "dp_min": dp_m, "dp_max": dp_M,
        "vert_mean": mean("vertical_N"),
        "torque_mean": mean("torque_Nm"),
    }
    if "slip" in rows[0]:
        s_m, s_M = rng("slip")
        out["slip_mean"] = mean("slip")
        out["slip_min"], out["slip_max"] = s_m, s_M
    return out


def show(s):
    print(f"--- {s['label']} (フレーム {s['frames']}, 駆動後半で集計) ---")
    print(f"走行距離: {s['travel_mm']:.0f} mm")
    if "slip_mean" in s:
        print(f"スリップ率 (実測ベース): 平均 {s['slip_mean']:.3f} "
              f"(範囲 {s['slip_min']:.3f}..{s['slip_max']:.3f})")
    print(f"沈下: 平均 {s['sink_mean']:.2f} mm (範囲 {s['sink_min']:.2f}..{s['sink_max']:.2f})"
          f"  [v9: {REF['sinkage_mm']:.2f} mm]")
    print(f"DP: 平均 {s['dp_mean']:+.3f} N (範囲 {s['dp_min']:+.3f}..{s['dp_max']:+.3f})"
          f"  [v9: {REF['dp_N']:+.3f} N, 範囲 {REF['dp_min']:+.2f}..{REF['dp_max']:+.2f}]")
    print(f"鉛直反力: 平均 {s['vert_mean']:.3f} N  [荷重 {LOAD_N:.1f} N, v9: {REF['vertical_N']:.3f} N]")
    print(f"トルク: 平均 {s['torque_mean']:+.4f} N·m  [v9: {REF['torque_Nm']:+.4f}]")
    # sanity checks
    if abs(s["vert_mean"] - LOAD_N) > 0.05 * LOAD_N:
        print(f"!! 注意: 鉛直反力の平均が荷重 {LOAD_N} N から 5% 以上外れている。"
              " 接触の読み取り (ContactAcc) か荷重設定を疑うこと。")
    if s["dp_mean"] < 0:
        print("!! 注意: DP 平均がマイナス。駆動ではなく抵抗が勝っている。"
              " スリップ・回転方向・ラグの噛みを確認すること。")


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    first = summarise(load(argv[1]), Path(argv[1]).parent.name)
    show(first)
    if len(argv) >= 3:
        second = summarise(load(argv[2]), Path(argv[2]).parent.name)
        print()
        show(second)
        print()
        print("--- 収束比較 (1本目 - 2本目) ---")
        for key, unit in [("sink_mean", "mm"), ("dp_mean", "N"),
                          ("vert_mean", "N"), ("torque_mean", "N·m")]:
            print(f"{key}: {first[key] - second[key]:+.4g} {unit}")
        print("目安: 沈下と DP の差が v9 のラグ通過振動幅 (DP ±0.14 N 程度) より"
              "小さければ、解像度はその量については収束寄り。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
