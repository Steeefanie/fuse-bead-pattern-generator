# 拼豆图纸生成器

[English](README.md) | 简体中文

`fuse_bead_pattern_generator.py` 可以把普通图片转换为能够逐格照着摆放的拼豆图纸。完整图纸包含：

- 四周坐标；
- 每个有效网格的拼豆色号；
- 每五格一条的粗辅助线；
- 颜色图例和拼豆数量统计；
- 可选的透明背景纯像素预览。

脚本提供 `CL`、`CLM`、`CM`、`CMS`、`CS` 五档彩色模式，颜色种类和备料工作量依次减少；`BW` 最多使用八种中性色，用于制作难度更低的黑白图纸。颜色匹配使用 CIELAB 距离，减色模式通过 NumPy 加速选择和优化具有代表性的色卡子集。

## 安装与使用

运行环境：

- Python 3.10 或更高版本；
- Pillow 10–12；
- NumPy 2.x。

```bash
git clone https://github.com/Steeefanie/fuse-bead-pattern-generator.git
cd fuse-bead-pattern-generator
python -m venv .venv
```

激活虚拟环境并安装依赖：

```bash
# Windows
.venv\Scripts\activate

# macOS / Linux
source .venv/bin/activate

python -m pip install -r requirements.txt
```

固定高度、按原图有效区域比例自动计算宽度，一次生成六种模式：

```bash
python fuse_bead_pattern_generator.py --input input.png \
  --width auto \
  --height 50 \
  --mode cl clm cm cms cs bw \
  --output-dir output
```

只生成不带坐标、网格、色号和图例的纯像素预览：

```bash
python fuse_bead_pattern_generator.py --input input.png \
  --width auto \
  --height 50 \
  --mode cm \
  --pure \
  --output-dir output
```

对于带透明通道的图片，脚本会先裁掉外围透明区域再缩放。默认裁切阈值会把 Alpha 值不高于 1 的像素视为近透明边缘噪点；需要让所有非零 Alpha 像素都参与包围盒计算时，可使用 `--alpha-crop-threshold 0`。

## 效果展示

### People · 200×200

原图为 2000×2000，测试时固定高度 200，自动计算后得到 200×200 网格。

<p><img src="images/people-source.jpg" alt="People 人物照片原图" width="420"></p>

<table>
  <tr><th>CL · 50 色</th><th>CLM · 40 色</th><th>CM · 30 色</th></tr>
  <tr>
    <td><a href="images/benchmarks/people-source_200x200_CL.png"><img src="images/benchmarks/people-source_200x200_CL_pure.png" alt="People CL 预览"></a></td>
    <td><a href="images/benchmarks/people-source_200x200_CLM.png"><img src="images/benchmarks/people-source_200x200_CLM_pure.png" alt="People CLM 预览"></a></td>
    <td><a href="images/benchmarks/people-source_200x200_CM.png"><img src="images/benchmarks/people-source_200x200_CM_pure.png" alt="People CM 预览"></a></td>
  </tr>
  <tr><th>CMS · 20 色</th><th>CS · 11 色</th><th>BW</th></tr>
  <tr>
    <td><a href="images/benchmarks/people-source_200x200_CMS.png"><img src="images/benchmarks/people-source_200x200_CMS_pure.png" alt="People CMS 预览"></a></td>
    <td><a href="images/benchmarks/people-source_200x200_CS.png"><img src="images/benchmarks/people-source_200x200_CS_pure.png" alt="People CS 预览"></a></td>
    <td><a href="images/benchmarks/people-source_200x200_BW.png"><img src="images/benchmarks/people-source_200x200_BW_pure.png" alt="People BW 预览"></a></td>
  </tr>
</table>

### Rabbit · 32×50

原图为 1024×1024，外围带透明区域。裁切透明外围后固定高度 50，按主体比例得到 32×50 网格，不会把兔子横向拉伸成正方形。

<p><img src="images/rabbit-source.png" alt="Rabbit 兔子插画原图" width="320"></p>

<table>
  <tr><th>CL · 36 色</th><th>CLM · 29 色</th><th>CM · 22 色</th></tr>
  <tr>
    <td><a href="images/benchmarks/rabbit-source_32x50_CL.png"><img src="images/benchmarks/rabbit-source_32x50_CL_pure.png" alt="Rabbit CL 预览"></a></td>
    <td><a href="images/benchmarks/rabbit-source_32x50_CLM.png"><img src="images/benchmarks/rabbit-source_32x50_CLM_pure.png" alt="Rabbit CLM 预览"></a></td>
    <td><a href="images/benchmarks/rabbit-source_32x50_CM.png"><img src="images/benchmarks/rabbit-source_32x50_CM_pure.png" alt="Rabbit CM 预览"></a></td>
  </tr>
  <tr><th>CMS · 15 色</th><th>CS · 8 色</th><th>BW</th></tr>
  <tr>
    <td><a href="images/benchmarks/rabbit-source_32x50_CMS.png"><img src="images/benchmarks/rabbit-source_32x50_CMS_pure.png" alt="Rabbit CMS 预览"></a></td>
    <td><a href="images/benchmarks/rabbit-source_32x50_CS.png"><img src="images/benchmarks/rabbit-source_32x50_CS_pure.png" alt="Rabbit CS 预览"></a></td>
    <td><a href="images/benchmarks/rabbit-source_32x50_BW.png"><img src="images/benchmarks/rabbit-source_32x50_BW_pure.png" alt="Rabbit BW 预览"></a></td>
  </tr>
</table>

点击预览图可以打开带坐标、逐格色号和图例的完整图纸。

## 性能

测试环境为 Windows 11、Python 3.12.13、Pillow 12.3.0、NumPy 2.5.1 和 16 逻辑核心 AMD64 处理器。每个量化模式预热一次后运行三次，表中取中位数。单模式耗时不包含文件读取、透明区裁切、缩放、图纸绘制和 PNG 写入；六模式完整输出包含六张完整图纸和六张纯像素预览。

| 图片 | CL | CLM | CM | CMS | CS | BW | 六模式完整输出 |
|---|---:|---:|---:|---:|---:|---:|---:|
| People 200×200 | 0.082 s | 0.541 s | 0.416 s | 0.309 s | 0.219 s | 0.022 s | 13.558 s |
| Rabbit 32×50 | 0.004 s | 0.009 s | 0.008 s | 0.006 s | 0.005 s | 0.001 s | 0.590 s |

彩色模式的颜色数量、相对 CL 的保留率和平均 CIE76 色差如下：

| 图片 | 指标 | CL | CLM | CM | CMS | CS |
|---|---|---:|---:|---:|---:|---:|
| People | 颜色数 | 50 | 40 | 30 | 20 | 11 |
| People | 相对 CL 保留率 | 100% | 80.0% | 60.0% | 40.0% | 22.0% |
| People | 平均 CIE76 | 9.05 | 9.05 | 9.06 | 9.22 | 9.73 |
| Rabbit | 颜色数 | 36 | 29 | 22 | 15 | 8 |
| Rabbit | 相对 CL 保留率 | 100% | 80.6% | 61.1% | 41.7% | 22.2% |
| Rabbit | 平均 CIE76 | 3.40 | 3.41 | 3.45 | 3.76 | 5.08 |

运行完整复测：

```bash
python benchmark.py
```

测试结果会写入 `benchmark-results.json`，生成的完整图纸和纯像素预览位于 `images/benchmarks/`。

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

## 仓库结构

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

内置色卡的固定 RGB 值采用网络数据，和一些拼豆品牌或批次可能有细微差异。
