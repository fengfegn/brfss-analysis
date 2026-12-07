# 可视化数据交付说明

本目录（`reports/results/direction_a/viz/`）是分析阶段交给可视化同学的**全部数据**，不需要连数据库、不需要看原始数据。

生成命令：`PYTHONPATH=src .venv/bin/python -m brfss_analysis.direction_a.scripts.export_viz`

## 一、通用口径

| 项 | 约定 |
|---|---|
| 单位 | `rate`、`ci_lo`、`ci_hi` 均为 **0–1 的比例**，展示时自行乘 100 |
| 精度 | 比例保留 6 位小数 |
| 置信区间 | 95%，按 PSU 集群自助法（500 次重抽），已考虑分层抽样 |
| 权重 | `_LLCPWT`（BRFSS 分析主权重） |
| 样本 | 355,120 条记录中 BMI 与权重完整的 322,558 条 |
| 缺失值 | 空字符串（CSV 中为空单元格），不要当 0 处理 |
| 抑制规则 | `n < 50` 的格子 rate 置空，并标记 `suppressed=1` |

## 二、文件与字段

### 1. `state_rate.csv` — 州级肥胖率

| 字段 | 类型 | 说明 |
|---|---|---|
| `state_code` | int | FIPS 编码 |
| `state_abbr` | str | 两位缩写，如 `AL` |
| `state_name_cn` | str | 中文名 |
| `state_name_en` | str | 英文全称，**地图匹配用这个** |
| `region` | str | Northeast / Midwest / South / West / Territory |
| `n` | int | 样本量 |
| `rate` | float | 加权肥胖率 |
| `ci_lo` / `ci_hi` | float | 95% 置信区间 |

图表建议：横向排序条形图，误差线用 `ci_lo/ci_hi`；若做地图，颜色映射 `rate`。

**注意**：数据里只有 47 州 + DC + 关岛 + 波多黎各，**没有加州、密西西比、内华达**。美国地图会缺三块，建议在图注说明，或把 PR/GU 单独放表格。

### 2. `income_gradient.csv` — 收入梯度

| 字段 | 说明 |
|---|---|
| `level` | 1–7，1 最低、7 最高 |
| `label` | 中文档位名 |
| `n` / `rate` / `ci_lo` / `ci_hi` | 同上 |

图表建议：折线 + 误差带，**横轴按 level 排序**，不要按 rate 排序——要展示的是梯度，不是排名。

### 3. `edu_gradient.csv` — 教育梯度

字段同收入，`level` 1–4（未高中毕业 → 大学毕业及以上）。

### 4. `urban_rural.csv` — 城乡对比

| `level` | `label` |
|---|---|
| 1 | 城市 |
| 2 | 农村 |

图表建议：分组条形图 + 95% CI。

### 5. `concentration_curve.csv` — 集中曲线

| 字段 | 说明 |
|---|---|
| `pop_share` | 按收入从低到高累计的人口份额，0→1 |
| `obesity_share` | 对应的累计肥胖份额 |
| `equality` | 45° 绝对平等线，直接画折线即可 |

图表建议：`pop_share` 为横轴，`obesity_share` 为纵轴，叠加 `equality` 虚线。曲线在平等线上方表示肥胖集中在低收入人群。

### 6. `concentration_index.csv` — 集中指数

| 字段 | 说明 |
|---|---|
| `index` | 集中指数，负值=偏向低收入 |
| `ci_lo` / `ci_hi` | 95% CI |
| `interpretation` | 一句话解释，可直接用于图注 |

### 7. `state_income_matrix.csv` — 州 × 收入热力图

| 字段 | 说明 |
|---|---|
| `state_abbr` | 州缩写 |
| `income_level` | 1–7 |
| `n` | 样本量 |
| `rate` | 加权肥胖率，`n<50` 时为空 |
| `suppressed` | 1 = 因样本过小被抑制 |

图表建议：热力图，`suppressed=1` 的格子显示为灰色“样本不足”，不要显示 0。

### 8. `kpi.json` — 大屏指标卡

```json
{
  "overall_rate": 0.333283,
  "overall_ci": [0.330218, 0.336792],
  "state_max": {"abbr": "AL", "name": "阿拉巴马", "rate": 0.396819},
  "state_min": {"abbr": "DC", "name": "哥伦比亚特区", "rate": 0.2412},
  "state_range_pp": 15.6,
  "income_low": 0.368431,
  "income_high": 0.240844,
  "income_gap_pp": 12.8,
  "urban": 0.328737,
  "rural": 0.393072,
  "urban_gap_pp": 6.4,
  "concentration_index": -0.054985,
  "n_analysis": 322558
}
```

`*_pp` 已经是百分点，直接显示加 `pp` 即可，不要再乘 100。

### 9. `manifest.json` — 元信息

生成时间、样本量、权重字段、CI 方法、抑制规则、每个文件的行数与对应图表。做图注和答辩材料时可直接引用。

## 三、给 D 的三个提醒

1. **ECharts 5 不自带美国地图**。要做州地图需要额外准备美国各州 GeoJSON；否则用排序条形图，信息量一样且更稳。
2. **地图名称匹配用 `state_name_en`**（如 `Alabama`、`District of Columbia`），不要用缩写。
3. **不要自己算加权率**。如果要加新分组，找分析同学补一列，避免两套口径。

## 四、图表与文件对应

| 图 | 文件 | 是否交互 |
|---|---|---|
| 州级肥胖率 | `state_rate.csv` | 是 |
| 收入梯度 | `income_gradient.csv` | 是 |
| 教育梯度 | `edu_gradient.csv` | 否 |
| 集中曲线 | `concentration_curve.csv` | 否 |
| 城乡对比 | `urban_rural.csv` | 否 |
| 州 × 收入热力图 | `state_income_matrix.csv` | 是 |
| 大屏指标卡 | `kpi.json` | — |

## 五、已知限制（图注可引用）

- 集中曲线只有 8 个点（7 个收入档 + 原点），因为原始收入变量本身就是 7 档；直接折线连接即可，不要做样条插值，否则会伪造出数据里没有的平滑度。
- 聚类结果（k=9）未放进本交付包；如果大屏需要“行为类型”维度，找分析同学补 `cluster_profile.csv`。
- 加权 logistic 的 OR 表在 `reports/results/direction_a/logit.csv`，标准误按 PSU 聚类稳健估计；如需放进报告，注明“横截面关联，不作因果解释”。
