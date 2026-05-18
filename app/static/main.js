const imageInput = document.querySelector("#imageInput");
const preview = document.querySelector("#preview");
const ingredients = document.querySelector("#ingredients");
const submitBtn = document.querySelector("#submitBtn");
const newChatBtn = document.querySelector("#newChatBtn");
const statusText = document.querySelector("#status");
const result = document.querySelector("#result");

let selectedFile = null;
let imageNeedsUpload = false;
let currentThreadId = localStorage.getItem("recipeThreadId");
let hasConversation = Boolean(currentThreadId);

if (hasConversation) {
  submitBtn.textContent = "发送追问";
}

imageInput.addEventListener("change", () => {
  selectedFile = imageInput.files?.[0] ?? null;
  if (!selectedFile) return;

  imageNeedsUpload = true;
  preview.src = URL.createObjectURL(selectedFile);
  preview.style.display = "block";
});

async function uploadToOss(file) {
  const presignResponse = await fetch("/api/v1/oss/presign", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ filename: file.name }),
  });

  if (!presignResponse.ok) {
    throw new Error(await presignResponse.text());
  }

  const presign = await presignResponse.json();
  const uploadResponse = await fetch(presign.uploadUrl, {
    method: "PUT",
    headers: { "Content-Type": presign.contentType },
    body: file,
  });

  if (!uploadResponse.ok) {
    throw new Error("图片上传 OSS 失败");
  }

  return presign.accessUrl;
}

function appendLine(text) {
  if (!hasConversation && result.textContent.includes("上传图片或输入食材后")) {
    result.textContent = "";
  }
  result.textContent += `${text}\n\n`;
  result.scrollTop = result.scrollHeight;
}

function parseSseEvent(rawEvent) {
  const event = { type: "message", data: "" };
  for (const line of rawEvent.split("\n")) {
    if (line.startsWith("event:")) {
      event.type = line.slice(6).trim();
    }
    if (line.startsWith("data:")) {
      event.data += line.slice(5).trim();
    }
  }
  return event;
}

async function streamChat(payload) {
  const response = await fetch("/api/v1/chat/stream", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });

  if (!response.ok || !response.body) {
    throw new Error(await response.text());
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    const events = buffer.split("\n\n");
    buffer = events.pop() ?? "";

    for (const rawEvent of events) {
      if (!rawEvent.trim()) continue;

      const event = parseSseEvent(rawEvent);
      if (event.type === "thread") {
        const data = JSON.parse(event.data);
        currentThreadId = data.thread_id;
        localStorage.setItem("recipeThreadId", currentThreadId);
        hasConversation = true;
        submitBtn.textContent = "发送追问";
        continue;
      }
      if (event.type === "done") {
        continue;
      }
      if (event.type === "error") {
        const data = JSON.parse(event.data);
        throw new Error(data.error);
      }

      const data = JSON.parse(event.data);
      result.textContent += data.content ?? "";
      result.scrollTop = result.scrollHeight;
    }
  }
}

submitBtn.addEventListener("click", async () => {
  submitBtn.disabled = true;
  newChatBtn.disabled = true;

  try {
    let imageUrl = null;
    const message = ingredients.value.trim();

    if (selectedFile && imageNeedsUpload) {
      statusText.textContent = "正在上传图片...";
      imageUrl = await uploadToOss(selectedFile);
      imageNeedsUpload = false;
    }

    if (message) {
      appendLine(`你：${message}`);
    }

    appendLine("助手：");
    statusText.textContent = "正在生成食谱...";
    await streamChat({
      thread_id: currentThreadId,
      message,
      imageUrl,
    });

    ingredients.value = "";
    statusText.textContent = "完成";
  } catch (error) {
    statusText.textContent = "出错了";
    appendLine(error instanceof Error ? error.message : String(error));
  } finally {
    submitBtn.disabled = false;
    newChatBtn.disabled = false;
  }
});

newChatBtn.addEventListener("click", async () => {
  localStorage.removeItem("recipeThreadId");
  currentThreadId = null;
  hasConversation = false;
  selectedFile = null;
  imageNeedsUpload = false;
  imageInput.value = "";
  preview.removeAttribute("src");
  preview.style.display = "none";
  ingredients.value = "";
  result.textContent = "上传图片或输入食材后，结果会显示在这里。";
  statusText.textContent = "已开启新会话";
  submitBtn.textContent = "生成食谱建议";
});
