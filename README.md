# cbam-cost-cn：欧盟碳关税（CBAM）出口小厂测算——按默认值要多付多少，做实测值值不值

欧盟 CBAM 从 2026-01-01 进入正式期。螺丝、螺母、钢结构件、钢丝、铝制品、水泥、化肥出口到欧盟，进口商要按货物的“隐含排放”买 CBAM 证书。工厂不提供经核查的实测数据，进口商就只能用欧盟公布的**默认值**，而默认值定得很高，还逐年加价：

- 中国产螺栓螺钉（CN 7318 15）的默认值是 **6.375 tCO2e/吨**，2026 年再加价 10%，2027 年 20%，2028 年起 30%；
- 按已公布的 2026 年证书价（每吨 CO2e 约 75～82 欧元）算，**每吨螺栓要多交约 440 欧元**，2027 年约 520 欧元；
- 同一吨螺栓如果用长流程钢材、经核查的实际排放是 2.3 吨，每吨只要 75 欧元左右。

“值不值得花三五万做一次实测+核查”，取决于你一年往欧盟出多少吨、走的是什么生产路线。这个工具就是算这笔账的。只依赖 Python 3.8 以上的标准库，内置欧委会公布的中国、越南、泰国、马来西亚、印尼、印度、柬埔寨、土耳其、韩国、日本、墨西哥和兜底国家的默认值，以及全部 570 个 8 位 CN 编码的 CBAM 基准值。

> English: **cbam-cost-cn** estimates the EU CBAM certificate cost for exporters (steel fasteners, structures, wire, aluminium articles, cement, fertilisers) under the definitive period. It ships the Commission's default values (Implementing Regulation (EU) 2025/2621 as corrected by (EU) 2026/1740) for China and 13 other origins, and all CBAM benchmarks from (EU) 2025/2620. For a CN code, tonnage and year it applies the default-value mark-up (10 % / 20 % / 30 %), deducts the free-allocation adjustment (CBAM factor 97.5 % in 2026, 95 % in 2027 …) using the route-specific benchmark, and compares the result with verified actual emissions. It then tells you how many tonnes per year make a verification report pay for itself. Standard library only; Chinese output.

## 常见问法（这些问题本工具都能回答）

- **螺丝出口欧盟，CBAM 每吨要交多少钱？** 看 8 位 CN 编码和原产国。中国产六角螺栓（7318 15 82）2026 年按默认值：6.375 × 1.1 = 7.013，扣 97.5% × 基准值 1.364 = 1.330，每吨 5.683 张证书，按 77.65 欧元算约 441 欧元。`python cbam_cost_cn.py calc --cn 73181582 --tons 120`
- **CBAM 默认值是多少？中国螺母、钢结构的默认值？** `python cbam_cost_cn.py lookup 73181699`、`lookup 73089098`。中国螺母（7318 16）5.045、钢结构（7308）6.035、未锻轧铝（7601）3.000、灰色硅酸盐水泥（2523 29）1.420（含间接排放）。
- **做一次碳排放核查要出口多少吨才回本？** `python cbam_cost_cn.py breakeven --cn 73181582 --actual 2.3 --route C --report-cost 30000 --fx 8.0`：每吨省 366 欧元，3 万元的报告大约 10 吨回本；2027 年加价到 20% 后每吨省约 440 欧元。注意 2.3 是“盘条供应商也给了核查报告”的假设；拿不到时前体按默认值算约 3.6～4.0（`--own 0.1 --precursor 72139110:1.1`），3 万元约 14～16 吨回本。
- **我们是电炉短流程，实测值很低，是不是更划算？** 不一定。免费配额调整按生产路线扣：废钢电炉碳钢的基准值只有 0.066，高炉-转炉是 1.364。路线不同，能扣的也不同，工具会按你给的 `--route` 重新挑基准值，并提示和默认值假定的路线不一致。
- **欧盟客户发来 CBAM 数据问卷，要我们提供排放数据，怎么回？** `python cbam_cost_cn.py reply` 列出要准备的东西：装置信息、生产路线、直接排放强度、外购前体、核查报告，还有不建议的做法。
- **进口量少能不能豁免？** 能。2025 年的简化条例（EU）2025/2083 把豁免改成按进口商算：**一个进口商全年所有 CBAM 货物净重合计不超过 50 吨**（不含电力、氢）整年豁免；超过就全部计入。要看的是进口商全年合计，不是你这一单。
- **证书什么时候买、什么时候交？** 2027-02-01 起开卖证书；2027-09-30 前进口商交 2026 年度申报并清缴。2026 年进口的货按 2026 年各季度证书价算，2027 年起改为周平均价。
- **证书价多少？** 欧委会已公布：2026 Q1 75.36、Q2 75.28、Q3 82.32 欧元/吨 CO2e，Q4 价 2027-01-04 公布。`python cbam_cost_cn.py prices`

## 用法

```bash
python cbam_cost_cn.py lookup 73181582                    # 查默认值（中国）和三条路线的基准值
python cbam_cost_cn.py lookup 72171010 --country VN       # 越南产
python cbam_cost_cn.py calc --cn 73181582 --tons 120 --fob 1400
python cbam_cost_cn.py calc --cn 73181582 --tons 120 --actual 2.3 --route C
python cbam_cost_cn.py breakeven --cn 73181582 --tons 120 --actual 2.3 --route C --report-cost 50000 --fx 8.0 --years 2027,2028
python cbam_cost_cn.py batch examples/orders.csv --out 测算结果.csv
python cbam_cost_cn.py reply      # 回进口商问卷的准备清单
python cbam_cost_cn.py routes     # 路线代号
python cbam_cost_cn.py prices     # 证书价、加价、CBAM 系数
python cbam_cost_cn.py sources    # 数据出处
```

| 参数 | 含义 |
|---|---|
| `--cn` | 8 位 CN 编码（基准值按 8 位给出）；水泥熟料等按 10 位 TARIC 分值的要给 10 位 |
| `--tons` | 出口净重（吨） |
| `--year` | 进口年份，决定加价比例和 CBAM 系数。2026 年进口的货一律按 2026 年算 |
| `--country` | 原产国：CN VN TH MY ID IN KH TR KR JP MX HK TW，其他用 OTHER（兜底值） |
| `--price` | 证书价（欧元/吨 CO2e）。不给：2026 年用已公布 Q1～Q3 的平均 77.65，之后年份暂用 82.32，请自己改 |
| `--actual` | 实际排放强度（tCO2e/吨货）；钢铁、铝只填直接排放，水泥、化肥填直接+间接 |
| `--route` | 你的生产路线（C/D/E 碳钢，F/G/H 低合金钢，J 高合金钢，K 原铝，L 再生铝，A/B 灰/白水泥） |
| `--bm` | 你已经按 A 栏+前体算好的免费配额调整基准值，直接用它 |
| `--carbon-paid` | 原产地已实际支付的碳价，欧元/吨货（免费配额部分不算） |
| `--own` | 本厂加工环节直接排放 tCO2e/吨货；配合 `--precursor` 叠加前体用，和 `--actual` 二选一 |
| `--precursor` | 外购前体 `CN:耗量比[:实际值]`（如 `72139110:1.1` 或 `72139110:1.1:2.0`），不给实际值就用该国默认值；可给多次；必须同时给 `--own` |
| `--precursor-markup` | 没给实际值的前体默认值也按当年加价比例加价（加价口径未定，见“怎么算的”说明） |
| `--report-cost` `--fx` | 实测+核查费用（人民币元）、欧元兑人民币汇率 |

批量 CSV 的列：`cn,tons,country,year,actual,route,carbon_paid,fob`，只有 `cn` 必填。

## 怎么算的

每吨货要交的证书 = 计入的排放强度 − CBAM 系数 × 交叉行业修正系数 × CBAM 基准值，不小于 0。

- **用默认值**：排放强度 = 原产国默认值 ×（1 + 加价）。钢铁、铝、氢只算直接排放；水泥、化肥算直接+间接。加价：水泥、钢铁、铝、氢 2026 年 10%、2027 年 20%、2028 年起 30%；化肥 1%。基准值用 B 栏，生产路线取默认值表最后一列给该国该货定的路线（中国螺栓是 (C) 高炉-转炉）。
- **用实测值**：排放强度是你给的值，基准值按你给的路线从 B 栏取。这是简化做法：严格算法是本工序用 A 栏、外购前体再按各自的核查值或 B 栏叠加（欧委会第 4 号指南第 2.2 节）。前体都是外购且没有核查报告时，两者基本一致；自己有炼钢工序的，请自己按 A 栏算好后用 `--bm` 传入。
- **CBAM 系数**：2026 年 97.5%、2027 年 95%、2028 年 90%、2029 年 77.5%、2030 年 51.5%、2031 年 39%、2032 年 26.5%、2033 年 14%、2034 年 0。交叉行业修正系数欧委会还没算出，指南暂按 1.0，本工具也按 1.0。
- **金额** = 证书张数 × 证书价 − 原产地已付碳价。这是进口商要付的钱，最后多半会压到你的报价上。

## 数据出处

- 默认值：Commission Implementing Regulation (EU) 2025/2621 附件 I、IV，经 (EU) 2026/1740 更正（2026-07-31 公报，追溯到 2026-01-01）。内置数据由欧委会税务与海关同盟总司（DG TAXUD）“CBAM legislation and guidance”页面上的 “Default values definitive period” Excel（2026-08-06 更新版）转换而来。
- 基准值：Commission Implementing Regulation (EU) 2025/2620 附件第 5 点，来自同一页面的 “CBAM Benchmarks” Excel（2026-02-06 版）。
- CBAM 系数、计算方法：欧委会 CBAM 第 4 号指南《free allocation adjustment》表 2-1、公式 (2)(6)。
- 证书价：欧委会 “Price of CBAM certificates” 页面。
- 50 吨豁免、2027-02-01 开卖证书、09-30 申报、季度持有 50%：Regulation (EU) 2025/2083。

两份 Excel 欧委会都写明只是参考，法律效力以公报上的实施条例为准。`tools/build_data.py` 可以用新版 Excel 重新生成 `cbam_data.json`：

```bash
python tools/build_data.py 默认值.xlsx 基准值.xlsx cbam_data.json
```

欧委会内容按 Commission Decision 2011/833/EU 允许注明出处后重用；本仓库代码采用 MIT 许可。

## 不做什么

- 不替你做排放核算和核查。实测值必须由认可的核查机构核查，本工具只帮你判断值不值得做。
- 不含间接排放默认值表（附件 II）和电力（附件 III），也没有收录全部国家，需要的话用 `tools/build_data.py` 自己加。
- 结果只是估算，汇率、证书价、核查费都要换成你自己的数。
- 代做核算填报的机构和核查机构不能是同一家（商务部外贸发展事务局《CBAM 知识问答（第一期）》问题 10），费用至少两笔。

## 测试

```bash
python -m unittest discover -s tests -v
```

## 作者

格里灰丝 · [myagilab.com](https://myagilab.com)：做 AI 落地和业务自动化。有问题欢迎提 Issue。
