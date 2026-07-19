"""
fuse_bead_pattern_generator.py
==============================

This module contains functionality to turn an arbitrary input image
into a pixel art “chart” according to a predefined colour palette.  It
takes as input an image, a desired horizontal and vertical chart size
(number of pixels), and a quantisation mode.  The resulting
picture uses a regular chart of 50×50‑pixel cells: one cell per
quantised pixel plus a border of coordinate cells around the outside.

Each coloured cell is filled with a solid block of colour from the
palette and labelled with that palette’s key (e.g. ``"A1"``).  Thin
black lines (2 px wide) divide every cell, and thicker lines (6 px
wide) separate groups of five cells in both directions as well as the
outer border.  Coordinate cells are white with black numbers and
enumerate the pixel positions starting from 1.  A legend appears at
the bottom of the canvas listing each colour used, showing the
sampled number of occurrences and a swatch with a rounded border.
An optional pure output can also be generated; it contains only the
pixel blocks themselves, rendered without coordinates, grid lines or
labels. If the input image contains fully transparent pixels, those
pixels are preserved as blank white cells with no palette label in
the chart output, while the pure output preserves them as transparent
pixels. When an alpha channel is present, near-transparent noise is
ignored while the outer crop box is calculated. The cropped subject is
then scaled proportionally and centred in the requested grid.

Two quantisation families are supported:

* ``bw`` – a low-difficulty mode that converts the image to greyscale and each
  pixel is mapped to one of eight grey values corresponding to the
  palette entries ``H2``, ``H10``, ``H11``, ``H3``, ``H4``, ``H5``,
  ``H6`` and ``H7``. Using fewer bead colours makes preparation and
  sorting simpler.
* ``cs`` – uses a fixed-size globally optimised palette subset in CIE
  Lab space with the strongest compression ratio, so the final artwork
  uses the fewest colours among the colour modes.
* ``cms`` – uses a fixed-size globally optimised palette subset in CIE
  Lab space with a medium-strong compression ratio between ``cm`` and
  ``cs``.
* ``cm`` – uses a fixed-size globally optimised palette subset in CIE
  Lab space with a medium compression ratio to balance fidelity and
  colour count.
* ``clm`` – uses a fixed-size globally optimised palette subset in CIE
  Lab space with a light compression ratio between ``cl`` and ``cm``.
* ``cl`` – every sampled pixel is mapped directly to the closest
  colour in the full palette using Euclidean distance in CIE Lab
  space.

The module is written with modularity in mind. Each task — loading
the palette, resampling the image, quantising colours, determining
text colour, drawing the chart, composing the legend, and optionally
exporting the pure pixel image — lives in its own function. This
should make it easy to adapt or extend the code later.

Example
-------
To generate a pixel art image from ``input.jpg`` with a 32×32 grid
using the ``cl`` mode:

.. code-block:: python

   from fuse_bead_pattern_generator import generate_pixel_art
   generate_pixel_art('input.jpg', width_px=32, height_px='auto',
                      quant_mode='cl', pure=False)

You can also call this module directly from the command line:

.. code-block:: bash

   python fuse_bead_pattern_generator.py input.jpg \
       --width 32 --height auto --mode cm --pure

"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Sequence, Tuple

from PIL import Image, ImageDraw, ImageFont

try:
    import numpy as np
except ImportError:  # Optional: the script keeps a pure-Python fallback.
    np = None


# -----------------------------------------------------------------------------
# Colour palette definition
#
# The palette is defined as a mapping from a short name (e.g. "A1") to an
# RGB tuple. ``None`` marks a catalogue entry that must not be selected.

RGB = Tuple[int, int, int]
PaletteType = Dict[str, RGB | None]
EMPTY_KEY = "__EMPTY__"
VALID_MODES = ("bw", "cs", "cms", "cm", "clm", "cl")
__version__ = "1.0.0"
DEFAULT_ALPHA_CROP_THRESHOLD = 1
NUMPY_GREEDY_BLOCK_SIZE = 32


def load_palette() -> PaletteType:
    """Return the predefined colour palette.

    The palette keys (e.g. ``"A1"``, ``"B2"``) are mapped to 3‑tuples
    representing their RGB values. Colours are kept in catalogue order;
    ``None`` marks a transparent or unused entry.
    """
    colors: PaletteType = {
        # Reds/Yellows (Group A)
        "A1": (250, 245, 207),
        "A2": (252, 254, 214),
        "A3": (252, 255, 148),
        "A4": (247, 238,  91),
        "A5": (237, 218,  54),
        "A6": (253, 169,  81),
        "A7": (250, 140,  81),
        "A8": (253, 217,  77),
        "A9": (250, 156,  94),
        "A10": (246, 125,  52),
        "A11": (254, 219, 155),
        "A12": (253, 162, 117),
        "A13": (253, 199, 103),
        "A14": (234,  89,  68),
        "A15": (251, 245,  95),
        "A16": (253, 254, 152),
        "A17": (252, 226, 113),
        "A18": (252, 192, 128),
        "A19": (253, 126, 119),
        "A20": (249, 214, 112),
        "A21": (250, 227, 147),
        "A22": (238, 249, 121),
        "A23": (227, 200, 189),
        "A24": (243, 245, 170),
        "A25": (253, 215, 132),
        "A26": (254, 200,  50),

        # Greens (Group B)
        "B1": (221, 241,  56),
        "B2": (101, 243,  69),
        "B3": (160, 247, 134),
        "B4": ( 96, 222,  53),
        "B5": ( 56, 224,  88),
        "B6": (100, 224, 164),
        "B7": ( 62, 175, 123),
        "B8": ( 29, 156,  85),
        "B9": ( 42,  81,  54),
        "B10": (155, 208, 188),
        "B11": ( 98, 112,  51),
        "B12": ( 26, 110,  61),
        "B13": (201, 232, 128),
        "B14": (172, 231,  77),
        "B15": ( 48,  83,  53),
        "B16": (192, 237, 156),
        "B17": (158, 178,  63),
        "B18": (231, 239,  78),
        "B19": ( 38, 183, 144),
        "B20": (202, 237, 207),
        "B21": ( 24,  98, 107),
        "B22": ( 10,  66,  65),
        "B23": ( 53,  60,  26),
        "B24": (143, 250, 168),
        "B25": ( 78, 132, 109),
        "B26": (144, 124,  53),
        "B27": (208, 224, 175),
        "B28": (159, 228, 184),
        "B29": (198, 223,  95),
        "B30": (227, 251, 177),
        "B31": (177, 229, 150),
        "B32": (146, 173,  96),

        # Blues (Group C)
        "C1": (240, 254, 229),
        "C2": (172, 246, 251),
        "C3": (159, 241, 251),
        "C4": ( 68, 205, 251),
        "C5": (  3, 172, 227),
        "C6": ( 86, 167, 233),
        "C7": ( 58, 119, 202),
        "C8": ( 16,  82, 192),
        "C9": ( 51,  73, 195),
        "C10": ( 61, 187, 227),
        "C11": ( 39, 223, 210),
        "C12": ( 31,  51,  78),
        "C13": (205, 231, 254),
        "C14": (214, 253, 252),
        "C15": ( 33, 197, 196),
        "C16": ( 24,  88, 160),
        "C17": (  2, 207, 246),
        "C18": ( 33,  50,  68),
        "C19": ( 24, 134, 157),
        "C20": ( 24, 113, 171),
        "C21": (191, 222, 253),
        "C22": (107, 177, 187),
        "C23": (200, 226, 249),
        "C24": (126, 198, 248),
        "C25": (169, 232, 224),
        "C26": ( 65, 174, 210),
        "C27": (208, 222, 249),
        "C28": (189, 206, 232),
        "C29": ( 54,  75, 136),

        # Purples (Group D)
        "D1": (172, 183, 239),
        "D2": (134, 141, 211),
        "D3": ( 54,  83, 175),
        "D4": ( 22,  44, 126),
        "D5": (178,  77, 200),
        "D6": (179, 123, 222),
        "D7": (134,  89, 170),
        "D8": (226, 211, 254),
        "D9": (214, 186, 245),
        "D10": ( 47,  28,  73),
        "D11": (190, 185, 226),
        "D12": (220, 153, 204),
        "D13": (181,   2, 145),
        "D14": (139,  39, 149),
        "D15": ( 49,  30, 143),
        "D16": (225, 229, 241),
        "D17": (202, 211, 250),
        "D18": (154, 100, 183),
        "D19": (218, 196, 219),
        "D20": (154,  53, 174),
        "D21": (150,   4, 148),
        "D22": ( 56,  57, 150),
        "D23": (233, 220, 246),
        "D24": (118, 138, 225),
        "D25": ( 73,  80, 195),
        "D26": (216, 199, 235),

        # Pinks (Group E)
        "E1": (244, 212, 202),
        "E2": (254, 192, 223),
        "E3": (246, 189, 232),
        "E4": (235,  97, 157),
        "E5": (240,  84, 158),
        "E6": (236,  63, 116),
        "E7": (199,  53, 116),
        "E8": (253, 204, 233),
        "E9": (228, 119, 202),
        "E10": (210,  59, 150),
        "E11": (247, 218, 212),
        "E12": (249, 147, 193),
        "E13": (181,   1, 107),
        "E14": (248, 212, 188),
        "E15": (246, 201, 204),
        "E16": (252, 245, 237),
        "E17": (247, 227, 252),
        "E18": (252, 201, 220),
        "E19": (245, 187, 209),
        "E20": (215, 198, 206),
        "E21": (192, 158, 165),
        "E22": (179, 140, 159),
        "E23": (147, 125, 138),
        "E24": (224, 189, 229),

        # Reds (Group F)
        "F1": (253, 147, 128),
        "F2": (247,  61,  75),
        "F3": (240,  76,  64),
        "F4": (249,  40,  63),
        "F5": (227,   2,  40),
        "F6": (145,  54,  53),
        "F7": (145,  25,  50),
        "F8": (187,   2,  38),
        "F9": (224, 103, 122),
        "F10": (135,  70,  40),
        "F11": ( 90,  34,  35),
        "F12": (248,  81, 109),
        "F13": (244,  92,  69),
        "F14": (250, 173, 179),
        "F15": (213,   5,  39),
        "F16": (247, 190, 170),
        "F17": (235, 156, 125),
        "F18": (208, 126,  74),
        "F19": (191,  68,  74),
        "F20": (198, 148, 149),
        "F21": (240, 184, 198),
        "F22": (247, 195, 208),
        "F23": (238, 126, 108),
        "F24": (224, 157, 175),
        "F25": (231,  71,  86),

        # Browns/Oranges (Group G)
        "G1": (254, 228, 211),
        "G2": (250, 199, 170),
        "G3": (241, 196, 165),
        "G4": (220, 178, 136),
        "G5": (231, 178,  82),
        "G6": (226, 161,  19),
        "G7": (152,  92,  58),
        "G8": (113,  60,  46),
        "G9": (228, 182, 133),
        "G10": (217, 140,  68),
        "G11": (220, 199, 152),
        "G12": (254, 201, 148),
        "G13": (174, 114,  77),
        "G14": (139, 105,  77),
        "G15": (246, 249, 228),
        "G16": (242, 216, 193),
        "G17": (121,  84,  78),
        "G18": (255, 227, 215),
        "G19": (221, 125,  64),
        "G20": (165,  69,  47),
        "G21": (179, 134,  96),

        # Greyscale / Neutrals (Group H)
        # Note: H1 is transparent and therefore not included for quantisation.
        "H1": None,
        "H2": (255, 255, 255),
        "H3": (180, 180, 180),
        "H4": (135, 135, 135),
        "H5": ( 70,  70,  70),
        "H6": ( 44,  44,  44),
        "H7": (  1,   1,   1),
        "H8": (231, 214, 220),
        "H9": (238, 238, 238),
        "H10": (235, 235, 235),
        "H11": (205, 205, 205),
        "H12": (253, 246, 238),
        "H13": (245, 242, 211),
        "H14": (206, 215, 212),
        "H15": (152, 166, 166),
        "H16": ( 27,  18,  19),
        "H17": (240, 238, 239),
        "H18": (252, 254, 248),
        "H19": (240, 237, 230),
        "H20": (150, 160, 159),
        "H21": (248, 252, 229),
        "H22": (203, 203, 211),
        "H23": (155, 156, 150),

        # Muted / Mixed (Group M)
        "M1": (186, 199, 181),
        "M2": (143, 153, 148),
        "M3": (106, 125, 128),
        "M4": (224, 212, 188),
        "M5": (209, 203, 174),
        "M6": (176, 170, 134),
        "M7": (176, 167, 150),
        "M8": (174, 128, 130),
        "M9": (166, 136, 100),
        "M10": (196, 179, 187),
        "M11": (157, 118, 147),
        "M12": ( 98,  75,  81),
        "M13": (199, 146, 104),
        "M14": (196, 117, 100),
        "M15": (118, 126, 124),
    }
    return colors


# -----------------------------------------------------------------------------
# Utilities


def _srgb_channel_to_linear(value: float) -> float:
    """Convert one sRGB channel in the range 0..1 to linear light."""
    if value <= 0.04045:
        return value / 12.92
    return ((value + 0.055) / 1.055) ** 2.4


def rgb_to_lab(rgb: Tuple[int, int, int]) -> Tuple[float, float, float]:
    """Convert an sRGB colour to CIE Lab (D65/2°)."""
    r, g, b = rgb
    r_lin = _srgb_channel_to_linear(r / 255.0)
    g_lin = _srgb_channel_to_linear(g / 255.0)
    b_lin = _srgb_channel_to_linear(b / 255.0)

    x = r_lin * 0.4124564 + g_lin * 0.3575761 + b_lin * 0.1804375
    y = r_lin * 0.2126729 + g_lin * 0.7151522 + b_lin * 0.0721750
    z = r_lin * 0.0193339 + g_lin * 0.1191920 + b_lin * 0.9503041

    x_ref = 0.95047
    y_ref = 1.00000
    z_ref = 1.08883

    def _f(t: float) -> float:
        delta = 6 / 29
        if t > delta ** 3:
            return t ** (1 / 3)
        return t / (3 * delta ** 2) + 4 / 29

    fx = _f(x / x_ref)
    fy = _f(y / y_ref)
    fz = _f(z / z_ref)

    l_val = 116 * fy - 16
    a_val = 500 * (fx - fy)
    b_val = 200 * (fy - fz)
    return (l_val, a_val, b_val)


def lab_distance(c1: Tuple[float, float, float], c2: Tuple[float, float, float]) -> float:
    """Compute squared Euclidean distance between two Lab colours."""
    return sum((a - b) ** 2 for a, b in zip(c1, c2))


def _base_retention_clm(k_cl: int) -> float:
    """Return the smooth base retention curve for the clm family.

    Target behaviour is intentionally stronger than before, aiming for a
    palette-size ladder close to:

        cl  = 100%
        clm ≈ 80%
        cm  ≈ 60%
        cms ≈ 40%
        cs  ≈ 20%

    A small complexity-dependent bonus is retained so extremely small
    colour sets are not over-compressed.
    """
    return 0.80 + 0.10 * math.exp(-k_cl / 18)


def _base_retention_cm(k_cl: int) -> float:
    """Return the smooth base retention curve for the cm family."""
    return 0.60 + 0.14 * math.exp(-k_cl / 18)


def _base_retention_cms(k_cl: int) -> float:
    """Return the smooth base retention curve for the cms family."""
    return 0.40 + 0.16 * math.exp(-k_cl / 18)


def _base_retention_cs(k_cl: int) -> float:
    """Return the smooth base retention curve for the cs family."""
    return 0.20 + 0.18 * math.exp(-k_cl / 18)


def _size_uplift(pixel_count: int) -> float:
    """Return a small uplift for lower-resolution outputs.

    Small grids should be compressed more gently, so the retention rates
    are nudged slightly upward when the total pixel count is low. The
    uplift is intentionally modest so the global ladder still stays near
    the target 80/60/40/20 profile.
    """
    return 0.06 * math.exp(-math.sqrt(pixel_count) / 22)


def _retention_for_mode(mode: str, k_cl: int, pixel_count: int) -> float:
    """Return the smooth retention ratio for one colour difficulty mode."""
    if mode == 'cl':
        return 1.0

    uplift = _size_uplift(pixel_count)
    base_map = {
        'clm': _base_retention_clm(k_cl),
        'cm': _base_retention_cm(k_cl),
        'cms': _base_retention_cms(k_cl),
        'cs': _base_retention_cs(k_cl),
    }
    try:
        base = base_map[mode]
    except KeyError as exc:
        raise ValueError(f"Unsupported retention mode: {mode}") from exc

    return base + uplift * (1 - base)

def _mode_target_colour_counts(pixel_count: int, k_cl: int) -> Dict[str, int]:
    """Return monotonic target palette sizes for clm/cm/cms/cs.

    The smooth retention curves define the raw target subset sizes.
    This helper then enforces the natural difficulty ordering:

        cl > clm > cm > cms > cs
    """
    if k_cl <= 1:
        return {'clm': 1, 'cm': 1, 'cms': 1, 'cs': 1}

    raw_targets = {
        mode: max(1, round(k_cl * _retention_for_mode(mode, k_cl, pixel_count)))
        for mode in ('clm', 'cm', 'cms', 'cs')
    }

    targets: Dict[str, int] = {}
    targets['clm'] = max(1, min(k_cl - 1, raw_targets['clm'])) if k_cl >= 2 else 1
    targets['cm'] = max(1, min(targets['clm'] - 1, raw_targets['cm'])) if targets['clm'] >= 2 else 1
    targets['cms'] = max(1, min(targets['cm'] - 1, raw_targets['cms'])) if targets['cm'] >= 2 else 1
    targets['cs'] = max(1, min(targets['cms'] - 1, raw_targets['cs'])) if targets['cms'] >= 2 else 1
    return targets


@dataclass(frozen=True)
class QuantisationContext:
    """Reusable NumPy analysis for all colour modes of one resized image."""

    width: int
    height: int
    palette_keys: Tuple[str, ...]
    weights: Any
    distance_matrix: Any
    pixel_point_indices: Any
    cl_palette_indices: Any


def _rgb_array_to_lab(rgb_values: Any) -> Any:
    """Vectorise the scalar sRGB-to-CIE-Lab conversion for an ``N×3`` array."""
    if np is None:
        raise RuntimeError("NumPy is required for vectorised colour conversion")

    rgb = np.asarray(rgb_values, dtype=np.float64) / 255.0
    linear = np.where(
        rgb <= 0.04045,
        rgb / 12.92,
        ((rgb + 0.055) / 1.055) ** 2.4,
    )

    transform = np.array(
        [
            [0.4124564, 0.3575761, 0.1804375],
            [0.2126729, 0.7151522, 0.0721750],
            [0.0193339, 0.1191920, 0.9503041],
        ],
        dtype=np.float64,
    )
    xyz = linear @ transform.T
    xyz /= np.array([0.95047, 1.00000, 1.08883], dtype=np.float64)

    delta = 6.0 / 29.0
    threshold = delta ** 3
    f_xyz = np.where(
        xyz > threshold,
        np.cbrt(xyz),
        xyz / (3.0 * delta ** 2) + 4.0 / 29.0,
    )

    lab = np.empty_like(f_xyz)
    lab[:, 0] = 116.0 * f_xyz[:, 1] - 16.0
    lab[:, 1] = 500.0 * (f_xyz[:, 0] - f_xyz[:, 1])
    lab[:, 2] = 200.0 * (f_xyz[:, 1] - f_xyz[:, 2])
    return lab


def _prepare_quantisation_context(
    image: Image.Image,
    palette: PaletteType,
    palette_order: Sequence[str],
) -> QuantisationContext:
    """Analyse one resized image once for reuse by all colour modes."""
    if np is None:
        raise RuntimeError("NumPy is not available")

    rgba = np.asarray(image.convert('RGBA'), dtype=np.uint8)
    height, width = rgba.shape[:2]
    visible_mask = rgba[:, :, 3] != 0
    visible_rgb = rgba[:, :, :3][visible_mask]

    palette_keys = tuple(key for key in palette_order if palette[key] is not None)
    if not palette_keys:
        raise ValueError("The palette does not contain any selectable colours")

    palette_rgb = np.asarray([palette[key] for key in palette_keys], dtype=np.uint8)
    palette_lab = _rgb_array_to_lab(palette_rgb)

    pixel_point_indices = np.full((height, width), -1, dtype=np.int32)
    if visible_rgb.size == 0:
        empty_distances = np.empty((0, len(palette_keys)), dtype=np.float64)
        return QuantisationContext(
            width=width,
            height=height,
            palette_keys=palette_keys,
            weights=np.empty(0, dtype=np.int64),
            distance_matrix=empty_distances,
            pixel_point_indices=pixel_point_indices,
            cl_palette_indices=np.empty(0, dtype=np.int32),
        )

    # ``np.unique`` sorts values. Reorder its result by first occurrence so
    # floating-point summation and deterministic tie behaviour stay close to
    # the original pure-Python implementation.
    unique_rgb, first_indices, inverse_sorted, counts = np.unique(
        visible_rgb,
        axis=0,
        return_index=True,
        return_inverse=True,
        return_counts=True,
    )
    first_order = np.argsort(first_indices, kind='stable')
    old_to_new = np.empty_like(first_order)
    old_to_new[first_order] = np.arange(len(first_order))
    unique_rgb = unique_rgb[first_order]
    counts = counts[first_order]
    inverse = old_to_new[inverse_sorted]

    pixel_point_indices[visible_mask] = inverse.astype(np.int32, copy=False)
    point_lab = _rgb_array_to_lab(unique_rgb)
    delta = point_lab[:, None, :] - palette_lab[None, :, :]
    distance_matrix = np.einsum('ijk,ijk->ij', delta, delta, optimize=True)
    cl_palette_indices = np.argmin(distance_matrix, axis=1).astype(np.int32, copy=False)

    return QuantisationContext(
        width=width,
        height=height,
        palette_keys=palette_keys,
        weights=counts.astype(np.int64, copy=False),
        distance_matrix=distance_matrix,
        pixel_point_indices=pixel_point_indices,
        cl_palette_indices=cl_palette_indices,
    )


def _greedy_palette_path_numpy(
    distance_matrix: Any,
    weights: Any,
    max_target_colour_count: int,
    block_size: int = NUMPY_GREEDY_BLOCK_SIZE,
) -> List[int]:
    """Return one greedy selection path up to the largest requested subset."""
    if np is None:
        raise RuntimeError("NumPy is not available")

    point_count, palette_size = distance_matrix.shape
    target = max(0, min(max_target_colour_count, point_count, palette_size))
    if target == 0:
        return []

    selected: List[int] = []
    selected_mask = np.zeros(palette_size, dtype=bool)
    current_best = np.full(point_count, np.inf, dtype=np.float64)
    weighted = np.asarray(weights, dtype=np.float64)

    for _ in range(target):
        remaining = np.flatnonzero(~selected_mask)
        best_idx: int | None = None
        best_score = float('inf')
        best_updated: Any = None

        for start in range(0, len(remaining), block_size):
            block = remaining[start:start + block_size]
            candidate_best = np.minimum(
                current_best[:, None],
                distance_matrix[:, block],
            )
            scores = weighted @ candidate_best
            local_position = int(np.argmin(scores))
            score = float(scores[local_position])
            if score < best_score:
                best_score = score
                best_idx = int(block[local_position])
                best_updated = candidate_best[:, local_position].copy()

        if best_idx is None or best_updated is None:
            break
        selected.append(best_idx)
        selected_mask[best_idx] = True
        current_best = best_updated

    return selected


def _refine_palette_subset_numpy(
    distance_matrix: Any,
    weights: Any,
    initial_indices: Sequence[int],
) -> List[int]:
    """Apply the original deterministic first-improvement swap refinement."""
    if np is None:
        raise RuntimeError("NumPy is not available")

    selected = list(initial_indices)
    if not selected:
        return []

    palette_size = distance_matrix.shape[1]
    selected_set = set(selected)
    remaining = [idx for idx in range(palette_size) if idx not in selected_set]
    if not remaining:
        return selected

    weighted = np.asarray(weights, dtype=np.float64)
    standalone_costs = weighted @ distance_matrix[:, remaining]
    standalone_order = np.argsort(standalone_costs, kind='stable')
    candidate_pool = [remaining[int(pos)] for pos in standalone_order[: min(12, len(remaining))]]

    selected_distances = distance_matrix[:, selected]
    current_best = np.min(selected_distances, axis=1)
    current_cost = float(weighted @ current_best)

    improved = True
    passes = 0
    while improved and passes < 3:
        improved = False
        passes += 1

        selected_distances = distance_matrix[:, selected]
        nearest_positions = np.argmin(selected_distances, axis=1)
        best_distances = selected_distances[
            np.arange(selected_distances.shape[0]),
            nearest_positions,
        ]
        if len(selected) > 1:
            second_best = np.partition(selected_distances, 1, axis=1)[:, 1]
        else:
            second_best = np.full_like(best_distances, np.inf)

        selected_set = set(selected)
        valid_candidates = [idx for idx in candidate_pool if idx not in selected_set]
        if not valid_candidates:
            break
        candidate_distances = distance_matrix[:, valid_candidates]

        for selected_position in range(len(selected)):
            base_without_selected = np.where(
                nearest_positions == selected_position,
                second_best,
                best_distances,
            )
            trial_best = np.minimum(
                base_without_selected[:, None],
                candidate_distances,
            )
            trial_costs = weighted @ trial_best
            improving_positions = np.flatnonzero(trial_costs + 1e-9 < current_cost)
            if improving_positions.size:
                candidate_position = int(improving_positions[0])
                selected[selected_position] = valid_candidates[candidate_position]
                current_cost = float(trial_costs[candidate_position])
                improved = True
                break

    return selected


def _select_palette_subsets_numpy(
    context: QuantisationContext,
    target_colour_counts: Sequence[int],
) -> Dict[int, List[int]]:
    """Select several independent refined subsets while sharing one greedy path."""
    if np is None:
        raise RuntimeError("NumPy is not available")

    point_count, palette_size = context.distance_matrix.shape
    normalised_targets = sorted({
        max(1, min(int(target), point_count, palette_size))
        for target in target_colour_counts
        if point_count > 0 and palette_size > 0
    })
    if not normalised_targets:
        return {}

    greedy_path = _greedy_palette_path_numpy(
        context.distance_matrix,
        context.weights,
        max(normalised_targets),
    )
    subsets: Dict[int, List[int]] = {}
    for target in normalised_targets:
        if target >= palette_size:
            subsets[target] = list(range(palette_size))
        else:
            subsets[target] = _refine_palette_subset_numpy(
                context.distance_matrix,
                context.weights,
                greedy_path[:target],
            )
    return subsets


def _materialise_numpy_quantisation(
    context: QuantisationContext,
    palette_indices_for_points: Any,
) -> Tuple[List[List[str]], Dict[str, int]]:
    """Expand unique-colour assignments back into the two-dimensional chart."""
    if np is None:
        raise RuntimeError("NumPy is not available")

    palette_indices_for_points = np.asarray(palette_indices_for_points, dtype=np.int32)
    palette_index_grid = np.full(
        (context.height, context.width),
        -1,
        dtype=np.int32,
    )
    visible_mask = context.pixel_point_indices >= 0
    if palette_indices_for_points.size:
        palette_index_grid[visible_mask] = palette_indices_for_points[
            context.pixel_point_indices[visible_mask]
        ]

    quantised: List[List[str]] = []
    for row in palette_index_grid:
        quantised.append([
            EMPTY_KEY if int(idx) < 0 else context.palette_keys[int(idx)]
            for idx in row
        ])

    count_values = np.bincount(
        palette_indices_for_points,
        weights=context.weights,
        minlength=len(context.palette_keys),
    ) if palette_indices_for_points.size else np.zeros(len(context.palette_keys), dtype=np.int64)
    counts = {
        key: int(round(count_values[idx]))
        for idx, key in enumerate(context.palette_keys)
    }
    return quantised, counts


def _quantise_numpy_subset(
    context: QuantisationContext,
    selected_indices: Sequence[int],
) -> Tuple[List[List[str]], Dict[str, int]]:
    """Map all unique source colours to the nearest colour in a selected subset."""
    if np is None:
        raise RuntimeError("NumPy is not available")
    if context.distance_matrix.shape[0] == 0:
        return _materialise_numpy_quantisation(
            context,
            np.empty(0, dtype=np.int32),
        )

    selected = np.asarray(selected_indices, dtype=np.int32)
    nearest_positions = np.argmin(context.distance_matrix[:, selected], axis=1)
    assignments = selected[nearest_positions]
    return _materialise_numpy_quantisation(context, assignments)



def _weighted_lab_points(image: Image.Image) -> List[Tuple[Tuple[int, int, int], Tuple[float, float, float], int]]:
    """Return unique sampled RGB colours with Lab values and occurrence counts."""
    rgb_image = image.convert('RGBA') if 'A' in image.getbands() else image.convert('RGB')
    colour_counts: Dict[Tuple[int, int, int], int] = {}
    width, height = rgb_image.size
    for y in range(height):
        for x in range(width):
            pixel = rgb_image.getpixel((x, y))
            if len(pixel) == 4 and pixel[3] == 0:
                continue
            rgb = pixel[:3]
            colour_counts[rgb] = colour_counts.get(rgb, 0) + 1

    weighted_points: List[Tuple[Tuple[int, int, int], Tuple[float, float, float], int]] = []
    for rgb, count in colour_counts.items():
        weighted_points.append((rgb, rgb_to_lab(rgb), count))
    return weighted_points


def _build_distance_matrix(
    weighted_points: List[Tuple[Tuple[int, int, int], Tuple[float, float, float], int]],
    palette_keys: List[str],
    palette_lab: Dict[str, Tuple[float, float, float]],
) -> List[List[float]]:
    """Precompute Lab distances from every weighted point to every palette colour."""
    matrix: List[List[float]] = []
    for _, point_lab, _ in weighted_points:
        row = [lab_distance(point_lab, palette_lab[key]) for key in palette_keys]
        matrix.append(row)
    return matrix


def _subset_cost_from_indices(
    distance_matrix: List[List[float]],
    weights: List[int],
    selected_indices: List[int],
) -> float:
    """Return weighted reconstruction cost for a selected palette subset."""
    if not selected_indices:
        return float('inf')

    total_cost = 0.0
    for row, weight in zip(distance_matrix, weights):
        best_dist = min(row[idx] for idx in selected_indices)
        total_cost += weight * best_dist
    return total_cost


def _select_palette_subset(
    distance_matrix: List[List[float]],
    weights: List[int],
    palette_keys: List[str],
    target_colour_count: int,
) -> List[str]:
    """Select a near-optimal fixed-size palette subset with greedy + swap refinement."""
    palette_size = len(palette_keys)
    point_count = len(distance_matrix)
    if point_count == 0 or palette_size == 0:
        return []

    target_colour_count = max(1, min(target_colour_count, palette_size, point_count))
    if target_colour_count >= palette_size:
        return palette_keys[:]

    selected_indices: List[int] = []
    current_best = [float('inf')] * point_count
    remaining = set(range(palette_size))

    # Greedy forward selection using the precomputed matrix.
    for _ in range(target_colour_count):
        best_idx = None
        best_score = float('inf')
        best_updated: List[float] | None = None

        for candidate_idx in list(remaining):
            updated: List[float] = []
            score = 0.0
            for point_idx, row in enumerate(distance_matrix):
                new_best = min(current_best[point_idx], row[candidate_idx])
                updated.append(new_best)
                score += weights[point_idx] * new_best
            if score < best_score:
                best_score = score
                best_idx = candidate_idx
                best_updated = updated

        if best_idx is None or best_updated is None:
            break
        selected_indices.append(best_idx)
        remaining.remove(best_idx)
        current_best = best_updated

    # Deterministic local swap refinement on the already selected palette subset.
    if selected_indices:
        standalone_rank = sorted(
            remaining,
            key=lambda idx: _subset_cost_from_indices(distance_matrix, weights, [idx]),
        )
        candidate_pool = standalone_rank[: min(12, len(standalone_rank))]
        current_cost = _subset_cost_from_indices(distance_matrix, weights, selected_indices)

        improved = True
        passes = 0
        while improved and passes < 3:
            improved = False
            passes += 1
            for sel_pos, _selected_idx in enumerate(selected_indices[:]):
                for candidate_idx in candidate_pool:
                    if candidate_idx in selected_indices:
                        continue
                    trial = selected_indices[:]
                    trial[sel_pos] = candidate_idx
                    trial_cost = _subset_cost_from_indices(distance_matrix, weights, trial)
                    if trial_cost + 1e-9 < current_cost:
                        selected_indices = trial
                        current_cost = trial_cost
                        improved = True
                        break
                if improved:
                    break

    return [palette_keys[idx] for idx in selected_indices]


def quantise_palette_optimised(
    image: Image.Image,
    palette: PaletteType,
    palette_order: List[str],
    target_colour_count: int,
) -> Tuple[List[List[str]], Dict[str, int]]:
    """Quantise the image using a fixed-size globally optimised palette subset."""
    width, height = image.size
    rgb_image = image.convert('RGBA') if 'A' in image.getbands() else image.convert('RGB')
    valid_keys = [k for k in palette_order if palette[k] is not None]
    palette_lab = {key: rgb_to_lab(palette[key]) for key in valid_keys}

    weighted_points = _weighted_lab_points(rgb_image)
    weights = [count for _, _, count in weighted_points]
    distance_matrix = _build_distance_matrix(weighted_points, valid_keys, palette_lab)
    selected_keys = _select_palette_subset(distance_matrix, weights, valid_keys, target_colour_count)
    if not selected_keys:
        selected_keys = valid_keys[:1]

    quantised: List[List[str]] = [["" for _ in range(width)] for _ in range(height)]
    counts: Dict[str, int] = {k: 0 for k in valid_keys}
    for y in range(height):
        for x in range(width):
            pixel = rgb_image.getpixel((x, y))
            if len(pixel) == 4 and pixel[3] == 0:
                quantised[y][x] = EMPTY_KEY
                continue

            rgb = pixel[:3]
            point_lab = rgb_to_lab(rgb)
            best_key = min(selected_keys, key=lambda key: lab_distance(point_lab, palette_lab[key]))
            quantised[y][x] = best_key
            counts[best_key] += 1

    return quantised, counts


def choose_text_colour(rgb: Tuple[int, int, int]) -> Tuple[int, int, int]:
    """Return black or white depending on the perceived brightness of ``rgb``.

    A simple luma formula (ITU-R BT.601) is used to estimate brightness:

    brightness = 0.299⋅R + 0.587⋅G + 0.114⋅B

    Colours above a threshold (186) are deemed light and get black
    text; darker colours get white text.
    """
    r, g, b = rgb
    brightness = 0.299 * r + 0.587 * g + 0.114 * b
    return (0, 0, 0) if brightness > 186 else (255, 255, 255)


def quantise_full(
    image: Image.Image,
    palette: PaletteType,
    palette_order: List[str],
) -> Tuple[List[List[str]], Dict[str, int]]:
    """Quantise the image to the colour-large palette mode.

    The input image is expected to be already resized to the target
    dimensions. Each non-transparent pixel is matched to the nearest
    palette entry (excluding ``None`` entries) using squared Euclidean
    distance in CIE Lab space. The result is a 2-D list of palette
    keys and a histogram of counts per palette key.
    """
    width, height = image.size
    pixels = image.load()
    valid_items = [(k, palette[k]) for k in palette_order if palette[k] is not None]
    palette_lab = {name: rgb_to_lab(col) for name, col in valid_items}
    quantised: List[List[str]] = [["" for _ in range(width)] for _ in range(height)]
    counts: Dict[str, int] = {k: 0 for k in palette_order if palette[k] is not None}
    for y in range(height):
        for x in range(width):
            pixel = pixels[x, y]
            if len(pixel) == 4 and pixel[3] == 0:
                quantised[y][x] = EMPTY_KEY
                continue

            rgb_pixel = pixel[:3]
            point_lab = rgb_to_lab(rgb_pixel)
            best_key = None
            best_dist = float('inf')
            for name, _col in valid_items:
                dist = lab_distance(point_lab, palette_lab[name])
                if dist < best_dist:
                    best_dist = dist
                    best_key = name
            quantised[y][x] = best_key  # type: ignore
            counts[best_key] += 1  # type: ignore
    return quantised, counts


def quantise_bw(
    image: Image.Image,
    palette: PaletteType,
) -> Tuple[List[List[str]], Dict[str, int]]:
    """Quantise the image to eight greyscale palette colours.

    The input image is first converted to greyscale. Each pixel is
    matched to the nearest of eight greyscale palette values using the
    absolute difference in brightness. The palette entries used are
    H2, H10, H11, H3, H4, H5, H6 and H7. A 2-D list of palette keys and
    a histogram of counts per key is returned.
    """
    grey_keys = ["H2", "H10", "H11", "H3", "H4", "H5", "H6", "H7"]
    greys = [palette[k] for k in grey_keys]
    source = image.convert('RGBA') if 'A' in image.getbands() else image.convert('RGB')
    width, height = source.size
    pixels = source.load()
    quantised: List[List[str]] = [["" for _ in range(width)] for _ in range(height)]
    counts: Dict[str, int] = {k: 0 for k in grey_keys}
    palette_brightness = [(k, col[0]) for k, col in zip(grey_keys, greys)]
    for y in range(height):
        for x in range(width):
            pixel = pixels[x, y]
            if len(pixel) == 4 and pixel[3] == 0:
                quantised[y][x] = EMPTY_KEY
                continue

            r, g, b = pixel[:3]
            val = round(0.299 * r + 0.587 * g + 0.114 * b)
            best_key = None
            best_diff = float('inf')
            for key, pv in palette_brightness:
                diff = abs(val - pv)
                if diff < best_diff:
                    best_diff = diff
                    best_key = key
            quantised[y][x] = best_key  # type: ignore
            counts[best_key] += 1  # type: ignore
    return quantised, counts


def resize_image_no_crop(img: Image.Image, width: int, height: int) -> Image.Image:
    """Resize the image to ``width×height`` without cropping.

    The aspect ratio is intentionally not preserved here because the
    target chart dimensions are authoritative once they have been
    resolved.
    """
    return img.resize((width, height), Image.BILINEAR)


def resize_transparent_subject_to_fit(img: Image.Image, width: int, height: int) -> Image.Image:
    """Fit an RGBA subject inside the target grid without distorting it.

    The subject is scaled as large as possible while preserving its aspect
    ratio, then centred on a transparent ``width×height`` canvas. This is
    used after transparent outer margins have been trimmed.
    """
    source_width, source_height = img.size
    scale = min(width / source_width, height / source_height)
    fitted_width = max(1, min(width, round(source_width * scale)))
    fitted_height = max(1, min(height, round(source_height * scale)))
    resized = img.resize((fitted_width, fitted_height), Image.BILINEAR)
    canvas = Image.new('RGBA', (width, height), (255, 255, 255, 0))
    offset = ((width - fitted_width) // 2, (height - fitted_height) // 2)
    canvas.alpha_composite(resized, dest=offset)
    return canvas


def _resolve_dimension(value: str | int, axis_name: str) -> str | int:
    """Normalise one dimension argument to a positive int or the string 'auto'."""
    if isinstance(value, int):
        if value <= 0:
            raise ValueError(f"{axis_name} must be a positive integer or 'auto'")
        return value

    text = str(value).strip().lower()
    if text == 'auto':
        return 'auto'

    try:
        parsed = int(text)
    except ValueError as exc:
        raise ValueError(f"{axis_name} must be a positive integer or 'auto'") from exc

    if parsed <= 0:
        raise ValueError(f"{axis_name} must be a positive integer or 'auto'")
    return parsed


def resolve_output_dimensions(
    source_width: int,
    source_height: int,
    width_px: str | int,
    height_px: str | int,
) -> Tuple[int, int]:
    """Resolve width/height when one side may be 'auto'."""
    resolved_width = _resolve_dimension(width_px, 'width')
    resolved_height = _resolve_dimension(height_px, 'height')

    if resolved_width == 'auto' and resolved_height == 'auto':
        raise ValueError("width and height cannot both be 'auto'")

    if resolved_width == 'auto':
        height_val = resolved_height
        width_val = max(1, round(source_width * height_val / source_height))
        return width_val, height_val

    if resolved_height == 'auto':
        width_val = resolved_width
        height_val = max(1, round(source_height * width_val / source_width))
        return width_val, height_val

    return resolved_width, resolved_height


def crop_to_visible_bounds(
    image: Image.Image,
    alpha_threshold: int = DEFAULT_ALPHA_CROP_THRESHOLD,
) -> Image.Image:
    """Crop transparent outer margins to the visible subject bounds.

    Pixels with alpha values at or below ``alpha_threshold`` are ignored
    only while calculating the crop box. This prevents isolated, visually
    imperceptible alpha-noise pixels from keeping a large transparent
    margin. Pixel data inside the resulting crop is otherwise unchanged,
    so antialiased edges and internal transparent holes are preserved.
    """
    if 'A' not in image.getbands():
        return image
    if not 0 <= alpha_threshold <= 254:
        raise ValueError("alpha_threshold must be between 0 and 254")

    alpha = image.getchannel('A')
    bbox = alpha.point(lambda a: 255 if a > alpha_threshold else 0).getbbox()
    if bbox is None:
        return image
    return image.crop(bbox)


def build_default_output_path(
    input_path: str,
    width_px: int,
    height_px: int,
    quant_mode: str,
    pure: bool = False,
    output_dir: str | Path | None = None,
) -> str:
    """Build an output path and create its directory when necessary."""
    source = Path(input_path)
    target_dir = Path(output_dir).expanduser() if output_dir is not None else source.parent
    target_dir.mkdir(parents=True, exist_ok=True)
    suffix = "_pure" if pure else ""
    filename = f"{source.stem}_{width_px}x{height_px}_{quant_mode.upper()}{suffix}.png"
    return str(target_dir / filename)


def parse_mode_list(values: Sequence[str]) -> List[str]:
    """Parse one or more mode arguments into a de-duplicated ordered list."""
    parsed_modes: List[str] = []
    seen = set()

    for raw_value in values:
        for part in raw_value.split(','):
            mode = part.strip().lower()
            if not mode:
                continue
            if mode not in VALID_MODES:
                raise argparse.ArgumentTypeError(
                    f"unsupported mode: {mode}. Valid modes are: {', '.join(VALID_MODES)}"
                )
            if mode not in seen:
                parsed_modes.append(mode)
                seen.add(mode)

    if not parsed_modes:
        raise argparse.ArgumentTypeError("at least one mode must be provided")
    return parsed_modes


def save_pure_pixel_art(
    quantised: List[List[str]],
    palette: PaletteType,
    output_path: str,
    cell_size: int = 10,
) -> None:
    """Save a pure pixel-art image without grid lines, labels or coordinates.

    Transparent cells are preserved as transparent pixels in the pure
    output so internal holes remain genuinely transparent.
    """
    height = len(quantised)
    width = len(quantised[0]) if height else 0
    image = Image.new('RGBA', (width * cell_size, height * cell_size), (255, 255, 255, 0))
    draw = ImageDraw.Draw(image)

    for y in range(height):
        for x in range(width):
            key = quantised[y][x]
            rgba = (255, 255, 255, 0) if key == EMPTY_KEY else (*palette[key], 255)
            x0 = x * cell_size
            y0 = y * cell_size
            x1 = x0 + cell_size
            y1 = y0 + cell_size
            draw.rectangle([x0, y0, x1, y1], fill=rgba)

    image.save(output_path)


@dataclass(frozen=True)
class ChartLayoutSpec:
    width: int
    height: int
    cell_size: int = 50
    thin_line: int = 2
    thick_line: int = 6
    page_padding: int = 100
    def canvas_dimensions(self) -> Tuple[int, int]:
        """Return the base chart canvas size before outer margins and legend."""
        total_cols = self.width + 2
        total_rows = self.height + 2
        return (total_cols * self.cell_size, total_rows * self.cell_size)


def _text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> Tuple[int, int]:
    """Return width and height of the text rendered with the given font."""
    try:
        bbox = draw.textbbox((0, 0), text, font=font)
        width = bbox[2] - bbox[0]
        height = bbox[3] - bbox[1]
        return width, height
    except Exception:
        try:
            return draw.textsize(text, font=font)
        except Exception:
            return font.getsize(text)


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    """Load a scalable font reliably across common macOS/Linux setups."""
    candidates = []
    if bold:
        candidates.extend([
            "C:/Windows/Fonts/arialbd.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/Library/Fonts/Arial Bold.ttf",
            "/System/Library/Fonts/Supplemental/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ])
    else:
        candidates.extend([
            "C:/Windows/Fonts/arial.ttf",
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/Library/Fonts/Arial.ttf",
            "/System/Library/Fonts/Supplemental/Helvetica.ttc",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ])

    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue

    try:
        fallback_name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
        return ImageFont.truetype(fallback_name, size)
    except Exception:
        return ImageFont.load_default()


def draw_chart(
    quantised: List[List[str]],
    counts: Dict[str, int],
    palette: PaletteType,
    palette_order: List[str],
    grid_spec: ChartLayoutSpec,
    output_path: str,
    quant_mode: str,
) -> None:
    """Render the chart-style grid and legend to an image file.

    Fully transparent source pixels are rendered here as blank white
    cells without palette labels. The pure-output rendering path is
    handled separately by ``save_pure_pixel_art``.
    """
    base_canvas_w, base_canvas_h = grid_spec.canvas_dimensions()
    padding = grid_spec.page_padding
    top_padding = padding
    left_padding = padding
    right_padding = padding
    bottom_padding = padding
    grid_bottom_gap = 100
    canvas_w = base_canvas_w + left_padding + right_padding
    canvas_h = base_canvas_h + top_padding

    used_colours = [k for k in palette_order if counts.get(k, 0) > 0]

    pixel_cell = grid_spec.cell_size
    legend_cell = 80
    legend_count_gap = 8
    legend_box_height = legend_cell + legend_count_gap + 32
    legend_gap_x = 25
    legend_gap_y = 20
    legend_top_gap = grid_bottom_gap
    legend_bottom_gap = bottom_padding + 100
    legend_available_w = max(legend_cell, canvas_w - left_padding - right_padding)
    max_boxes_per_row = max(1, legend_available_w // (legend_cell + legend_gap_x))
    legend_rows = math.ceil(len(used_colours) / max_boxes_per_row) if used_colours else 1
    legend_height = legend_top_gap + legend_rows * legend_box_height + (legend_rows - 1) * legend_gap_y + legend_bottom_gap
    total_height = canvas_h + legend_height

    img = Image.new('RGB', (canvas_w, total_height), (255, 255, 255))
    draw = ImageDraw.Draw(img)

    cell = grid_spec.cell_size

    font_cell = _load_font(max(12, cell // 3), bold=True)
    font_coord = _load_font(max(12, cell // 3), bold=True)
    font_legend_key = _load_font(max(12, legend_cell // 3), bold=True)
    font_legend_count = _load_font(max(12, legend_cell // 4), bold=False)
    font_signature = _load_font(30, bold=False)

    width = grid_spec.width
    height = grid_spec.height
    grid_x0 = left_padding
    grid_y0 = top_padding
    grid_x1 = grid_x0 + base_canvas_w
    grid_y1 = grid_y0 + base_canvas_h

    for y in range(height + 2):
        for x in range(width + 2):
            x0 = grid_x0 + x * cell
            y0 = grid_y0 + y * cell
            x1 = x0 + cell
            y1 = y0 + cell
            if 1 <= x <= width and 1 <= y <= height:
                key = quantised[y - 1][x - 1]
                if key == EMPTY_KEY:
                    draw.rectangle([x0, y0, x1, y1], fill=(255, 255, 255))
                else:
                    rgb = palette[key]
                    draw.rectangle([x0, y0, x1, y1], fill=rgb)
                    text_colour = choose_text_colour(rgb)
                    text = key
                    tw, th = _text_size(draw, text, font_cell)
                    tx = x0 + (cell - tw) / 2
                    ty = y0 + (cell - th) / 2
                    draw.text((tx, ty), text, fill=text_colour, font=font_cell)
            else:
                draw.rectangle([x0, y0, x1, y1], fill=(255, 255, 255))
                coord = ""
                if x == 0 and 1 <= y <= height:
                    coord = str(y)
                elif x == width + 1 and 1 <= y <= height:
                    coord = str(y)
                elif y == 0 and 1 <= x <= width:
                    coord = str(x)
                elif y == height + 1 and 1 <= x <= width:
                    coord = str(x)
                if coord:
                    tw, th = _text_size(draw, coord, font_coord)
                    tx = x0 + (cell - tw) / 2
                    ty = y0 + (cell - th) / 2
                    draw.text((tx, ty), coord, fill=(0, 0, 0), font=font_coord)

    total_cols = width + 2
    total_rows = height + 2
    for j in range(total_cols + 1):
        if j == 0 or j == total_cols:
            lw = grid_spec.thick_line
        elif j == 1 or (j - 1) % 5 == 0 or j == total_cols - 1:
            lw = grid_spec.thick_line
        else:
            lw = grid_spec.thin_line
        x = grid_x0 + j * cell
        draw.line([(x, grid_y0), (x, grid_y1)], fill=(0, 0, 0), width=lw)

    for i in range(total_rows + 1):
        if i == 0 or i == total_rows:
            lw = grid_spec.thick_line
        elif i == 1 or (i - 1) % 5 == 0 or i == total_rows - 1:
            lw = grid_spec.thick_line
        else:
            lw = grid_spec.thin_line
        y = grid_y0 + i * cell
        draw.line([(grid_x0, y), (grid_x1, y)], fill=(0, 0, 0), width=lw)

    legend_y = canvas_h + legend_top_gap
    legend_x_start = left_padding
    current_col = 0
    for key in used_colours:
        if current_col >= max_boxes_per_row:
            current_col = 0
            legend_y += legend_box_height + legend_gap_y
        lx = legend_x_start + current_col * (legend_cell + legend_gap_x)
        ly = legend_y
        rect = [lx, ly, lx + legend_cell, ly + legend_cell]
        radius = int(legend_cell * 0.2)
        try:
            draw.rounded_rectangle(
                rect,
                radius=radius,
                fill=palette[key],
                outline=(0, 0, 0),
                width=4,
            )
        except Exception:
            draw.rectangle(rect, fill=palette[key], outline=(0, 0, 0), width=4)

        tw, th = _text_size(draw, key, font_legend_key)
        tx = lx + (legend_cell - tw) / 2
        ty = ly + (legend_cell - th) / 2
        draw.text((tx, ty), key, fill=choose_text_colour(palette[key]), font=font_legend_key)

        cnt = counts.get(key, 0)
        cnt_text = str(cnt)
        tw2, th2 = _text_size(draw, cnt_text, font_legend_count)
        tx2 = lx + (legend_cell - tw2) / 2
        ty2 = ly + legend_cell + legend_count_gap
        draw.text((tx2, ty2), cnt_text, fill=(0, 0, 0), font=font_legend_count)
        current_col += 1

    signature_text = "Crafted by Steeefanie"
    signature_color = (180, 180, 180)
    signature_top = total_height - 100
    tws, ths = _text_size(draw, signature_text, font_signature)
    txs = (canvas_w - tws) / 2
    tys = signature_top + (100 - ths) / 2 - 50
    draw.text((txs, tys), signature_text, fill=signature_color, font=font_signature)

    img.save(output_path)



def _prepare_resized_source(
    input_path: str,
    width_px: str | int,
    height_px: str | int,
    alpha_crop_threshold: int,
) -> Tuple[Path, Image.Image, int, int]:
    """Load, crop and resize the source image exactly once."""
    if not 0 <= alpha_crop_threshold <= 254:
        raise ValueError("alpha_crop_threshold must be between 0 and 254")

    source_path = Path(input_path).expanduser()
    if not source_path.is_file():
        raise FileNotFoundError(f"Input image not found: {source_path}")

    with Image.open(source_path) as opened_image:
        source_has_transparency = (
            'A' in opened_image.getbands()
            or 'transparency' in opened_image.info
        )
        if source_has_transparency:
            source_image = crop_to_visible_bounds(
                opened_image.convert('RGBA'),
                alpha_threshold=alpha_crop_threshold,
            )
        else:
            source_image = opened_image.convert('RGB')

    source_width, source_height = source_image.size
    resolved_width, resolved_height = resolve_output_dimensions(
        source_width,
        source_height,
        width_px,
        height_px,
    )

    if source_has_transparency:
        resized = resize_transparent_subject_to_fit(
            source_image,
            resolved_width,
            resolved_height,
        )
    else:
        resized = resize_image_no_crop(
            source_image,
            resolved_width,
            resolved_height,
        )

    return source_path, resized, resolved_width, resolved_height


def generate_pixel_art(
    input_path: str,
    width_px: str | int,
    height_px: str | int,
    quant_mode: str = 'cl',
    pure: bool = False,
    output_dir: str | Path | None = None,
    alpha_crop_threshold: int = DEFAULT_ALPHA_CROP_THRESHOLD,
) -> Tuple[str, str | None]:
    """Generate one chart image and optionally one pure pixel image.

    This single-mode entry point delegates to ``generate_pixel_art_multi``
    so it uses the same shared-analysis implementation.

    :param input_path: path to the input image
    :param width_px: number of pixel columns in the output, or ``'auto'``
    :param height_px: number of pixel rows in the output, or ``'auto'``
    :param quant_mode: one of ``'bw'``, ``'cs'``, ``'cms'``, ``'cm'``, ``'clm'`` or ``'cl'``
    :param pure: when true, also save a pure pixel image without overlays
    :param output_dir: optional directory for generated files
    :param alpha_crop_threshold: alpha values ignored while finding visible bounds
    :return: ``(chart_output_path, pure_output_path_or_none)``
    """
    mode = quant_mode.strip().lower()
    if mode not in VALID_MODES:
        raise ValueError(f"Unknown quantisation mode: {mode}")

    return generate_pixel_art_multi(
        input_path=input_path,
        width_px=width_px,
        height_px=height_px,
        quant_modes=[mode],
        pure=pure,
        output_dir=output_dir,
        alpha_crop_threshold=alpha_crop_threshold,
    )[0]


def generate_pixel_art_multi(
    input_path: str,
    width_px: str | int,
    height_px: str | int,
    quant_modes: Sequence[str],
    pure: bool = False,
    output_dir: str | Path | None = None,
    alpha_crop_threshold: int = DEFAULT_ALPHA_CROP_THRESHOLD,
) -> List[Tuple[str, str | None]]:
    """Generate several modes while sharing image and colour analysis.

    The source image is opened, cropped and resized once. When NumPy is
    available, all colour modes also share one unique-colour table, one
    CIE-Lab distance matrix and one greedy selection path. The existing
    pure-Python quantisers remain available as a compatibility fallback.
    """
    try:
        modes = parse_mode_list(list(quant_modes))
    except argparse.ArgumentTypeError as exc:
        raise ValueError(str(exc)) from exc

    source_path, resized, resolved_width, resolved_height = _prepare_resized_source(
        input_path,
        width_px,
        height_px,
        alpha_crop_threshold,
    )

    palette = load_palette()
    palette_order = [key for key in palette if palette[key] is not None]
    grid_spec = ChartLayoutSpec(width=resolved_width, height=resolved_height)

    colour_modes = [mode for mode in modes if mode != 'bw']
    compressed_modes = [
        mode for mode in colour_modes
        if mode in {'clm', 'cm', 'cms', 'cs'}
    ]

    context: QuantisationContext | None = None
    target_by_mode: Dict[str, int] = {}
    subset_by_target: Dict[int, List[int]] = {}
    fallback_cl_counts: Dict[str, int] | None = None

    if colour_modes and np is not None:
        context = _prepare_quantisation_context(
            resized,
            palette,
            palette_order,
        )
        k_cl = (
            len(set(context.cl_palette_indices.tolist()))
            if context.cl_palette_indices.size
            else 0
        )
        if compressed_modes:
            raw_targets = _mode_target_colour_counts(
                resolved_width * resolved_height,
                k_cl,
            )
            point_count, palette_size = context.distance_matrix.shape
            for mode in compressed_modes:
                if point_count == 0 or palette_size == 0:
                    target_by_mode[mode] = 0
                else:
                    target_by_mode[mode] = max(
                        1,
                        min(raw_targets[mode], point_count, palette_size),
                    )
            subset_by_target = _select_palette_subsets_numpy(
                context,
                list(target_by_mode.values()),
            )

    elif compressed_modes:
        # NumPy is optional. Even on the fallback path, compute CL once
        # instead of repeating it independently for every compressed mode.
        _, fallback_cl_counts = quantise_full(
            resized,
            palette,
            palette_order,
        )
        k_cl = sum(1 for value in fallback_cl_counts.values() if value > 0)
        target_by_mode = _mode_target_colour_counts(
            resolved_width * resolved_height,
            k_cl,
        )

    results: List[Tuple[str, str | None]] = []
    cached_cl_result: Tuple[List[List[str]], Dict[str, int]] | None = None

    for mode in modes:
        if mode == 'bw':
            quantised, counts = quantise_bw(resized, palette)
            counts = {key: counts.get(key, 0) for key in palette_order}

        elif context is not None:
            if mode == 'cl':
                if cached_cl_result is None:
                    cached_cl_result = _materialise_numpy_quantisation(
                        context,
                        context.cl_palette_indices,
                    )
                quantised, counts = cached_cl_result
            else:
                target = target_by_mode[mode]
                selected_indices = subset_by_target.get(target, [])
                quantised, counts = _quantise_numpy_subset(
                    context,
                    selected_indices,
                )

        elif mode == 'cl':
            quantised, counts = quantise_full(
                resized,
                palette,
                palette_order,
            )

        else:
            quantised, counts = quantise_palette_optimised(
                resized,
                palette,
                palette_order,
                target_by_mode[mode],
            )

        output_path = build_default_output_path(
            str(source_path),
            resolved_width,
            resolved_height,
            mode,
            pure=False,
            output_dir=output_dir,
        )
        draw_chart(
            quantised,
            counts,
            palette,
            palette_order,
            grid_spec,
            output_path,
            mode,
        )

        pure_output_path: str | None = None
        if pure:
            pure_output_path = build_default_output_path(
                str(source_path),
                resolved_width,
                resolved_height,
                mode,
                pure=True,
                output_dir=output_dir,
            )
            save_pure_pixel_art(
                quantised,
                palette,
                pure_output_path,
                cell_size=10,
            )

        results.append((output_path, pure_output_path))

    return results


def build_parser() -> argparse.ArgumentParser:
    """Create the command-line parser."""
    parser = argparse.ArgumentParser(
        description="Generate a printable fuse-bead pattern from an image.",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    parser.add_argument('--input', required=True, type=Path, help='Path to the input image')
    parser.add_argument('--width', required=True, help="Number of pattern columns, or 'auto'")
    parser.add_argument('--height', required=True, help="Number of pattern rows, or 'auto'")
    parser.add_argument(
        '--mode',
        nargs='+',
        default=['cl'],
        metavar='MODE',
        help='One or more modes: bw, cs, cms, cm, clm, cl; comma-separated values are also accepted.',
    )
    parser.add_argument(
        '--pure',
        action='store_true',
        help='Also export a transparent pixel-only preview without chart overlays.',
    )
    parser.add_argument('--output-dir', type=Path, help='Directory for generated files; defaults to the input directory.')
    parser.add_argument(
        '--alpha-crop-threshold',
        type=int,
        default=DEFAULT_ALPHA_CROP_THRESHOLD,
        metavar='0-254',
        help='Ignore alpha values at or below this threshold when trimming transparent margins.',
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command-line interface and return a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        modes = parse_mode_list(args.mode)
    except argparse.ArgumentTypeError as exc:
        parser.error(str(exc))

    try:
        results = generate_pixel_art_multi(
            str(args.input),
            args.width,
            args.height,
            modes,
            pure=args.pure,
            output_dir=args.output_dir,
            alpha_crop_threshold=args.alpha_crop_threshold,
        )
    except (OSError, ValueError) as exc:
        parser.error(str(exc))

    for mode, (chart_output, pure_output) in zip(modes, results):
        print(f"[{mode.upper()}] Chart output: {Path(chart_output).resolve()}")
        if pure_output:
            print(f"[{mode.upper()}] Pure output: {Path(pure_output).resolve()}")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
