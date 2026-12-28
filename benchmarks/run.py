"""Reproducible benchmark for the two article test images.

The benchmark measures colour usage, palette-retention ratios, mean CIE76
error and quantisation time. It also generates both full chart images and
pixel-only previews for every supported mode.
"""

from __future__ import annotations

import gc
import json
import os
import platform
import statistics
import time
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, __version__ as pillow_version

import fuse_bead_pattern_generator as bg


ROOT = Path(__file__).resolve().parents[1]
IMAGE_DIR = ROOT / "images"
OUTPUT_DIR = IMAGE_DIR / "benchmarks"
RESULT_PATH = ROOT / "benchmark-results.json"
COLOUR_MODES = ("cl", "clm", "cm", "cms", "cs")
ALL_MODES = (*COLOUR_MODES, "bw")
TIMED_RUNS = 3

CASES = (
    {
        "id": "people",
        "label": "人物照片",
        "input": IMAGE_DIR / "people-source.jpg",
        "width": "auto",
        "height": 200,
    },
    {
        "id": "rabbit",
        "label": "兔子插画",
        "input": IMAGE_DIR / "rabbit-source.png",
        "width": "auto",
        "height": 50,
    },
)


def used_colour_count(counts: dict[str, int]) -> int:
    return sum(value > 0 for value in counts.values())


def mean_cie76(
    resized: Image.Image,
    quantised: list[list[str]],
    palette: bg.PaletteType,
) -> float:
    """Return the mean CIE76 distance from source pixels to assigned beads."""
    rgba = np.asarray(resized.convert("RGBA"), dtype=np.uint8)
    visible = rgba[:, :, 3] != 0
    if not np.any(visible):
        return 0.0

    source_lab = bg._rgb_array_to_lab(rgba[:, :, :3][visible])
    assigned_rgb = np.asarray(
        [
            palette[quantised[y][x]]
            for y, x in np.argwhere(visible)
        ],
        dtype=np.uint8,
    )
    assigned_lab = bg._rgb_array_to_lab(assigned_rgb)
    return float(np.linalg.norm(source_lab - assigned_lab, axis=1).mean())


def build_quantiser(
    resized: Image.Image,
    mode: str,
    palette: bg.PaletteType,
    palette_order: list[str],
) -> Callable[[], tuple[list[list[str]], dict[str, int]]]:
    """Build an isolated single-mode quantiser for timing."""
    if mode == "bw":
        return lambda: bg.quantise_bw(resized, palette)

    def run_colour_mode() -> tuple[list[list[str]], dict[str, int]]:
        context = bg._prepare_quantisation_context(
            resized,
            palette,
            palette_order,
        )
        if mode == "cl":
            return bg._materialise_numpy_quantisation(
                context,
                context.cl_palette_indices,
            )

        k_cl = (
            len(set(context.cl_palette_indices.tolist()))
            if context.cl_palette_indices.size
            else 0
        )
        targets = bg._mode_target_colour_counts(
            context.width * context.height,
            k_cl,
        )
        target = targets[mode]
        subset = bg._select_palette_subsets_numpy(context, [target])[target]
        return bg._quantise_numpy_subset(context, subset)

    return run_colour_mode


def timed_mean(function: Callable[[], object]) -> float:
    """Warm once, then return the mean of three timed runs."""
    function()
    gc.collect()
    timings: list[float] = []
    for _ in range(TIMED_RUNS):
        started = time.perf_counter()
        function()
        timings.append(time.perf_counter() - started)
        gc.collect()
    return statistics.mean(timings)


def analyse_case(case: dict[str, object]) -> dict[str, object]:
    source_path, resized, width, height = bg._prepare_resized_source(
        str(case["input"]),
        case["width"],
        case["height"],
        bg.DEFAULT_ALPHA_CROP_THRESHOLD,
    )
    palette = bg.load_palette()
    palette_order = [key for key, value in palette.items() if value is not None]

    quantised_by_mode: dict[str, list[list[str]]] = {}
    counts_by_mode: dict[str, dict[str, int]] = {}
    elapsed_by_mode: dict[str, float] = {}

    for mode in ALL_MODES:
        quantiser = build_quantiser(resized, mode, palette, palette_order)
        elapsed_by_mode[mode] = timed_mean(quantiser)
        quantised, counts = quantiser()
        quantised_by_mode[mode] = quantised
        counts_by_mode[mode] = counts

    colour_counts = {
        mode: used_colour_count(counts_by_mode[mode])
        for mode in COLOUR_MODES
    }
    cl_count = colour_counts["cl"]
    colour_metrics = {
        mode: {
            "colour_count": colour_counts[mode],
            "relative_to_cl_percent": round(
                colour_counts[mode] / cl_count * 100,
                1,
            ) if cl_count else 0.0,
            "mean_cie76": round(
                mean_cie76(resized, quantised_by_mode[mode], palette),
                2,
            ),
            "quantisation_seconds": round(elapsed_by_mode[mode], 3),
        }
        for mode in COLOUR_MODES
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    full_started = time.perf_counter()
    outputs = bg.generate_pixel_art_multi(
        input_path=str(source_path),
        width_px=case["width"],
        height_px=case["height"],
        quant_modes=ALL_MODES,
        pure=True,
        output_dir=OUTPUT_DIR,
        alpha_crop_threshold=bg.DEFAULT_ALPHA_CROP_THRESHOLD,
    )
    full_elapsed = time.perf_counter() - full_started

    output_map = {
        mode: {
            "chart": Path(chart).relative_to(ROOT).as_posix(),
            "preview": Path(preview).relative_to(ROOT).as_posix() if preview else None,
        }
        for mode, (chart, preview) in zip(ALL_MODES, outputs)
    }

    return {
        "id": case["id"],
        "label": case["label"],
        "source": source_path.relative_to(ROOT).as_posix(),
        "source_size": list(Image.open(source_path).size),
        "grid_size": [width, height],
        "colour_modes": colour_metrics,
        "bw": {
            "quantisation_seconds": round(elapsed_by_mode["bw"], 3),
        },
        "all_modes_end_to_end_seconds": round(full_elapsed, 3),
        "outputs": output_map,
    }


def main() -> None:
    results = {
        "generator_version": bg.__version__,
        "python_version": platform.python_version(),
        "pillow_version": pillow_version,
        "numpy_version": np.__version__,
        "platform": platform.platform(),
        "processor": os.environ.get("PROCESSOR_IDENTIFIER") or platform.processor(),
        "logical_cpu_count": os.cpu_count(),
        "timed_runs": TIMED_RUNS,
        "timing_scope": "resized image to quantised palette grid; chart drawing excluded",
        "cases": [analyse_case(case) for case in CASES],
    }
    RESULT_PATH.write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
