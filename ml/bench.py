"""모델 서버(RetinexFormer, Real-ESRGAN)의 처리 시간과 처리량을 잰다. Pod 안에서 localhost로 실행한다.

  python bench.py golden sample.png   크기별 기준 결과(입력, 중간, 최종)를 만든다 -> bench-out/golden/
  python bench.py run                 크기별·동시 요청 수별로 측정하고, 모든 응답을 기준과 비교한다
                                      -> bench-out/run-<시각>.csv

옵션: --sizes 0.5,1,2,4.5 (메가픽셀)  --concurrency 1,2,4  --requests 8 (조합마다 보낼 요청 수)
모델 환경의 Python으로 실행한다 (numpy, opencv 필요): $ML_ENV_DIR/envs/retinex-cu118/bin/python
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
import subprocess
import threading
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

OUT_DIR = Path(__file__).resolve().parent / "bench-out"
GOLDEN_DIR = OUT_DIR / "golden"
SAME_PSNR = 40.0  # 기준과 이 값(dB) 이상이면 같은 결과로 본다. GPU 연산 오차는 허용한다.


def post_image(url: str, png: bytes, fields: dict[str, str] | None = None) -> bytes:
    """multipart로 이미지를 보내고 응답 본문(이미지)을 돌려준다. 실패하면 예외를 던진다."""
    boundary = uuid.uuid4().hex
    body = b""
    for key, value in (fields or {}).items():
        body += f'--{boundary}\r\nContent-Disposition: form-data; name="{key}"\r\n\r\n{value}\r\n'.encode()
    body += (
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="image"; filename="input.png"\r\n'
            "Content-Type: image/png\r\n\r\n"
        ).encode()
        + png
        + f"\r\n--{boundary}--\r\n".encode()
    )
    request = urllib.request.Request(
        url, data=body, headers={"Content-Type": f"multipart/form-data; boundary={boundary}"}
    )
    with urllib.request.urlopen(request, timeout=900) as response:
        return response.read()


class Models:
    def __init__(self, host: str) -> None:
        self.enhance_url = f"http://{host}:9000/enhance"
        self.upscale_url = f"http://{host}:9001/upscale"

    def enhance(self, png: bytes) -> bytes:
        return post_image(self.enhance_url, png)

    def upscale(self, png: bytes) -> bytes:
        return post_image(self.upscale_url, png, {"face_enhance": "false"})  # 백엔드와 같은 옵션

    def pipeline(self, png: bytes) -> bytes:
        return self.upscale(self.enhance(png))


class GpuMonitor:
    """측정하는 동안 nvidia-smi로 GPU 사용률과 메모리를 0.2초마다 기록한다."""

    def __enter__(self) -> GpuMonitor:
        self.util: list[float] = []
        self.mem: list[float] = []
        try:
            self.proc = subprocess.Popen(
                [
                    "nvidia-smi",
                    "--query-gpu=utilization.gpu,memory.used",
                    "--format=csv,noheader,nounits",
                    "-lms",
                    "200",
                ],
                stdout=subprocess.PIPE,
                text=True,
            )
        except FileNotFoundError:
            self.proc = None
            return self
        threading.Thread(target=self._read, daemon=True).start()
        return self

    def _read(self) -> None:
        for line in self.proc.stdout:
            util, mem = (float(v) for v in line.split(",")[:2])
            self.util.append(util)
            self.mem.append(mem)

    def __exit__(self, *_: object) -> None:
        if self.proc:
            self.proc.terminate()


def encode(img: np.ndarray) -> bytes:
    return cv2.imencode(".png", img)[1].tobytes()


def decode(png: bytes) -> np.ndarray:
    return cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR)


def resize_to(img: np.ndarray, megapixels: float) -> np.ndarray:
    h, w = img.shape[:2]
    scale = math.sqrt(megapixels * 1e6 / (w * h))
    return cv2.resize(img, (round(w * scale), round(h * scale)), interpolation=cv2.INTER_AREA)


def psnr(a: np.ndarray, b: np.ndarray) -> float:
    """두 이미지가 얼마나 같은지(dB). 크기가 다르면 -1, 완전히 같으면 inf."""
    if a.shape != b.shape:
        return -1.0
    mse = np.mean((a.astype(np.float64) - b.astype(np.float64)) ** 2)
    return math.inf if mse == 0 else 10 * math.log10(255**2 / mse)


def golden_paths(mp: float) -> dict[str, Path]:
    return {name: GOLDEN_DIR / f"{mp}MP_{name}.png" for name in ("input", "enhanced", "result")}


def make_golden(models: Models, sample: np.ndarray, sizes: list[float]) -> None:
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    for mp in sizes:
        paths = golden_paths(mp)
        inp = encode(resize_to(sample, mp))
        enhanced = models.enhance(inp)
        result = models.upscale(enhanced)
        for name, data in zip(paths, (inp, enhanced, result), strict=True):
            paths[name].write_bytes(data)
        i, e, r = decode(inp), decode(enhanced), decode(result)
        print(
            f"{mp}MP  입력 {i.shape[1]}x{i.shape[0]}  중간 {e.shape[1]}x{e.shape[0]}"
            f"  결과 {r.shape[1]}x{r.shape[0]} ({len(result) / 1e6:.1f}MB)"
            f"  | 결과가 4배: {r.shape[:2] == (i.shape[0] * 4, i.shape[1] * 4)}"
            f"  중간이 입력과 다름(밝기 보정됨): {psnr(i, e) < SAME_PSNR}"
        )
    print(f"기준 결과를 저장했습니다: {GOLDEN_DIR}")


def run(models: Models, sizes: list[float], concurrency: list[int], n: int) -> None:
    rows = []
    for mp in sizes:
        paths = golden_paths(mp)
        if not all(p.exists() for p in paths.values()):
            raise SystemExit(f"{mp}MP 기준 결과가 없습니다. 먼저 golden을 실행하세요.")
        inp, enhanced = paths["input"].read_bytes(), paths["enhanced"].read_bytes()
        stages = {
            "enhance": (models.enhance, inp, decode(enhanced)),
            "upscale": (models.upscale, enhanced, decode(paths["result"].read_bytes())),
            "pipeline": (models.pipeline, inp, decode(paths["result"].read_bytes())),
        }
        for stage, (call, payload, expected) in stages.items():
            call(payload)  # 워밍업 (첫 요청의 CUDA 초기화 시간 제외)
            for c in concurrency:

                def one(
                    _: int, call=call, payload=payload, expected=expected
                ) -> tuple[float, str, float]:
                    start = time.perf_counter()
                    try:
                        out = call(payload)
                        return time.perf_counter() - start, "", psnr(decode(out), expected)
                    except Exception as e:  # HTTP 오류, 타임아웃, GPU 메모리 부족(500) 등
                        return time.perf_counter() - start, type(e).__name__, math.nan

                with GpuMonitor() as gpu, ThreadPoolExecutor(c) as pool:
                    start = time.perf_counter()
                    results = list(pool.map(one, range(n)))
                    wall = time.perf_counter() - start
                ok = [r for r in results if not r[1]]
                lat = sorted(r[0] for r in ok)
                row = {
                    "stage": stage,
                    "megapixels": mp,
                    "concurrency": c,
                    "requests": n,
                    "errors": n - len(ok),
                    "wall_s": round(wall, 2),
                    "per_min": round(len(ok) / wall * 60, 1),
                    "lat_p50": round(statistics.median(lat), 2) if lat else None,
                    "lat_p95": round(lat[min(len(lat) - 1, math.ceil(len(lat) * 0.95) - 1)], 2)
                    if lat
                    else None,
                    "gpu_mem_max_mb": max(gpu.mem, default=None),
                    "gpu_util_avg": round(statistics.mean(gpu.util), 1) if gpu.util else None,
                    "psnr_min": round(min(r[2] for r in ok), 1) if ok else None,
                    "mismatch": sum(1 for r in ok if r[2] < SAME_PSNR),
                }
                rows.append(row)
                print(
                    f"{stage:8} {mp:>4}MP c={c}  {row['per_min']:6.1f}건/분  p50 {row['lat_p50']}s"
                    f"  p95 {row['lat_p95']}s  오류 {row['errors']}  기준과 다름 {row['mismatch']}"
                    + (
                        f"  GPU {row['gpu_util_avg']}% {row['gpu_mem_max_mb']}MB"
                        if gpu.util
                        else "  GPU 측정 안 됨(nvidia-smi 없음)"
                    )
                )
    path = OUT_DIR / f"run-{datetime.now():%Y%m%d-%H%M%S}.csv"
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"결과를 저장했습니다: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="모델 서버 처리 시간·처리량 측정")
    parser.add_argument("mode", choices=["golden", "run"])
    parser.add_argument("sample", nargs="?", help="샘플 이미지 경로 (golden에서만 필요)")
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--sizes", default="0.5,1,2,4.5", help="입력 크기(메가픽셀), 쉼표로 구분")
    parser.add_argument("--concurrency", default="1,2,4", help="동시 요청 수, 쉼표로 구분")
    parser.add_argument("--requests", type=int, default=8, help="조합마다 보낼 요청 수")
    args = parser.parse_args()

    models = Models(args.host)
    sizes = [float(s) for s in args.sizes.split(",")]
    if args.mode == "golden":
        sample = cv2.imread(args.sample or "", cv2.IMREAD_COLOR)
        if sample is None:
            raise SystemExit(f"샘플 이미지를 읽을 수 없습니다: {args.sample}")
        make_golden(models, sample, sizes)
    else:
        run(models, sizes, [int(c) for c in args.concurrency.split(",")], args.requests)


if __name__ == "__main__":
    main()
