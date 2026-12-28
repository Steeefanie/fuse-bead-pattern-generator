# Fuse-bead Pattern Generator

- Keep `fuse_bead_pattern_generator.py` independently importable by file path. The web service loads that file directly. Keep benchmark dependencies out of the generator.
- Smoke test with `python fuse_bead_pattern_generator.py --input images/rabbit-source.png --width auto --height 50 --mode cm --output-dir output`. Inspect the chart before changing rendering.
- Run `python benchmark.py` in a disposable copy for validation. It overwrites the published JSON and examples. Keep implementation in `benchmarks/` and preserve links under `images/benchmarks/` in both READMEs.
- Keep personal inputs in ignored `local/` and generated trials in `output/`. Review images and metadata before publishing.
