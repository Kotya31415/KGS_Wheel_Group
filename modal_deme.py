# modal_deme.py — deme_wheel.py を Modal (クラウド GPU) で実行するラッパー
# =====================================================================
# 使い方 (このファイルがあるフォルダで):
#   初回だけ:  pip install modal && modal setup
#   smoke:     modal run modal_deme.py
#   本番1件:   modal run modal_deme.py --mode run --tag rp10 \
#                --deme-args "--mesh wheel_real_12lug.obj --lug-h-mm 2 --rp-mm 1.0 --frame-time 0.05"
#   並列 sweep: modal run modal_deme.py --mode sweep   (下の SWEEP を編集)
#   結果DL:    modal volume get deme-results rp10/series.csv .
#
# 結果は Modal Volume "deme-results" に残る (コンテナは使い捨て)。
# 初回はイメージのビルド (deme のダウンロード等) に時間がかかる。
# 実行のたびに DEME のカーネルコンパイル (数分) が走り、その時間も課金対象。
# =====================================================================
import modal

# ---------------- 設定 (ここを書き換える) ----------------
GPU = "A10"               # "T4" / "L4" / "A10" / "A100" など。L4 が価格と性能のバランス良
TIMEOUT_S = 4 * 3600     # 1ランの最大時間 (秒)。本番ランは 4 時間を上限に設定
CPU = 4.0                # ホスト側 CPU コア数
MEMORY_MB = 8192         # ホスト側メモリ (MiB)

# sweep モードで並列実行する条件リスト (tag = 出力フォルダ名, args = deme_wheel.py の引数)
SWEEP = [
    {"tag": "conv_rp125_s30",
     "args": "--mesh wheel_real_12lug.obj --lug-h-mm 2 --rp-mm 1.25 --frame-time 0.05"},
    {"tag": "rp125_slip015",
     "args": "--mesh wheel_real_12lug.obj --lug-h-mm 2 --rp-mm 1.25 --slip 0.15 --frame-time 0.05"},
    {"tag": "rp125_slip050",
     "args": "--mesh wheel_real_12lug.obj --lug-h-mm 2 --rp-mm 1.25 --slip 0.5 --frame-time 0.05"},
]
# ----------------------------------------------------------

app = modal.App("deme-wheel")

image = (
    modal.Image.from_registry(
        "nvidia/cuda:12.8.1-devel-ubuntu24.04", add_python="3.12")
    .pip_install("deme[cuda12]")
    .add_local_file("deme_wheel.py", "/kit/deme_wheel.py")
    .add_local_file("analyse_real_wheel.py", "/kit/analyse_real_wheel.py")
    .add_local_file("wheel_real_12lug.obj", "/kit/wheel_real_12lug.obj")
)

results = modal.Volume.from_name("deme-results", create_if_missing=True)


@app.function(image=image, gpu=GPU, cpu=CPU, memory=MEMORY_MB,
              timeout=TIMEOUT_S, volumes={"/results": results})
def run_wheel(tag: str, deme_args: list) -> str:
    """1条件を実行し、結果を Volume に保存して要約テキストを返す。"""
    import subprocess
    import sys

    out_dir = "/results/" + tag
    cmd = [sys.executable, "/kit/deme_wheel.py", *deme_args,
           "--output-dir", out_dir]
    print("実行:", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, cwd="/kit")
    results.commit()

    ana = subprocess.run(
        [sys.executable, "/kit/analyse_real_wheel.py", out_dir + "/series.csv"],
        capture_output=True, text=True)
    return out_dir + "\n" + ana.stdout


@app.local_entrypoint()
def main(mode: str = "smoke", tag: str = "", deme_args: str = ""):
    import shlex
    import time

    if mode == "smoke":
        t = tag or "smoke"
        print(run_wheel.remote(t, ["--smoke-test", "--mesh",
                                   "wheel_real_12lug.obj", "--lug-h-mm", "2"]))
    elif mode == "run":
        t = tag or time.strftime("run_%Y%m%d_%H%M%S")
        print(run_wheel.remote(t, shlex.split(deme_args)))
    elif mode == "sweep":
        tags = [c["tag"] for c in SWEEP]
        argss = [shlex.split(c["args"]) for c in SWEEP]
        for res in run_wheel.map(tags, argss):
            print(res)
            print("-" * 60)
    else:
        raise SystemExit("mode は smoke / run / sweep のいずれか")
    print("結果のダウンロード例: modal volume get deme-results <tag>/series.csv .")
