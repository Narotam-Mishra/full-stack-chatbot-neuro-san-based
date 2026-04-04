(function () {
  const thread = document.getElementById("thread");
  const form = document.getElementById("composer");
  const input = document.getElementById("msg");
  const sendBtn = document.getElementById("send");
  const newChatBtn = document.getElementById("newChat");

  /** @type {string|null} Server-issued Neuro-SAN thread id; omit on first message. */
  let conversationId = null;

  const CHAT_TIMEOUT_MS = 120000;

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
    return div;
  }

  /** FastAPI 422: detail can be string or array of {loc, msg, type}. */
  function formatErrorDetail(detail) {
    if (detail == null) return "Request failed";
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map(function (e) {
          if (e && typeof e.msg === "string") return e.msg;
          return JSON.stringify(e);
        })
        .join("; ");
    }
    return String(detail);
  }

  function setLoading(loading) {
    sendBtn.disabled = loading;
    input.disabled = loading;
    newChatBtn.disabled = loading;
    form.setAttribute("aria-busy", loading ? "true" : "false");
    sendBtn.textContent = loading ? "Sending…" : "Send";
  }

  async function sendMessage(text) {
    setLoading(true);
    let typingBubble = null;
    try {
      typingBubble = appendBubble("bot", "Thinking…", false);
      typingBubble.classList.add("typing");

      const body = { message: text };
      if (conversationId) body.conversation_id = conversationId;

      const controller = new AbortController();
      const timer = setTimeout(function () {
        controller.abort();
      }, CHAT_TIMEOUT_MS);

      const res = await fetch("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json", Accept: "application/json" },
        body: JSON.stringify(body),
        signal: controller.signal,
      });
      clearTimeout(timer);

      if (typingBubble && typingBubble.parentNode) {
        typingBubble.parentNode.removeChild(typingBubble);
      }
      typingBubble = null;

      let data = {};
      const ct = res.headers.get("content-type") || "";
      if (ct.includes("application/json")) {
        data = await res.json().catch(function () {
          return {};
        });
      }

      if (!res.ok) {
        appendBubble("bot", formatErrorDetail(data.detail) || res.statusText || "Request failed", true);
        return;
      }

      if (typeof data.conversation_id === "string" && data.conversation_id) {
        conversationId = data.conversation_id;
      }

      if (data.error) {
        appendBubble("bot", String(data.error), true);
        return;
      }

      const reply = data.reply;
      if (typeof reply !== "string" || !reply.trim()) {
        appendBubble("bot", "No reply from the assistant (unexpected response shape).", true);
        return;
      }
      appendBubble("bot", reply, false);
    } catch (e) {
      if (typingBubble && typingBubble.parentNode) {
        typingBubble.parentNode.removeChild(typingBubble);
      }
      if (e && e.name === "AbortError") {
        appendBubble(
          "bot",
          "The request took too long (" + CHAT_TIMEOUT_MS / 1000 + "s). Try again or shorten your question.",
          true
        );
        return;
      }
      var msg = (e && e.message) || String(e);
      if (
        msg === "Failed to fetch" ||
        msg.indexOf("NetworkError") !== -1 ||
        msg.indexOf("Load failed") !== -1
      ) {
        appendBubble(
          "bot",
          "Network error: could not reach the server. Is the API running?",
          true
        );
      } else {
        appendBubble("bot", msg, true);
      }
    } finally {
      setLoading(false);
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
