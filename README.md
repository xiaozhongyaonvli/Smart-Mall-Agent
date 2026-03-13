# SmartMall 智慧商城 · 智能客服 Agent

> 基于 **HyperGraphRAG** 架构的企业级智能客服系统 —— 将结构化知识超图与传统向量检索深度融合，为大型智慧商城提供精准、可溯源的对话式客服体验。

---

## 系统架构

系统采用分层架构设计，自上而下分为四层：

**表现层** — Streamlit 聊天界面，支持 SSE 流式输出与来源引用展示，通过 HTTP 与后端通信。

**网关层** — FastAPI 服务网关，承担 CORS 跨域、令牌桶限流、请求日志记录及统一异常处理（错误码 1xxx-7xxx），对外暴露聊天、知识管理、健康检查三组 RESTful API。

**Agent 层** — 基于 LangGraph StateGraph 构建的 7 节点状态机工作流。用户消息首先经过输入安全护栏，然后由意图分类器识别为 7 种意图之一，再根据意图分发到三条处理支线：知识检索支线（查询改写 → HyperGraphRAG 双路径检索）、工具调用支线（订单/库存/商品/退款/物流 5 种业务工具）、人工升级支线。三条支线的结果最终汇聚到回复生成节点，经输出安全护栏后返回用户。

**知识层** — 系统的核心创新所在，由两个存储引擎和一套双路径检索机制组成：
- **超图存储引擎**：基于二部图表示的内存超图，支持 9 种实体类型、10 种 N-ary 超边关系，提供 BFS/DFS 遍历、最短路径、子图提取等图算法能力，JSON 持久化，按商品类目物理隔离。
- **ChromaDB 向量存储**：9 个独立集合（3 商品类目 × 3 内容类型），提供 CRUD 与跨集合语义检索。
- **双路径检索融合**：路径 1（结构化）从向量检索锚定实体出发，沿超边遍历扩展子图，再经语义重排过滤；路径 2（语义化）通过 LLM 多查询改写后并行向量检索，以 RRF 融合排序。HYBRID 模式下两条路径并行执行，结果经二次 RRF 融合后返回。

此外，知识构建管道负责端到端的离线知识处理：多格式文档加载 → 递归分块 → LLM N-ary 关系抽取 → 实体消歧合并 → 超图与向量双写入库，并通过 APScheduler 支持定时全量重建与增量更新。

## 核心创新: HyperGraphRAG

传统 RAG 仅依赖向量相似度检索，无法捕捉实体间的结构化关系。HyperGraphRAG 通过以下机制增强检索质量：

| 维度 | 传统 RAG | HyperGraphRAG |
|------|---------|---------------|
| 检索方式 | 向量相似度 | 双路径融合 (结构化 + 语义) |
| 知识表示 | 扁平文档块 | 超图 (N-ary 关系) + 向量 |
| 关系建模 | 无 | 10 种超边关系类型 |
| 可溯源性 | 文档级 | 实体 → 关系 → 文档 三层溯源 |
| 跨实体推理 | 不支持 | BFS/DFS 图遍历 |

### 超图数据模型

- **9 种实体类型**: product, brand, spec, feature, price_range, component, use_case, warranty, promotion
- **10 种超边关系**: has_spec, competes_with, compatible_with, priced_at, belongs_to, suits_for, reviewed_as, bundled_with, compared_on, promoted_in
- **存储**: 二部图内存索引 + JSON 持久化，按类目物理隔离

## 目录结构

```
smartmall-agent/
├── pyproject.toml                       # 项目依赖与工具链配置
├── .env.example                         # 环境变量模板
├── main.py                              # CLI 入口 (api/ui/build-index/all)
├── config/
│   ├── settings.py                      # Pydantic Settings 多环境配置
│   └── prompts/                         # 4 个 Prompt 模板
├── core/
│   ├── llm_provider.py                  # 多 Provider LLM 工厂 (OpenAI/Azure/Local)
│   ├── embeddings.py                    # Embedding 封装
│   └── exceptions.py                    # 错误码异常体系 (1xxx-7xxx)
├── models/
│   ├── enums.py                         # 业务枚举 (意图/类目/实体/关系)
│   ├── entities.py                      # HyperEntity 超图实体模型
│   ├── hyperedges.py                    # HyperEdge 超边模型
│   ├── state.py                         # LangGraph AgentState
│   └── schemas.py                       # API 请求/响应模型
├── knowledge/
│   ├── hypergraph/
│   │   ├── graph_store.py               # 超图存储引擎 (二部图·线程安全)
│   │   └── traversal.py                 # BFS/DFS 遍历·最短路径·子图提取
│   ├── vector/
│   │   ├── chroma_client.py             # ChromaDB 客户端 (单例)
│   │   ├── collection_manager.py        # 9 集合生命周期管理
│   │   └── vector_store.py              # 向量 CRUD + 跨集合检索
│   ├── retrieval/
│   │   ├── path_structured.py           # 路径1: 实体锚定→图遍历→语义过滤
│   │   ├── path_semantic.py             # 路径2: 多查询改写→并行检索→RRF
│   │   └── fusion.py                    # 双路径 HYBRID 融合
│   └── pipeline/
│       ├── document_loader.py           # 多格式文档加载 (md/txt/json)
│       ├── chunker.py                   # 递归分块 + 上下文重叠
│       ├── relation_extractor.py        # LLM N-ary 关系抽取
│       ├── entity_resolver.py           # 实体消歧合并
│       ├── index_builder.py             # 端到端索引构建管道
│       └── scheduler.py                 # APScheduler 定时任务
├── graph/
│   ├── workflow.py                      # LangGraph StateGraph 编排
│   ├── nodes/                           # 7 个工作流节点
│   └── edges/routing.py                 # 3 个条件路由函数
├── tools/                               # 5 个业务工具 (订单/库存/商品/退款/物流)
├── api/
│   ├── main.py                          # FastAPI 入口
│   ├── middleware.py                    # 请求日志 + 令牌桶限流
│   ├── mock_services.py                 # 模拟后端微服务
│   └── routes/                          # 聊天/知识管理/健康检查
├── ui/streamlit_app.py                  # Streamlit 聊天界面
└── data/raw/                            # 示例商品数据 (9 个 .md 文件)
```

## 快速开始

### 1. 环境准备

```bash
# 克隆项目
git clone <repository-url>
cd smartmall-agent

# 创建虚拟环境
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 安装依赖
pip install -e ".[dev]"
```

### 2. 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 填入你的 OpenAI API Key
```

### 3. 构建知识索引

```bash
python main.py --mode build-index
```

### 4. 启动服务

```bash
# 仅启动 API
python main.py --mode api

# 仅启动 UI
python main.py --mode ui

# 同时启动 API + UI
python main.py --mode all
```

### 5. 访问

- **API 文档**: http://localhost:8000/docs
- **聊天界面**: http://localhost:8501

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/api/v1/chat` | 同步聊天 |
| POST | `/api/v1/chat/stream` | SSE 流式聊天 |
| GET | `/api/v1/chat/history/{session_id}` | 获取会话历史 |
| POST | `/api/v1/knowledge/upload` | 上传知识文档 |
| POST | `/api/v1/knowledge/rebuild/{category}` | 触发知识重建 |
| GET | `/api/v1/knowledge/stats` | 知识库统计 |
| GET | `/api/v1/health` | 健康检查 |

## LangGraph 工作流

工作流包含 7 个节点，通过 3 个条件路由函数实现意图驱动的动态分发：

**入口** — 用户消息首先进入 `guard_rail_in` 节点，执行敏感词检测、注入攻击识别和输入长度校验。若触发拦截则直接跳转生成拒绝回复；否则进入 `intent_classifier` 节点。

**意图分发** — `intent_classifier` 调用 LLM 将用户消息分类为 7 种意图之一，并输出置信度分数。路由函数 `route_by_intent` 据此分发：
- **商品咨询 / 对比 / 推荐** → `query_analyzer`（查询改写）→ `knowledge_retriever`（HyperGraphRAG 检索）
- **订单查询** → `tool_executor`（调用订单/物流等业务工具）
- **投诉** → 根据严重程度分流至 `tool_executor`（一般投诉）或 `human_escalation`（严重投诉）
- **闲聊 / 其他** → 直接进入 `response_generator`
- **置信度 < 0.6** → 兜底走知识检索路径

**回复生成** — 各支线结果汇入 `response_generator`，基于检索上下文和工具结果调用 LLM 生成最终回复，经 `guard_rail_out` 输出合规检查后返回。

## 错误码体系

| 范围 | 模块 | 示例 |
|------|------|------|
| 1xxx | LLM / Embedding | 1001 AI模型不可用 |
| 2xxx | 超图引擎 | 2001 实体未找到 |
| 3xxx | 向量存储 | 3001 向量服务异常 |
| 4xxx | 检索引擎 | 4001 知识检索失败 |
| 5xxx | 知识管道 | 5001 文档加载失败 |
| 6xxx | 业务工具 | 6001 工具调用失败 |
| 7xxx | 安全护栏 | 7001 请求被拦截 |

## 技术栈

| 层面 | 技术选型 |
|------|---------|
| LLM 框架 | LangChain + LangGraph |
| 向量数据库 | ChromaDB |
| 知识图谱 | 自研超图引擎 (二部图表示) |
| Web 框架 | FastAPI + Uvicorn |
| 前端 | Streamlit |
| 配置管理 | Pydantic Settings |
| 日志系统 | Loguru (分级文件+控制台) |
| 任务调度 | APScheduler |
| 重试机制 | Tenacity |

## License

MIT
