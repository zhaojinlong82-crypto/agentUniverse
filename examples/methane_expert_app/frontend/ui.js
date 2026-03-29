const askBtn = document.getElementById("askBtn");
const questionEl = document.getElementById("question");
const answerEl = document.getElementById("answer");
const rawEl = document.getElementById("raw");
const sessionIdEl = document.getElementById("sessionId");

for (const chip of document.querySelectorAll(".chip")) {
  chip.addEventListener("click", () => {
    questionEl.value = chip.dataset.q || "";
    questionEl.focus();
  });
}

function parseServicePayload(responseJson) {
  const payload = responseJson?.result;
  if (typeof payload === "string") {
    try {
      return JSON.parse(payload);
    } catch (_) {
      return { output: payload };
    }
  }
  return payload || {};
}

async function askQuestion() {
  const input = questionEl.value.trim();
  const sessionId = sessionIdEl.value.trim() || "methane-ui-session";
  if (!input) {
    return;
  }

  askBtn.disabled = true;
  askBtn.textContent = "处理中...";
  answerEl.textContent = "正在请求服务...";
  rawEl.textContent = "";

  try {
    const res = await fetch("/service_run", {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        service_id: "methane_peer_service",
        params: {
          input,
          session_id: sessionId
        }
      })
    });

    const json = await res.json();
    rawEl.textContent = JSON.stringify(json, null, 2);

    if (!json.success) {
      answerEl.textContent = `请求失败: ${json.message || "unknown error"}`;
      return;
    }

    const payload = parseServicePayload(json);
    answerEl.textContent = payload.output || JSON.stringify(payload, null, 2);
  } catch (err) {
    answerEl.textContent = `请求异常: ${err}`;
  } finally {
    askBtn.disabled = false;
    askBtn.textContent = "发送问题";
  }
}

askBtn.addEventListener("click", askQuestion);
questionEl.addEventListener("keydown", (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
    askQuestion();
  }
});
