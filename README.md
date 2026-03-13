# SmartMall 智慧商城 · 智能客服 Agent

> 基于 **HyperGraphRAG** 架构的企业级智能客服系统 —— 将结构化知识超图与传统向量检索深度融合，为大型智慧商城提供精准、可溯源的对话式客服体验。

---

## 系统架构

```
┌──────────────────────────────────────────────────────────────┐
│                      Streamlit Chat UI                       │
│                   (SSE 流式 · 来源引用)                       │
└──────────────────────┬───────────────────────────────────────┘
                       │ HTTP / SSE
┌──────────────────────▼───────────────────────────────────────┐
│                     FastAPI Gateway                           │
│        (CORS · 限流 · 请求日志 · 全局异常处理)                 │
├──────────────────────┬───────────────────────────────────────┤
│                      │                                       │
│  ┌───────────────────▼────────────────────────────────────┐  │
│  │              LangGraph StateGraph 工作流                │  │
│  │                                                        │  │
│  │  guard_rail_in ──► intent_classifier ──►┐              │  │
│  │                                         │              │  │
│  │        ┌──── query_analyzer ◄───────────┤              │  │
│  │        │          │                     │              │  │
│  │        │  knowledge_retriever           ├─ tool_executor│  │
│  │        │          │                     │              │  │
│  │        │          ▼                     ├─ human_escort│  │
│  │        └──► response_generator ◄────────┘              │  │
│  │                   │                                    │  │
│  │            guard_rail_out ──► END                       │  │
│  └────────────────────────────────────────────────────────┘  │
│                      │                                       │
│  ┌───────────────────▼────────────────────────────────────┐  │
│  │            HyperGraphRAG 双路径混合检索                  │  │
│  │                                                        │  │
│  │  路径1 (结构化)         路径2 (语义化)                   │  │
│  │  实体锚定              多查询改写                        │  │
│  │   → 超边扩展            → 并行向量检索                   │  │
│  │    → 语义过滤            → RRF 融合                     │  │
│  │                                                        │  │
│  │           ──── 二次 RRF 融合 ────                       │  │
│  └──────┬───────────────────────────┬─────────────────────┘  │
│         │                           │                        │
│  ┌──────▼──────────┐  ┌─────────────▼──────────────────┐     │
│  │  超图存储引擎     │  │      ChromaDB 向量存储          │     │
│  │  (二部图·JSON)   │  │  (9 集合 = 3类目 × 3内容类型)   │     │
│  └─────────────────┘  └────────────────────────────────┘     │
└──────────────────────────────────────────────────────────────┘
```

## 核心创新: HyperGraphRAG

传统 RAG 仅依赖向量相似度检索，无法捕捉实体间的结构化关系。HyperGraphRAG 通过以下机制增强检索质量：

| 维度 | 传统 RAG | HyperGraphRAG |
|------|---------|---------------|
| 检索方式 | 向量相似度 | 双路径融合 (结构化 + 语义) |
| 知识表示 | 扁平文档块 | 超图 (N-ary 关系) + 向量 |
| 关系建模 | 无 | 10 种超边关系类型 |
| 可溯源性 | 文档级 | 实体→关系→文档 三层溯源 |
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

```
用户输入 → guard_rail_in → intent_classifier
                                    │
                ┌───────────────────┼───────────────────┐
                ▼                   ▼                   ▼
         query_analyzer      tool_executor      human_escalation
                │                   │                   │
         knowledge_retriever        │                  END
                │                   │
                └───────┬───────────┘
                        ▼
                response_generator → guard_rail_out → END
```

**7 种用户意图**:
- `product_consult` — 商品咨询 → 知识检索
- `order_query` — 订单查询 → 工具调用
- `complaint` — 投诉处理 → 工具调用 / 人工升级
- `comparison` — 商品对比 → 知识检索
- `recommendation` — 商品推荐 → 知识检索
- `chitchat` — 闲聊 → 直接回复
- `other` — 其他 → 直接回复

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

## 项目统计

- **Python 文件**: 61 个
- **代码行数**: ~7000 行
- **商品类目**: 3 个 (手机/笔记本/家电)
- **示例数据**: 9 个商品文档
- **ChromaDB 集合**: 9 个 (3 类目 × 3 内容类型)
- **超图实体类型**: 9 种
- **超边关系类型**: 10 种
- **工作流节点**: 7 个
- **业务工具**: 5 个
- **API 接口**: 7 个

## License

MIT
