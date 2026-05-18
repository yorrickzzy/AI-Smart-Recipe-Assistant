import json
from uuid import uuid4

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from ai_chief import ask_agent, clear_thread_messages, get_thread_messages, stream_agent


router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    thread_id: str | None = None
    message: str = ""
    ingredients: str = ""
    imageUrl: str | None = None
    image_url: str | None = None


def build_prompt(payload: ChatRequest) -> str:
    parts = []
    if payload.message.strip():
        if payload.thread_id and not get_image_url(payload):
            parts.append(
                "这是对本会话已有食谱推荐的追问。"
                "请基于上文直接回答，不要重新分析图片，也不要重新生成完整推荐列表。\n"
                f"用户追问：{payload.message.strip()}"
            )
        else:
            parts.append(payload.message.strip())
    if payload.ingredients.strip():
        parts.append(f"食材清单：{payload.ingredients.strip()}")
    if get_image_url(payload):
        parts.append("用户上传了食材图片。请先识别图片中可见的食材，再给出食谱建议。")

    return "\n".join(parts) or "请根据用户上传的食材图片生成食谱建议。"


def get_image_url(payload: ChatRequest) -> str | None:
    return payload.imageUrl or payload.image_url


class ChatResponse(BaseModel):
    thread_id: str
    answer: str


@router.post("", response_model=ChatResponse)
def chat(payload: ChatRequest) -> ChatResponse:
    thread_id = payload.thread_id or uuid4().hex
    prompt = build_prompt(payload)

    answer = ask_agent(prompt, thread_id=thread_id, image_url=get_image_url(payload))
    return ChatResponse(thread_id=thread_id, answer=answer)


@router.post("/stream")
def chat_stream(payload: ChatRequest) -> StreamingResponse:
    """流式对话接口。"""
    thread_id = payload.thread_id or uuid4().hex
    prompt = build_prompt(payload)

    def event_stream():
        yield f"event: thread\ndata: {json.dumps({'thread_id': thread_id})}\n\n"
        try:
            for content in stream_agent(
                prompt,
                thread_id=thread_id,
                image_url=get_image_url(payload),
            ):
                data = json.dumps({"content": content}, ensure_ascii=False)
                yield f"data: {data}\n\n"
            yield "event: done\ndata: [DONE]\n\n"
        except Exception as exc:
            data = json.dumps({"error": str(exc)}, ensure_ascii=False)
            yield f"event: error\ndata: {data}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.get("/messages")
def get_chat_messages(thread_id: str) -> dict[str, list[dict[str, str]]]:
    """获取历史消息。"""
    return {"messages": get_thread_messages(thread_id)}


@router.delete("/messages")
def clear_chat_messages(thread_id: str) -> dict[str, bool]:
    """清空历史消息。"""
    clear_thread_messages(thread_id)
    return {"ok": True}
