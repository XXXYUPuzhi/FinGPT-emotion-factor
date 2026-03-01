# FinGPT 中国金融新闻实时情感分析系统

## 项目概述

基于 **FinBERT2（主力情感分类）+ ChatGLM2-6B（深度分析）** 双模型分层架构，构建中国金融新闻实时情感分析平台。系统覆盖国内 12 个主流正规金融新闻源，以秒级延迟采集数据，通过 AI 模型进行情感分析，输出对投资决策有价值的多维度指标，并通过微信实时推送预警信息。

---

## 一、系统总体架构（五层）

```
┌──────────────────────────────────────────────────────────────────┐
│                     Layer 5: 可视化与推送层                        │
│       Streamlit 仪表盘 · 情感趋势图 · 关键词云 · 微信预警推送        │
├──────────────────────────────────────────────────────────────────┤
│                     Layer 4: 分析指标层                            │
│    情感占比统计 · 负面关键词提取 · 板块情感排名 · 时序趋势追踪         │
├──────────────────────────────────────────────────────────────────┤
│                     Layer 3: 双模型情感分析层                       │
│   FinBERT2 (主力分类, ~110M) + ChatGLM2-6B (深度分析, 6B)          │
├──────────────────────────────────────────────────────────────────┤
│                     Layer 2: 数据工程层                            │
│      清洗 · 去重 · 分词 · 板块/股票实体识别 · 标准化 · 队列缓冲      │
├──────────────────────────────────────────────────────────────────┤
│                     Layer 1: 数据采集层（实时）                     │
│   AKShare · Tushare · 东财/财联社 WebSocket · 新浪RSS · 爬虫集群    │
└──────────────────────────────────────────────────────────────────┘
```

---

## 二、模型选择：双模型分层架构

### 为什么不单独用 FinGPT？

根据最新 benchmark 研究（KDD '25, FinBen, Golden Touchstone），在**中文金融情感分类**任务上：

| 模型 | 中文金融情感 F1 | 参数量 | 推理速度 | 成本 |
|------|----------------|--------|---------|------|
| **FinBERT2-base** | **0.9249** (4类) | ~110M | ~0.01s/条 | 极低 |
| Qwen2-72B | 0.8329 | 72B | 慢 | 极高 |
| Claude-3.5 | 0.8310 | 未公开 | API | 高 |
| GPT-4-turbo | 0.8066 | 未公开 | API | 高 |
| FinGPT v3.1 | 一般 | 6B | ~0.3s/条 | 中 |

**FinBERT2 在中文金融情感分类上的 F1 达到 0.9249，显著碾压所有 LLM（包括 GPT-4）。** 小模型在这个特定任务上精度反而最高，且速度快 30 倍、成本低百倍。

但 FinBERT2 只能做分类（判别任务），无法生成分析文本。因此采用双模型分层架构。

### 第一层：FinBERT2（主力 — 所有新闻的情感分类）

| 项目 | 详情 |
|------|------|
| 模型 | FinBERT2-base / FinBERT2-large（熵简科技 ValueSimplex） |
| 基座 | RoBERTa，320亿+ Token 中文金融语料预训练 |
| 参数量 | base: ~110M / large: ~355M |
| 任务 | 情感分类（正面/中性/负面/极端负面，4类） |
| 推理速度 | ~0.01s/条（GPU）/ ~0.05s/条（CPU） |
| 显存需求 | < 1GB（可在 CPU 上运行） |
| 精度 | F1 = 0.9249（4类分类），碾压 GPT-4 和所有 LLM |
| HuggingFace | [valuesimplex-ai-lab/FinBERT2-base](https://huggingface.co/valuesimplex-ai-lab/FinBERT2-base) |
| GitHub | [valuesimplex/FinBERT](https://github.com/valuesimplex/FinBERT) |
| 论文 | KDD '25: "FinBERT2: A Specialized Bidirectional Encoder..." |
| 许可证 | Apache-2.0 |

### 第二层：ChatGLM2-6B + FinGPT LoRA（深度分析 — 仅 P0 重要新闻）

| 项目 | 详情 |
|------|------|
| 基座模型 | ChatGLM2-6B（清华 THUDM） |
| 微调方式 | LoRA（Low-Rank Adaptation） |
| 语言支持 | 中英双语原生支持 |
| 参数量 | 6B |
| FP16 显存需求 | ~13GB |
| INT8 量化显存 | ~10GB |
| INT4 量化显存 | ~6GB |
| 推理速度 | ~0.2s/条（FP16, RTX 4090D） |
| HuggingFace | [FinGPT/fingpt-sentiment_chatglm2-6b_lora](https://huggingface.co/FinGPT) |
| 用途 | 仅对 P0 高优先级新闻做深度分析（影响分析、关键短语提取、利好/利空判断） |

### 分层推理策略

```
所有新闻 → FinBERT2 快速分类（~0.01s/条）→ 情感标签 + 置信度
                ↓
        urgency_score ≥ 8 的 P0 新闻
                ↓
        ChatGLM2-6B + FinGPT LoRA 深度分析（~0.2s/条）
                ↓
        影响分析 + 利好/利空判断 + 关键短语 + 影响时限
```

### 方案优势

1. **精度最高**：FinBERT2 在中文金融情感分类上 F1 = 0.9249，优于任何 LLM
2. **速度极快**：每条新闻 0.01s 完成分类，日处理 10,000 条仅需约 100 秒
3. **成本极低**：FinBERT2 可以在 CPU 上运行，大部分时间不需要 GPU
4. **深度分析不缺失**：P0 重要新闻仍用 ChatGLM2-6B 做深度分析
5. **GPU 利用率高**：GPU 只在需要时处理少量 P0 新闻，不会空转

---

## 三、云服务器（已开通）

### 平台：SeetaCloud（视拓云）

### 已开通实例配置

| 配置项 | 实际参数 |
|--------|---------|
| GPU | **NVIDIA GeForce RTX 4090 D (24GB GDDR6X)** |
| CUDA | 13.0 |
| 驱动 | 580.105.08 |
| 内存 | **503GB** |
| 系统盘 | 30GB（可用 30GB） |
| 数据盘 | **439GB**（可用 400GB） |
| 操作系统 | Ubuntu 20.04.5 LTS |
| Python 环境 | Miniconda3 已安装（需激活） |

### SSH 连接信息

```bash
# 连接命令
ssh -p 30505 root@connect.bjb2.seetacloud.com

# 密码
1+uK46GJ7wWO
```

### 服务器能力评估

- RTX 4090D (24GB) 运行 ChatGLM2-6B FP16 (需 13GB) **绰绰有余**
- 503GB 内存可以同时运行 Redis + PostgreSQL + 模型推理 + 数据采集，无任何压力
- 400GB 数据盘可存储 3-5 年的全量数据
- RTX 4090D 推理速度比 RTX 3090 快约 50%+

### 省钱策略

由于 FinBERT2 可以在 CPU 上运行，新的策略是：

```
日常运行（大部分时间）:
  → FinBERT2 在 CPU 上做所有新闻的情感分类
  → 数据采集、清洗、指标计算全在 CPU 上完成
  → GPU 仅处理少量 P0 新闻的 ChatGLM2-6B 深度分析

极端省钱模式:
  → 暂时只用 FinBERT2 分类（纯CPU），不启动ChatGLM2-6B
  → 已经能覆盖绝大多数分析需求
```

---

## 四、数据采集层（Layer 1）

### 目标：覆盖中国所有正规金融新闻平台，延迟控制在秒级

### 数据源清单

| # | 数据源 | 获取方式 | 延迟 | 内容类型 | 优先级 |
|---|--------|---------|------|---------|--------|
| 1 | **财联社 (cls.cn)** | WebSocket / API | ~1-2s | 电报快讯（最快的财经快讯源） | P0 |
| 2 | **金十数据 (jin10.com)** | WebSocket | ~1-2s | 实时快讯、经济数据日历 | P0 |
| 3 | **东方财富 (Eastmoney)** | AKShare API + WebSocket | ~1-3s | 7×24快讯、个股新闻、研报 | P0 |
| 4 | **新浪财经 (Sina Finance)** | RSS + API 轮询 | ~3-5s | 要闻、宏观、行业新闻 | P1 |
| 5 | **同花顺 (10jqka)** | 爬虫 + API | ~3-5s | 快讯、概念板块新闻 | P1 |
| 6 | **第一财经 (Yicai)** | AKShare 内置 | ~5-10s | 深度财经新闻 | P1 |
| 7 | **Tushare 新闻接口** | Tushare API | ~5-15s | 聚合新闻流 | P1 |
| 8 | **证券时报 (stcn.com)** | RSS + 爬虫 | ~5-10s | 证券监管、IPO 新闻 | P2 |
| 9 | **中国证券报 (cs.com.cn)** | RSS + 爬虫 | ~5-10s | 权威证券资讯 | P2 |
| 10 | **上海证券报 (cnstock.com)** | RSS + 爬虫 | ~5-10s | 上交所相关新闻 | P2 |
| 11 | **央视财经 (CCTV Finance)** | AKShare 内置 | ~10-30s | 政策类重大新闻 | P2 |
| 12 | **新华财经 (Xinhua Finance)** | 爬虫 | ~10-30s | 国家级政策新闻 | P2 |

### 实时性策略（三级优先级）

```
P0 (秒级, ≤3s)   → WebSocket 长连接：财联社电报、金十数据、东方财富快讯
P1 (准实时, ≤10s) → 高频轮询(5s间隔)：新浪财经、同花顺、AKShare 聚合、Tushare
P2 (分钟级, ≤60s) → 定时拉取(30s间隔)：央视、新华、三大证券报
```

### 消息队列架构

```
┌─────────────┐    ┌─────────────┐    ┌─────────────┐
│  P0 采集器   │    │  P1 采集器   │    │  P2 采集器   │
│ (WebSocket)  │    │ (高频轮询)   │    │ (定时拉取)   │
└──────┬───────┘    └──────┬──────┘    └──────┬──────┘
       │                   │                  │
       └───────────────────┼──────────────────┘
                           ▼
                  ┌─────────────────┐
                  │  Redis Stream   │
                  │  (消息队列)      │
                  └────────┬────────┘
                           ▼
                  ┌─────────────────┐
                  │  去重过滤器      │
                  │  (标题相似度+ID) │
                  └────────┬────────┘
                           ▼
                  ┌─────────────────┐
                  │  数据工程层      │
                  └─────────────────┘
```

每条新闻入队时携带字段：
- `news_id`：唯一标识
- `source`：数据源名称
- `timestamp`：采集时间戳
- `title`：新闻标题
- `raw_text`：原始正文
- `url`：原文链接

---

## 五、数据工程层（Layer 2）

### 处理流水线

```
原始新闻 → 文本清洗 → 实体识别(NER) → 板块/行业分类 → 紧急度评分 → 标准化输出 → 推送至推理队列
```

### 各步骤详情

#### 5.1 文本清洗
- 去除 HTML 标签、广告文字、编辑标注
- 去除重复段落和模板化内容（如"以上内容仅供参考"）
- 统一全角/半角、繁简转换

#### 5.2 实体识别（NER）
- 提取股票名称和代码（如"贵州茅台 600519.SH"）
- 提取机构名称（如"中国人民银行"、"证监会"）
- 提取人物（如"易纲"、"巴菲特"）
- 工具：jieba + 自定义金融词典 / LAC（百度NLP工具）

#### 5.3 板块/行业分类
- 将新闻映射到申万一级行业分类（31个行业）
- 映射逻辑：基于提取的股票代码查询所属行业 + 关键词规则匹配
- 申万行业表存入 PostgreSQL 作为维度表

#### 5.4 紧急度评分
- 基于关键词权重打分：

| 关键词类别 | 示例 | 权重 |
|-----------|------|------|
| 极端负面 | 暴跌、崩盘、爆雷、退市、违约 | 10 |
| 重大政策 | 央行、降息、降准、加息、国务院 | 8 |
| 一般负面 | 下跌、亏损、减持、处罚 | 5 |
| 一般正面 | 上涨、盈利、增持、突破 | 3 |
| 中性 | 其他 | 1 |

#### 5.5 标准化输出格式

```json
{
  "news_id": "uuid-string",
  "source": "eastmoney",
  "timestamp": "2026-02-08T14:30:00+08:00",
  "priority": "P0",
  "title": "央行宣布降准0.5个百分点",
  "content": "中国人民银行决定于2026年2月15日下调...",
  "clean_text": "央行宣布降准0.5个百分点 中国人民银行决定...",
  "entities": {
    "stocks": ["601398.SH", "600036.SH"],
    "sectors": ["银行", "非银金融"],
    "organizations": ["中国人民银行"],
    "persons": []
  },
  "keywords": ["降准", "货币政策", "流动性"],
  "urgency_score": 8
}
```

---

## 六、双模型情感分析层（Layer 3）

### 6.1 FinBERT2 部署（主力模型）

```
模型下载:
  HuggingFace: valuesimplex-ai-lab/FinBERT2-base
  GitHub: git clone https://github.com/valuesimplex/FinBERT.git

加载方式:
  from transformers import AutoModel, AutoTokenizer
  model = AutoModel.from_pretrained("valuesimplex-ai-lab/FinBERT2-base")
  tokenizer = AutoTokenizer.from_pretrained("valuesimplex-ai-lab/FinBERT2-base")

功能模块:
  Fin-Labelers → 情感分类微调模型（本项目核心使用）
  Fin-Retrievers → 金融文本检索（备用）
  Fin-TopicModel → 主题建模（用于关键词分析）
```

**FinBERT2 处理所有新闻**，输出：

```json
{
  "news_id": "uuid-string",
  "sentiment": {
    "label": "negative",
    "score": 0.92,
    "category": "bearish"
  },
  "model_version": "finbert2-base",
  "inference_time_ms": 12
}
```

### 6.2 ChatGLM2-6B + FinGPT LoRA 部署（深度分析模型）

```
HuggingFace 下载:
  - 基座: THUDM/chatglm2-6b
  - LoRA: FinGPT/fingpt-sentiment_chatglm2-6b_lora

加载方式:
  1. 加载 ChatGLM2-6B 基座模型 (FP16, ~13GB 显存)
  2. 应用 FinGPT LoRA 权重
  3. 合并为推理模型
  4. 启动 FastAPI 推理服务
```

**仅处理 P0 重要新闻（urgency_score ≥ 8）**，输出：

```json
{
  "news_id": "uuid-string",
  "sentiment": {
    "label": "negative",
    "score": 0.87,
    "fine_grained": "bearish",
    "intensity": 0.72
  },
  "impact_analysis": {
    "affected_sectors": ["银行", "地产"],
    "direction": "利空",
    "time_horizon": "短期"
  },
  "key_phrases": ["降准不及预期", "流动性收紧"],
  "model_version": "fingpt-v3.1-chatglm2-6b",
  "inference_time_ms": 200
}
```

### 6.3 完整推理流程图

```
                    ┌──────────────┐
                    │  新闻进入     │
                    └──────┬───────┘
                           ▼
              ┌────────────────────────┐
              │  FinBERT2 快速分类      │  ← 所有新闻，~0.01s/条
              │  输出: 标签 + 置信度    │     CPU 即可运行
              └────────────┬───────────┘
                           ▼
                 ┌─────────────────┐
                 │ urgency ≥ 8 ?   │
                 └────┬────────┬───┘
                 Yes  │        │  No
                      ▼        ▼
        ┌──────────────────┐  ┌───────────────────┐
        │ ChatGLM2-6B 深度  │  │  直接存入数据库     │
        │ 分析 (~0.2s/条)   │  │  FinBERT2 结果即可  │
        │ 需要 GPU          │  └───────────────────┘
        └────────┬─────────┘
                 ▼
        ┌──────────────────┐
        │ 合并两模型结果     │
        │ 存入数据库         │
        └──────────────────┘
```

---

## 七、分析指标层（Layer 4）

### 指标 1：情感占比统计

按多种维度和时间窗口统计正面/中性/负面新闻的比例：

| 维度 | 时间窗口 | 输出 |
|------|---------|------|
| 全市场 | 实时 / 1h / 日 / 周 | 正面%、中性%、负面%、总条数 |
| 按数据源 | 日 | 各媒体的情感倾向对比 |
| 按行业板块 | 实时 / 日 | 31个申万行业各自的情感分布 |
| 按个股 | 日 | 单只股票相关新闻的情感分布 |

**投资价值**：当全市场负面占比突破历史阈值时，可能是恐慌性底部信号。

### 指标 2：负面关键词提取与聚类

```
处理流程:
  1. 筛选所有 label=negative 的新闻
  2. jieba 分词 + 停用词过滤
  3. TF-IDF 提取 Top-50 高频关键词
  4. BERTopic 主题聚类（发现负面新闻聚焦的核心议题）
     → 可使用 FinBERT2 的 Fin-TopicModel 模块增强金融主题识别
  5. 生成关键词云和主题分布图

输出示例:
  - 负面热词 Top10: ["减持", "亏损", "监管", "退市", "暴跌", ...]
  - 负面主题聚类:
    - 主题A: 房地产债务风险 (占比35%)
    - 主题B: 中美贸易摩擦 (占比22%)
    - 主题C: 上市公司财务造假 (占比15%)
```

**投资价值**：快速定位市场当前最集中的风险点。

### 指标 3：板块情感排名

```
实时排名维度:
  - 最正面板块 Top 10（潜在投资机会）
  - 最负面板块 Top 10（风险预警）
  - 情感变化率排名（今日 vs 昨日，捕捉情感突变）
  - 情感强度加权排名（考虑新闻数量和情感置信度）

计算公式:
  板块情感得分 = Σ(sentiment_score × urgency_weight) / 新闻总条数
  情感变化率 = (今日得分 - 昨日得分) / |昨日得分|
```

**投资价值**：发现市场资金可能流入/流出的方向。

### 指标 4：情感时序追踪

```
时间序列分析:
  1. 市场整体情感指数曲线（类似 CNN Fear & Greed Index）
     - 计算方式: 滚动窗口内 (正面数-负面数)/(正面数+负面数)
     - 范围: [-1, 1]，-1 极度恐慌，+1 极度贪婪

  2. 单板块/单股票情感趋势线
     - 30分钟粒度的情感得分移动平均

  3. 情感拐点检测
     - 当情感指数的一阶导数超过阈值 → 标记拐点
     - 连续N期趋势反转 → 触发信号

  4. 情感-价格叠加对比
     - 情感指数曲线 与 上证指数/行业指数 叠加
     - 计算领先/滞后相关性
```

**投资价值**：情感拐点往往领先于价格拐点，是重要的择时信号。

### 指标 5：异常事件检测

```
实时监控规则:
  ┌─────────────────────────────────────────────────────────────┐
  │ 规则1: 板块负面新闻激增                                       │
  │   触发条件: 某板块1小时内负面新闻数 > 均值 + 2σ                │
  │   预警级别: 高                                                │
  ├─────────────────────────────────────────────────────────────┤
  │ 规则2: 多源同报负面事件                                       │
  │   触发条件: ≥3家权威媒体在30分钟内报道同一负面事件              │
  │   预警级别: 紧急                                              │
  ├─────────────────────────────────────────────────────────────┤
  │ 规则3: 个股负面集中                                           │
  │   触发条件: 单只股票1小时内负面新闻数 ≥ 5                      │
  │   预警级别: 高                                                │
  ├─────────────────────────────────────────────────────────────┤
  │ 规则4: 情感指数急跌                                           │
  │   触发条件: 全市场情感指数30分钟内下跌超过0.3                   │
  │   预警级别: 紧急                                              │
  └─────────────────────────────────────────────────────────────┘
```

**投资价值**：第一时间捕捉黑天鹅事件和系统性风险。

### 指标 6：情感-价格相关性分析（回测）

```
回测分析维度:
  1. 皮尔逊相关系数: 日度情感指数 vs 次日涨跌幅
  2. 格兰杰因果检验: 情感变化是否领先于价格变化
  3. 多因子回归: 情感因子在多因子模型中的增量贡献
  4. 分组回测: 按情感得分分5组，比较各组未来收益差异

输出:
  - 情感因子 IC (Information Coefficient)
  - 情感因子多空组合年化收益
  - 最佳滞后期数（情感领先价格几天效果最好）
```

**投资价值**：量化验证情感分析对投资的实际预测能力。

---

## 八、可视化与推送层（Layer 5）

### 8.1 Streamlit 仪表盘

```
┌─────────────────────────────────────────────────────────────────┐
│  金融情感实时监控面板                                  [自动刷新]  │
├───────────────┬─────────────────────────────────────────────────┤
│               │                                                 │
│   实时新闻流   │   [市场情感指数曲线]          [情感占比饼图]      │
│   (滚动列表)   │   恐慌 ◄━━━━●━━━━► 贪婪      正面|中性|负面      │
│               │                                                 │
│   每条显示:    │   ─────────────────────────────────────────     │
│   · 时间       │                                                 │
│   · 来源       │   [板块情感热力图]            [负面关键词云]      │
│   · 标题       │   申万31个行业                 当日Top50关键词    │
│   · 情感标签   │   红色=正面 蓝色=负面                            │
│   · 置信度     │                                                 │
│               │   ─────────────────────────────────────────     │
│               │                                                 │
│               │   [最正面板块 Top5]           [最负面板块 Top5]   │
│               │   1. 电子 +0.72               1. 房地产 -0.65    │
│               │   2. 军工 +0.68               2. 建材 -0.58      │
│               │   3. ...                      3. ...             │
│               │                                                 │
│               │   ─────────────────────────────────────────     │
│               │                                                 │
│               │   [异常预警日志]              [情感vs大盘对比图]   │
│               │   14:30 房地产板块               情感指数 + 上证   │
│               │   负面新闻激增(+3σ)              叠加对比          │
│               │                                                 │
├───────────────┴─────────────────────────────────────────────────┤
│  筛选: [全部板块▼] [全部来源▼] [今日▼]    导出: [CSV] [PDF]       │
└─────────────────────────────────────────────────────────────────┘
```

### 8.2 微信推送方案

#### 方案 A：Server酱（推荐，免费够用）

| 项目 | 详情 |
|------|------|
| 网址 | https://sct.ftqq.com |
| 原理 | 通过微信公众号模板消息推送 |
| 免费额度 | 每天 5 条（付费无限制） |
| 接入方式 | HTTP GET/POST 请求 |
| 适合场景 | 重要预警推送（P0级别事件） |

```
调用示例:
GET https://sctapi.ftqq.com/{SENDKEY}.send?title=预警&desp=内容

推送内容模板:
━━━━━━━━━━━━━━━━━━━━
风险预警
━━━━━━━━━━━━━━━━━━━━
时间: 2026-02-08 14:30:00
级别: 紧急
类型: 板块负面新闻激增

板块: 房地产
详情: 1小时内出现12条负面新闻(正常均值3条)
关键词: 债务违约、资金链、暴雷
涉及个股: 万科A、碧桂园、融创中国

建议: 关注房地产板块持仓风险
━━━━━━━━━━━━━━━━━━━━
```

#### 方案 B：PushPlus（备选，功能更丰富）

| 项目 | 详情 |
|------|------|
| 网址 | https://www.pushplus.plus |
| 特点 | 支持 HTML 富文本、一对多推送 |
| 免费额度 | 每天 200 条 |
| 适合场景 | 定时摘要报告（如每日收盘情感总结） |

#### 推送策略

| 推送类型 | 触发条件 | 频率 | 渠道 |
|---------|---------|------|------|
| 紧急预警 | 异常事件检测触发 | 实时 | Server酱 |
| 重要情感变化 | 情感指数30分钟跌幅>0.3 | 实时 | Server酱 |
| 盘中摘要 | 每日 11:30 / 14:00 | 2次/日 | PushPlus |
| 收盘日报 | 每日 15:30 | 1次/日 | PushPlus |
| 周报 | 每周五 16:00 | 1次/周 | PushPlus |

---

## 九、存储方案

### 推荐架构：Redis + PostgreSQL

选择理由：兼顾实时性能和结构化查询能力，运维复杂度适中，单机即可部署。

```
┌─────────────┐     ┌──────────────┐     ┌──────────────────┐
│   Redis      │     │  PostgreSQL  │     │  文件系统          │
│              │     │              │     │                    │
│ · 消息队列   │     │ · 新闻元数据  │     │ · 模型权重文件      │
│   (Stream)   │     │ · 情感分析结果│     │ · 日志文件          │
│ · 去重缓存   │     │ · 指标时序数据│     │ · 导出的CSV/报告    │
│   (Set)      │     │ · 板块/行业表 │     │                    │
│ · 实时计数   │     │ · 预警记录    │     │                    │
│   (HyperLL)  │     │ · 关键词统计  │     │                    │
│ · 最新状态   │     │              │     │                    │
│   (Hash)     │     │              │     │                    │
└─────────────┘     └──────────────┘     └──────────────────┘
     ↑                    ↑
   实时层               持久层
  (热数据)            (全量数据)
```

### Redis 职责（热数据，实时层）

| 数据结构 | 用途 | 过期策略 |
|---------|------|---------|
| Stream | 新闻消息队列，连接采集层和分析层 | 保留最近 24h |
| Set | 新闻 ID 去重集合 | 保留最近 7 天 |
| Hash | 各板块实时情感得分、最新指标 | 实时更新，不过期 |
| Sorted Set | 实时关键词排行榜 | 保留最近 24h |
| HyperLogLog | 各数据源新闻去重计数 | 按日重置 |

### PostgreSQL 职责（全量数据，持久层）

```sql
-- 核心表设计

-- 1. 新闻原始数据表
CREATE TABLE news (
    news_id         UUID PRIMARY KEY,
    source          VARCHAR(50) NOT NULL,
    title           TEXT NOT NULL,
    content         TEXT,
    clean_text      TEXT,
    url             TEXT,
    priority        VARCHAR(5),
    urgency_score   SMALLINT,
    published_at    TIMESTAMPTZ NOT NULL,
    collected_at    TIMESTAMPTZ DEFAULT NOW(),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- 2. 实体提取结果表
CREATE TABLE news_entities (
    id              SERIAL PRIMARY KEY,
    news_id         UUID REFERENCES news(news_id),
    entity_type     VARCHAR(20),  -- stock/sector/org/person
    entity_value    TEXT,
    stock_code      VARCHAR(20)   -- 仅股票类型有值
);

-- 3. 情感分析结果表（FinBERT2 分类结果）
CREATE TABLE sentiment_results (
    id              SERIAL PRIMARY KEY,
    news_id         UUID REFERENCES news(news_id),
    label           VARCHAR(10) NOT NULL,  -- positive/neutral/negative
    score           REAL NOT NULL,
    model_version   VARCHAR(50),           -- finbert2-base / fingpt-v3.1
    inference_ms    INTEGER,
    analyzed_at     TIMESTAMPTZ DEFAULT NOW()
);

-- 4. 深度分析结果表（ChatGLM2-6B 仅 P0 新闻）
CREATE TABLE deep_analysis (
    id              SERIAL PRIMARY KEY,
    news_id         UUID REFERENCES news(news_id),
    fine_grained    VARCHAR(10),           -- bullish/bearish/neutral
    intensity       REAL,
    affected_sectors TEXT[],
    direction       VARCHAR(10),           -- 利好/利空/中性
    time_horizon    VARCHAR(10),           -- 短期/中期/长期
    key_phrases     TEXT[],
    model_version   VARCHAR(50),
    inference_ms    INTEGER,
    analyzed_at     TIMESTAMPTZ DEFAULT NOW()
);

-- 5. 板块情感时序表（聚合数据）
CREATE TABLE sector_sentiment_ts (
    id              SERIAL PRIMARY KEY,
    sector_name     VARCHAR(50) NOT NULL,
    window_start    TIMESTAMPTZ NOT NULL,
    window_minutes  INTEGER NOT NULL,      -- 30/60/1440
    positive_count  INTEGER DEFAULT 0,
    neutral_count   INTEGER DEFAULT 0,
    negative_count  INTEGER DEFAULT 0,
    sentiment_score REAL,
    total_news      INTEGER DEFAULT 0
);

-- 6. 预警记录表
CREATE TABLE alerts (
    id              SERIAL PRIMARY KEY,
    alert_type      VARCHAR(50),
    alert_level     VARCHAR(10),           -- urgent/high/medium
    title           TEXT,
    detail          TEXT,
    related_sectors TEXT[],
    related_stocks  TEXT[],
    pushed          BOOLEAN DEFAULT FALSE,
    push_channel    VARCHAR(20),
    created_at      TIMESTAMPTZ DEFAULT NOW()
);

-- 7. 关键词统计表
CREATE TABLE keyword_stats (
    id              SERIAL PRIMARY KEY,
    keyword         TEXT NOT NULL,
    sentiment_label VARCHAR(10),
    count           INTEGER DEFAULT 1,
    stat_date       DATE NOT NULL,
    sector_name     VARCHAR(50)
);

-- 常用索引
CREATE INDEX idx_news_published ON news(published_at DESC);
CREATE INDEX idx_news_source ON news(source);
CREATE INDEX idx_sentiment_label ON sentiment_results(label);
CREATE INDEX idx_sentiment_analyzed ON sentiment_results(analyzed_at DESC);
CREATE INDEX idx_deep_analysis_news ON deep_analysis(news_id);
CREATE INDEX idx_sector_ts ON sector_sentiment_ts(sector_name, window_start DESC);
CREATE INDEX idx_alerts_created ON alerts(created_at DESC);
CREATE INDEX idx_keyword_date ON keyword_stats(stat_date, keyword);
```

### 存储容量估算

| 数据类型 | 日增量估算 | 月增量 | 说明 |
|---------|-----------|-------|------|
| 新闻原始数据 | ~5,000-10,000 条 | ~15-30万条 | 12个源合计 |
| FinBERT2 分类结果 | ~5,000-10,000 条 | ~15-30万条 | 与新闻一一对应 |
| ChatGLM2-6B 深度分析 | ~50-200 条 | ~1,500-6,000条 | 仅 P0 新闻 |
| 板块时序数据 | ~1,500 条 | ~4.5万条 | 31板块 × 48个30分钟窗口 |
| 预警记录 | ~10-50 条 | ~300-1500条 | 视市场波动而定 |
| 合计磁盘 | ~50-100MB/日 | ~1.5-3GB/月 | PostgreSQL存储 |

服务器 400GB 可用数据盘可支撑 **10年+** 的全量数据存储。

---

## 十、完整技术栈

| 层级 | 技术组件 | 版本/说明 |
|------|---------|----------|
| **语言** | Python | 3.10+ (Miniconda3) |
| **数据采集** | AKShare | 最新版，东财/央视/第一财经等 |
| | Tushare | Pro版，新闻数据接口 |
| | aiohttp / websockets | 异步HTTP和WebSocket客户端 |
| | APScheduler | 定时任务调度 |
| | BeautifulSoup / lxml | HTML解析（爬虫） |
| **消息队列** | Redis | 7.0+，Stream + 去重 + 缓存 |
| **数据存储** | PostgreSQL | 15+，结构化持久存储 |
| **模型推理** | FinBERT2-base | valuesimplex-ai-lab/FinBERT2-base（主力分类） |
| | ChatGLM2-6B | THUDM/chatglm2-6b（深度分析基座） |
| | FinGPT LoRA | FinGPT/fingpt-sentiment_chatglm2-6b_lora |
| | transformers + peft | HuggingFace 推理框架 |
| **NLP工具** | jieba | 中文分词 |
| | BERTopic | 主题聚类 |
| | scikit-learn | TF-IDF 关键词提取 |
| **数据分析** | pandas | 数据处理 |
| | statsmodels | 时序分析、格兰杰检验 |
| | numpy / scipy | 数值计算 |
| **可视化** | Streamlit | Web仪表盘框架 |
| | Plotly | 交互式图表 |
| | wordcloud | 关键词云 |
| **推送** | requests | Server酱/PushPlus HTTP调用 |
| **部署** | Docker Compose | 容器化部署（Redis + PG + App） |
| **云平台** | SeetaCloud | RTX 4090D, 503GB RAM |

---

## 十一、开发阶段规划

### Phase 1：数据采集框架

**目标**：接通核心数据源，实现去重和标准化输出

- [ ] 搭建项目骨架（目录结构、配置管理、日志）
- [ ] 服务器环境配置（conda 环境、Redis、PostgreSQL）
- [ ] 接入 AKShare（东方财富、第一财经、央视财经）
- [ ] 接入 Tushare Pro 新闻接口
- [ ] 实现财联社 WebSocket 快讯采集
- [ ] 实现新浪财经 RSS 采集
- [ ] 部署 Redis，实现消息队列和去重
- [ ] 文本清洗流水线
- [ ] 实体识别（股票、板块、机构）
- [ ] 标准化输出格式验证

**产出**：稳定的新闻数据流，每条新闻标准化为统一 JSON 格式

### Phase 2：双模型推理管线

**目标**：部署双模型，建立分层推理接口

- [ ] 下载 FinBERT2-base 模型权重
- [ ] 部署 FinBERT2 情感分类服务（可在 CPU 上运行）
- [ ] 验证 FinBERT2 对中文金融新闻的分类效果
- [ ] 下载 ChatGLM2-6B + FinGPT LoRA 权重
- [ ] 部署 ChatGLM2-6B 深度分析服务（GPU 推理）
- [ ] 实现分层推理策略（FinBERT2 全量 → ChatGLM2-6B 仅 P0）
- [ ] 搭建 FastAPI 推理接口
- [ ] 推理结果写入 PostgreSQL
- [ ] 性能测试与优化

**产出**：每条新闻自动获得情感标签，P0 新闻获得深度分析

### Phase 3：分析指标计算

**目标**：实现六大指标模块

- [ ] 情感占比统计（全市场/板块/个股/数据源）
- [ ] 负面关键词提取（TF-IDF + 词云）
- [ ] 负面主题聚类（BERTopic / FinBERT2 Fin-TopicModel）
- [ ] 板块情感排名与变化率计算
- [ ] 情感时序指数计算与拐点检测
- [ ] 异常事件检测规则引擎
- [ ] 定时聚合任务（30分钟/小时/日）

**产出**：结构化的分析指标数据

### Phase 4：可视化仪表盘 + 微信推送

**目标**：搭建可交互的监控面板，接通微信预警

- [ ] Streamlit 仪表盘主框架
- [ ] 实时新闻流组件
- [ ] 市场情感指数曲线
- [ ] 板块热力图
- [ ] 负面关键词云
- [ ] 板块排名表
- [ ] 异常预警日志
- [ ] Server酱接入（紧急预警）
- [ ] PushPlus 接入（定时报告）
- [ ] 推送模板设计与测试

**产出**：完整的可视化监控面板 + 微信实时预警

### Phase 5：回测验证 + 优化

**目标**：验证情感分析对投资的实际价值

- [ ] 收集历史数据（至少1个月）
- [ ] 情感因子与收益率相关性分析
- [ ] 格兰杰因果检验
- [ ] 情感因子 IC 值计算
- [ ] 多空组合回测
- [ ] 参数调优（阈值、时间窗口等）
- [ ] 输出回测报告

**产出**：情感因子有效性验证报告

---

## 十二、项目目录结构

```
FinGPT_emotion/
├── config/                    # 配置文件
│   ├── settings.yaml          # 全局配置（数据源、模型、推送等）
│   ├── sectors.json           # 申万行业分类映射表
│   └── keywords.json          # 紧急度关键词权重表
├── collectors/                # 数据采集器
│   ├── base.py                # 采集器基类
│   ├── akshare_collector.py   # AKShare 数据源
│   ├── tushare_collector.py   # Tushare 数据源
│   ├── cls_websocket.py       # 财联社 WebSocket
│   ├── sina_rss.py            # 新浪财经 RSS
│   ├── jin10_websocket.py     # 金十数据 WebSocket
│   └── generic_spider.py      # 通用爬虫（证券报等）
├── pipeline/                  # 数据工程管线
│   ├── cleaner.py             # 文本清洗
│   ├── ner.py                 # 实体识别
│   ├── dedup.py               # 去重逻辑
│   ├── classifier.py          # 行业分类
│   └── normalizer.py          # 标准化输出
├── models/                    # 模型推理
│   ├── finbert2_inference.py  # FinBERT2 情感分类（主力）
│   ├── chatglm_inference.py   # ChatGLM2-6B 深度分析
│   └── model_manager.py       # 模型加载与管理
├── analytics/                 # 分析指标
│   ├── sentiment_stats.py     # 情感占比统计
│   ├── keyword_extractor.py   # 关键词提取
│   ├── topic_cluster.py       # 主题聚类
│   ├── sector_ranking.py      # 板块情感排名
│   ├── time_series.py         # 情感时序分析
│   ├── anomaly_detector.py    # 异常事件检测
│   └── backtest.py            # 回测验证
├── push/                      # 推送服务
│   ├── serverchan.py          # Server酱（紧急预警）
│   ├── pushplus.py            # PushPlus（定时报告）
│   └── templates.py           # 推送消息模板
├── dashboard/                 # 可视化
│   ├── app.py                 # Streamlit 主应用
│   ├── pages/                 # 多页面
│   │   ├── realtime.py        # 实时监控页
│   │   ├── sector.py          # 板块分析页
│   │   ├── keywords.py        # 关键词分析页
│   │   └── backtest.py        # 回测报告页
│   └── components/            # 可复用组件
│       ├── charts.py          # 图表组件
│       └── sidebar.py         # 侧边栏筛选
├── storage/                   # 存储层
│   ├── redis_client.py        # Redis 连接与操作
│   ├── pg_client.py           # PostgreSQL 连接与操作
│   └── migrations/            # 数据库迁移脚本
│       └── 001_init.sql       # 初始化建表
├── scheduler/                 # 调度器
│   └── jobs.py                # APScheduler 定时任务定义
├── tests/                     # 测试
│   ├── test_collectors.py
│   ├── test_pipeline.py
│   ├── test_models.py
│   └── test_analytics.py
├── docker-compose.yml         # Docker 编排（Redis + PG + App）
├── Dockerfile                 # 应用容器镜像
├── requirements.txt           # Python 依赖
├── .env.example               # 环境变量模板
├── main.py                    # 主入口（启动所有服务）
└── PROJECT_WORKFLOW.md        # 本文档
```

---

## 参考资料

### 模型相关
- [FinBERT2 GitHub (valuesimplex)](https://github.com/valuesimplex/FinBERT)
- [FinBERT2-base HuggingFace](https://huggingface.co/valuesimplex-ai-lab/FinBERT2-base)
- [FinBERT2-large HuggingFace](https://huggingface.co/valuesimplex-ai-lab/FinBERT2-large)
- [FinBERT2 论文 (KDD '25)](https://arxiv.org/html/2506.06335v1)
- [FinGPT GitHub](https://github.com/AI4Finance-Foundation/FinGPT)
- [FinGPT HuggingFace Models](https://huggingface.co/FinGPT)
- [ChatGLM2-6B GitHub](https://github.com/THUDM/ChatGLM2-6B)

### 数据源相关
- [AKShare 文档](https://akshare.akfamily.xyz/)
- [Tushare Pro](https://tushare.pro/)

### 推送与基础设施
- [Server酱](https://sct.ftqq.com/)
- [PushPlus](https://www.pushplus.plus/)
- [SeetaCloud](https://www.seetacloud.com/)

### 论文
- [Instruct-FinGPT](https://arxiv.org/abs/2306.12659)
- [Data-centric FinGPT](https://arxiv.org/pdf/2307.10485)
- [Chinese Fine-Grained Financial Sentiment Analysis](https://arxiv.org/abs/2306.14096)
- [FinGPT Capabilities and Limitations Assessment](https://arxiv.org/html/2507.08015v1)
- [Golden Touchstone Bilingual Benchmark](https://arxiv.org/html/2411.06272)
