# AI Recipe Assistant

AI cooking assistant powered by FastAPI, LangChain, and Alibaba Cloud OSS.

## Run

```powershell
uv sync
uv run uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000

## Memory

The assistant uses a SQLite checkpoint database at `db/personal_chef.db`.
Pass the same `thread_id` to `/api/v1/chat` or `/api/v1/chat/stream` to continue a conversation with memory.

## Required .env

```env
OPENAI_API_KEY=your_openai_key
TAVILY_API_KEY=your_tavily_key

OSS_ACCESS_KEY_ID=your_aliyun_access_key_id
OSS_ACCESS_KEY_SECRET=your_aliyun_access_key_secret
OSS_REGION=cn-beijing
OSS_ENDPOINT=oss-cn-beijing.aliyuncs.com
OSS_BUCKET=your_bucket_name
```

Your OSS bucket also needs CORS enabled for browser uploads:

- allowed origins: `http://127.0.0.1:8000`, `http://localhost:8000`
- allowed methods: `PUT`, `GET`, `OPTIONS`
- allowed headers: `*`
