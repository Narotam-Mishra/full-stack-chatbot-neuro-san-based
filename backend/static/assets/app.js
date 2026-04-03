(function () {
  const thread = document.getElementById("thread");
  const form = document.getElementById("composer");
  const input = document.getElementById("msg");
  const sendBtn = document.getElementById("send");
  const newChatBtn = document.getElementById("newChat");

  let conversationId = null;

  function appendBubble(role, text, isError) {
    const div = document.createElement("div");
    div.className = "bubble " + (isError ? "error" : role);
    const meta = document.createElement("span");
    meta.className = "meta";
    meta.textContent = role === "user" ? "You" : isError ? "Error" : "Assistant";
    div.appendChild(meta);
    div.appendChild(document.createTextNode(text));
    thread.appendChild(div);
    thread.scrollTop = thread.scrollHeight;
  }

  async function sendMessage(text) {
    sendBtn.disabled = true;
    try {
      const body = { message: text };
      if (conversationId) body.conversation_id = conversationId;

      const res = await fetch("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });

      const data = await res.json().catch(() => ({}));

      if (!res.ok) {
        appendBubble("bot", data.detail || res.statusText || "Request failed", true);
        return;
      }

      conversationId = data.conversation_id || conversationId;

      if (data.error) {
        appendBubble("bot", data.error, true);
        return;
      }
      appendBubble("bot", data.reply || "(empty reply)", false);
    } catch (e) {
      appendBubble("bot", String(e.message || e), true);
    } finally {
      sendBtn.disabled = false;
    }
  }

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    const text = input.value.trim();
    if (!text) return;
    appendBubble("user", text, false);
    input.value = "";
    sendMessage(text);
  });

  newChatBtn.addEventListener("click", function () {
    conversationId = null;
    thread.innerHTML = "";
    appendBubble(
      "bot",
      "Started a new conversation. Ask a question about policies, payments, or your account.",
      false
    );
  });

  appendBubble(
    "bot",
    "Hi — ask me about premiums, receipts, claims, or your customer portal.",
    false
  );
})();
