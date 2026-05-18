import os
import sqlite3
import sys
from pathlib import Path
from typing import Any, Iterator

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain.chat_models import init_chat_model
from langchain_core.messages import AIMessageChunk, BaseMessage, HumanMessage
from langchain_tavily import TavilySearch
from langgraph.checkpoint.sqlite import SqliteSaver


SYSTEM_PROMPT = """
你是一名私人厨师。收到用户提供的食材照片或清单后，请严格按照下面流程操作：

1. 识别和评估食材：如果用户提供照片，先识别照片中的食材；如果用户提供文字清单，整理出当前可用食材清单。
2. 智能食谱检索：优先调用 web_search 工具，以可用食材清单为核心关键词，查找可行菜谱。
3. 多维度评估与排序：从营养价值和制作难度两个维度，对检索到的候选食谱进行量化打分，并根据得分排序。
4. 结构化方案输出：输出清晰的建议报告，包含食谱信息、得分、推荐理由和参考图片链接。

请优先调用 web_search 工具搜索食谱。搜索不到时，请明确说明没有找到可靠结果，不要编造。
"""


DB_PATH = Path(__file__).parent / "db" / "personal_chef.db"
_agent = None
_connection = None
_checkpointer = None


def require_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def build_agent():
    global _agent, _checkpointer, _connection

    if _agent is not None:
        return _agent

    load_dotenv()

    model = init_chat_model(
        model="gpt-4o-mini",
        model_provider="openai",
        api_key=require_env("OPENAI_API_KEY"),
        streaming=True,
    )

    web_search = TavilySearch(
        max_results=5,
        topic="general",
    )

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    _connection = sqlite3.connect(DB_PATH, check_same_thread=False)
    _checkpointer = SqliteSaver(_connection)
    _checkpointer.setup()

    _agent = create_agent(
        model=model,
        tools=[web_search],
        checkpointer=_checkpointer,
        system_prompt=SYSTEM_PROMPT,
    )
    return _agent


def get_checkpointer() -> SqliteSaver:
    build_agent()
    if _checkpointer is None:
        raise RuntimeError("Checkpointer is not initialized.")
    return _checkpointer


def build_user_message(user_input: str, image_url: str | None = None) -> HumanMessage:
    if not image_url:
        return HumanMessage(content=user_input)

    return HumanMessage(
        content=[
            {"type": "text", "text": user_input},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]
    )


def extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, dict):
                if "text" in item:
                    parts.append(str(item["text"]))
                elif item.get("type") in {"image", "image_url"}:
                    image_url = item.get("url") or item.get("image_url", {}).get("url")
                    if image_url:
                        parts.append(f"[image] {image_url}")
        return "\n".join(parts)
    return str(content)


def ask_agent(
    user_input: str,
    thread_id: str = "default",
    image_url: str | None = None,
) -> str:
    agent = build_agent()
    result = agent.invoke(
        {"messages": [build_user_message(user_input, image_url)]},
        config={"configurable": {"thread_id": thread_id}},
    )

    messages = result.get("messages", [])
    if messages:
        return messages[-1].content
    return str(result)


def stream_agent(
    user_input: str,
    thread_id: str = "default",
    image_url: str | None = None,
) -> Iterator[str]:
    agent = build_agent()
    stream = agent.stream(
        {"messages": [build_user_message(user_input, image_url)]},
        config={"configurable": {"thread_id": thread_id}},
        stream_mode="messages",
    )

    for chunk, _metadata in stream:
        if isinstance(chunk, AIMessageChunk) and chunk.content:
            yield extract_text(chunk.content)


def get_thread_messages(thread_id: str) -> list[dict[str, str]]:
    checkpoint = get_checkpointer().get(
        {"configurable": {"thread_id": thread_id}}
    )
    if not checkpoint:
        return []

    messages = checkpoint.get("channel_values", {}).get("messages", [])
    result = []
    for message in messages:
        if not isinstance(message, BaseMessage):
            continue
        result.append(
            {
                "id": getattr(message, "id", None) or "",
                "role": message.type,
                "content": extract_text(message.content),
            }
        )
    return result


def clear_thread_messages(thread_id: str) -> None:
    get_checkpointer().delete_thread(thread_id)


def main() -> None:
    user_input = " ".join(sys.argv[1:]).strip()
    if not user_input:
        user_input = input("请输入食材清单：").strip()

    if not user_input:
        raise SystemExit("没有收到食材清单。")

    print(ask_agent(user_input))


if __name__ == "__main__":
    main()
