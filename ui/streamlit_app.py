"""Streamlit 聊天界面 — 智慧商城智能客服。

启动方式: streamlit run ui/streamlit_app.py
"""

from __future__ import annotations

import uuid

import httpx
import streamlit as st

# ---------------------------------------------------------------------------
# 页面配置
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="智慧商城 · 智能客服",
    page_icon="🏬",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# 自定义 CSS
# ---------------------------------------------------------------------------

st.markdown("""
<style>
/* 整体背景 */
.stApp {
    background-color: #f5f7fa;
}

/* 侧边栏 */
section[data-testid="stSidebar"] {
    background-color: #ffffff;
    border-right: 1px solid #e0e0e0;
}

/* 聊天消息容器 */
.chat-message {
    padding: 12px 16px;
    border-radius: 12px;
    margin-bottom: 10px;
    max-width: 85%;
    line-height: 1.6;
    font-size: 14px;
}

.user-message {
    background-color: #1a73e8;
    color: white;
    margin-left: auto;
    border-bottom-right-radius: 4px;
}

.assistant-message {
    background-color: #ffffff;
    color: #333333;
    border: 1px solid #e0e0e0;
    border-bottom-left-radius: 4px;
}

/* 来源引用 */
.source-ref {
    background-color: #f0f4f9;
    border-left: 3px solid #1a73e8;
    padding: 8px 12px;
    margin-top: 8px;
    font-size: 12px;
    color: #666;
    border-radius: 0 6px 6px 0;
}

/* 状态指示器 */
.status-indicator {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    margin-right: 6px;
}
.status-ok { background-color: #34a853; }
.status-warn { background-color: #fbbc04; }
.status-error { background-color: #ea4335; }

/* 标题区域 */
.main-title {
    text-align: center;
    padding: 10px 0 20px 0;
    border-bottom: 1px solid #e0e0e0;
    margin-bottom: 20px;
}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------

API_BASE_URL = "http://localhost:8000"


# ---------------------------------------------------------------------------
# 会话状态初始化
# ---------------------------------------------------------------------------

def init_session_state():
    """初始化 Streamlit session_state。"""
    if "sessions" not in st.session_state:
        st.session_state.sessions = {}
    if "current_session_id" not in st.session_state:
        new_id = str(uuid.uuid4())
        st.session_state.current_session_id = new_id
        st.session_state.sessions[new_id] = {
            "name": "新对话",
            "messages": [],
        }
    if "api_status" not in st.session_state:
        st.session_state.api_status = "unknown"


init_session_state()


# ---------------------------------------------------------------------------
# API 调用
# ---------------------------------------------------------------------------

def call_chat_api(message: str, session_id: str) -> dict:
    """调用后端同步聊天接口。"""
    try:
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{API_BASE_URL}/api/v1/chat",
                json={"session_id": session_id, "message": message, "stream": False},
            )
            resp.raise_for_status()
            return resp.json()
    except httpx.ConnectError:
        return {"message": "无法连接到后端服务，请确认 API 服务已启动。", "sources": []}
    except Exception as exc:
        return {"message": f"请求失败: {exc}", "sources": []}


def call_chat_stream(message: str, session_id: str):
    """调用后端 SSE 流式聊天接口，逐 token 返回。"""
    try:
        with httpx.Client(timeout=120.0) as client:
            with client.stream(
                "POST",
                f"{API_BASE_URL}/api/v1/chat/stream",
                json={"session_id": session_id, "message": message, "stream": True},
            ) as resp:
                buffer = ""
                for line in resp.iter_lines():
                    if line.startswith("data: "):
                        token = line[6:]
                        buffer += token
                        yield token
                    elif line.startswith("event: done"):
                        return
                    elif line.startswith("event: error"):
                        return
    except httpx.ConnectError:
        yield "无法连接到后端服务，请确认 API 服务已启动。"
    except Exception as exc:
        yield f"请求失败: {exc}"


def check_api_health() -> dict | None:
    """检查后端 API 健康状态。"""
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.get(f"{API_BASE_URL}/api/v1/health")
            resp.raise_for_status()
            return resp.json()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# 侧边栏
# ---------------------------------------------------------------------------

with st.sidebar:
    st.markdown("### 🏬 智慧商城 · 智能客服")
    st.markdown("---")

    # 会话管理
    st.markdown("#### 会话管理")

    if st.button("＋ 新建对话", use_container_width=True):
        new_id = str(uuid.uuid4())
        count = len(st.session_state.sessions) + 1
        st.session_state.sessions[new_id] = {
            "name": f"对话 {count}",
            "messages": [],
        }
        st.session_state.current_session_id = new_id
        st.rerun()

    # 会话列表
    if st.session_state.sessions:
        session_ids = list(st.session_state.sessions.keys())
        session_names = [
            st.session_state.sessions[sid]["name"] for sid in session_ids
        ]
        current_idx = (
            session_ids.index(st.session_state.current_session_id)
            if st.session_state.current_session_id in session_ids
            else 0
        )

        selected = st.selectbox(
            "切换会话",
            options=session_ids,
            format_func=lambda sid: st.session_state.sessions[sid]["name"],
            index=current_idx,
        )
        if selected != st.session_state.current_session_id:
            st.session_state.current_session_id = selected
            st.rerun()

    # 删除当前会话
    if len(st.session_state.sessions) > 1:
        if st.button("🗑 删除当前会话", use_container_width=True):
            del st.session_state.sessions[st.session_state.current_session_id]
            st.session_state.current_session_id = list(st.session_state.sessions.keys())[0]
            st.rerun()

    st.markdown("---")

    # 系统状态
    st.markdown("#### 系统状态")
    health = check_api_health()
    if health:
        status = health.get("status", "unknown")
        version = health.get("version", "?")
        if status == "healthy":
            st.success(f"API 服务正常 (v{version})")
        else:
            st.warning(f"API 服务降级 (v{version})")

        components = health.get("components", {})
        if components.get("tools", {}).get("names"):
            tool_names = components["tools"]["names"]
            st.caption(f"已注册工具: {', '.join(tool_names)}")
    else:
        st.error("API 服务未连接")
        st.caption(f"请确认服务已启动: {API_BASE_URL}")

    st.markdown("---")

    # 使用流式模式开关
    use_stream = st.toggle("流式输出", value=True)

    st.markdown("---")
    st.caption("Powered by HyperGraphRAG")


# ---------------------------------------------------------------------------
# 主聊天区域
# ---------------------------------------------------------------------------

st.markdown(
    '<div class="main-title"><h2>🏬 智慧商城 · 智能客服</h2>'
    "<p>您好！我是智慧商城的 AI 客服助手，可以帮您查询订单、商品信息、库存、物流，还能处理退款申请。</p></div>",
    unsafe_allow_html=True,
)

current_sid = st.session_state.current_session_id
current_session = st.session_state.sessions[current_sid]
messages = current_session["messages"]

# 显示历史消息
for msg in messages:
    role = msg["role"]
    with st.chat_message(role):
        st.markdown(msg["content"])
        # 显示来源引用
        if role == "assistant" and msg.get("sources"):
            with st.expander("📚 参考来源", expanded=False):
                for i, src in enumerate(msg["sources"], 1):
                    title = src.get("title", src.get("metadata", {}).get("title", f"来源 {i}"))
                    snippet = src.get("content", src.get("text", ""))[:200]
                    st.markdown(
                        f'<div class="source-ref"><strong>{title}</strong><br/>{snippet}...</div>',
                        unsafe_allow_html=True,
                    )

# 输入框
if prompt := st.chat_input("请输入您的问题..."):
    # 显示用户消息
    messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    # 调用 API
    with st.chat_message("assistant"):
        if use_stream:
            response_placeholder = st.empty()
            full_response = ""
            for token in call_chat_stream(prompt, current_sid):
                full_response += token
                response_placeholder.markdown(full_response + "▌")
            response_placeholder.markdown(full_response)
            messages.append({"role": "assistant", "content": full_response, "sources": []})
        else:
            with st.spinner("思考中..."):
                result = call_chat_api(prompt, current_sid)
            response_text = result.get("message", "")
            sources = result.get("sources", [])
            st.markdown(response_text)
            if sources:
                with st.expander("📚 参考来源", expanded=False):
                    for i, src in enumerate(sources, 1):
                        title = src.get("title", f"来源 {i}")
                        snippet = src.get("content", src.get("text", ""))[:200]
                        st.markdown(
                            f'<div class="source-ref"><strong>{title}</strong><br/>{snippet}...</div>',
                            unsafe_allow_html=True,
                        )
            messages.append({"role": "assistant", "content": response_text, "sources": sources})

    # 自动更新会话名称（用第一条消息）
    if len(messages) == 2 and current_session["name"].startswith("新对话") or current_session["name"].startswith("对话"):
        current_session["name"] = prompt[:20] + ("..." if len(prompt) > 20 else "")
