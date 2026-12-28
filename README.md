# Fuse-bead Pattern Generator

English | [简体中文](README-CN.md)

`fuse_bead_pattern_generator.py` converts an image into a fuse-bead chart that can be followed cell by cell. A full chart contains:

- coordinates on all four edges;
- a palette code in every occupied cell;
- heavier guides every five cells;
- a colour legend and bead counts;
- optional transparent pixel-only previews.

The script supports five colour modes, `CL`, `CLM`, `CM`, `CMS`, and `CS`, which progressively reduce the number of colours and the preparation workload. `BW` uses no more than eight neutral colours for a simpler monochrome build. Colour matching uses CIELAB distance; reduced modes select and refine a representative palette subset with NumPy acceleration.

## Installation and use

Requirements:

- Python 3.10 or later;
- Pillow 10–12;
- NumPy 2.x.

```bash
git clone https://github.com/Steeefanie/fuse-bead-pattern-generator.git
cd fuse-bead-pattern-generator
python -m venv .venv
```

Activate the environment and install dependencies:

```bash
# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

python -m pip install -r requirements.txt
```

Generate all six modes at a fixed height while calculating the width automatically:

```bash
python fuse_bead_pattern_generator.py --input input.png \
  --width auto \
  --height 50 \
  --mode cl clm cm cms cs bw \
  --output-dir output
```

Generate a pixel-only preview without coordinates, grid lines, codes, or a legend:

```bash
python fuse_bead_pattern_generator.py --input input.png \
  --width auto \
  --height 50 \
  --mode cm \
  --pure \
  --output-dir output
```

For alpha images, the script trims transparent outer margins before resizing. The default crop threshold ignores alpha values up to 1 as near-transparent edge noise. Use `--alpha-crop-threshold 0` when every non-zero alpha value must affect the crop box.

## Results

### People · 200×200

The 2000×2000 source was generated at a fixed height of 200; its calculated width is also 200.

<p><img src="images/people-source.jpg" alt="People source photograph" width="420"></p>

<table>
  <tr><th>CL · 50 colours</th><th>CLM · 40 colours</th><th>CM · 30 colours</th></tr>
  <tr>
    <td><a href="images/benchmarks/people-source_200x200_CL.png"><img src="images/benchmarks/people-source_200x200_CL_pure.png" alt="People CL preview"></a></td>
    <td><a href="images/benchmarks/people-source_200x200_CLM.png"><img src="images/benchmarks/people-source_200x200_CLM_pure.png" alt="People CLM preview"></a></td>
    <td><a href="images/benchmarks/people-source_200x200_CM.png"><img src="images/benchmarks/people-source_200x200_CM_pure.png" alt="People CM preview"></a></td>
  </tr>
  <tr><th>CMS · 20 colours</th><th>CS · 11 colours</th><th>BW</th></tr>
  <tr>
    <td><a href="images/benchmarks/people-source_200x200_CMS.png"><img src="images/benchmarks/people-source_200x200_CMS_pure.png" alt="People CMS preview"></a></td>
    <td><a href="images/benchmarks/people-source_200x200_CS.png"><img src="images/benchmarks/people-source_200x200_CS_pure.png" alt="People CS preview"></a></td>
    <td><a href="images/benchmarks/people-source_200x200_BW.png"><img src="images/benchmarks/people-source_200x200_BW_pure.png" alt="People BW preview"></a></td>
  </tr>
</table>

### Rabbit · 32×50

The 1024×1024 source contains transparent outer space. After alpha trimming, a fixed height of 50 produces a proportional 32×50 grid instead of stretching the subject to a square.

<p><img src="images/rabbit-source.png" alt="Rabbit source illustration" width="320"></p>

<table>
  <tr><th>CL · 36 colours</th><th>CLM · 29 colours</th><th>CM · 22 colours</th></tr>
  <tr>
    <td><a href="images/benchmarks/rabbit-source_32x50_CL.png"><img src="images/benchmarks/rabbit-source_32x50_CL_pure.png" alt="Rabbit CL preview"></a></td>
    <td><a href="images/benchmarks/rabbit-source_32x50_CLM.png"><img src="images/benchmarks/rabbit-source_32x50_CLM_pure.png" alt="Rabbit CLM preview"></a></td>
    <td><a href="images/benchmarks/rabbit-source_32x50_CM.png"><img src="images/benchmarks/rabbit-source_32x50_CM_pure.png" alt="Rabbit CM preview"></a></td>
  </tr>
  <tr><th>CMS · 15 colours</th><th>CS · 8 colours</th><th>BW</th></tr>
  <tr>
    <td><a href="images/benchmarks/rabbit-source_32x50_CMS.png"><img src="images/benchmarks/rabbit-source_32x50_CMS_pure.png" alt="Rabbit CMS preview"></a></td>
    <td><a href="images/benchmarks/rabbit-source_32x50_CS.png"><img src="images/benchmarks/rabbit-source_32x50_CS_pure.png" alt="Rabbit CS preview"></a></td>
    <td><a href="images/benchmarks/rabbit-source_32x50_BW.png"><img src="images/benchmarks/rabbit-source_32x50_BW_pure.png" alt="Rabbit BW preview"></a></td>
  </tr>
</table>

Click a preview to open the full chart with coordinates, colour codes, and its legend.

## Performance

The benchmark was run on Windows 11 with Python 3.12.13, Pillow 12.3.0, NumPy 2.5.1, and a 16-logical-core AMD64 processor. Each quantisation mode was warmed once and measured three times; the table uses the median. Per-mode timings exclude file loading, alpha trimming, resizing, chart drawing, and PNG writing. The end-to-end value includes all six full charts and all six pure previews.

| Image | CL | CLM | CM | CMS | CS | BW | All six, end to end |
|---|---:|---:|---:|---:|---:|---:|---:|
| People 200×200 | 0.082 s | 0.541 s | 0.416 s | 0.309 s | 0.219 s | 0.022 s | 13.558 s |
| Rabbit 32×50 | 0.004 s | 0.009 s | 0.008 s | 0.006 s | 0.005 s | 0.001 s | 0.590 s |

Colour retention and mean CIE76 error:

| Image | Metric | CL | CLM | CM | CMS | CS |
|---|---|---:|---:|---:|---:|---:|
| People | Colours | 50 | 40 | 30 | 20 | 11 |
| People | Retained vs CL | 100% | 80.0% | 60.0% | 40.0% | 22.0% |
| People | Mean CIE76 | 9.05 | 9.05 | 9.06 | 9.22 | 9.73 |
| Rabbit | Colours | 36 | 29 | 22 | 15 | 8 |
| Rabbit | Retained vs CL | 100% | 80.6% | 61.1% | 41.7% | 22.2% |
| Rabbit | Mean CIE76 | 3.40 | 3.41 | 3.45 | 3.76 | 5.08 |

Reproduce the complete benchmark with:

```bash
python benchmark.py
```

Measurements are written to `benchmark-results.json`; generated charts and previews are placed in `images/benchmarks/`.

## Python API

```python
from fuse_bead_pattern_generator import generate_pixel_art_multi

results = generate_pixel_art_multi(
    image_path="input.png",
    width_px="auto",
    height_px=50,
    quant_modes=["cl", "clm", "cm", "cms", "cs", "bw"],
    output_dir="output",
)
```

## Repository layout

```text
fuse-bead-pattern-generator/
├── fuse_bead_pattern_generator.py
├── benchmark.py
├── benchmarks/
│   ├── __init__.py
│   └── run.py
├── benchmark-results.json
├── requirements.txt
├── README.md
├── README-CN.md
├── AGENTS.md
├── .gitignore
└── images/
    ├── people-source.jpg
    ├── rabbit-source.png
    └── benchmarks/
```

The embedded catalogue uses fixed RGB values collected from online data, so some bead brands or production batches may differ slightly.
