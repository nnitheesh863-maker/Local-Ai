(() => {
  const STORAGE_API_KEY = "qlattice_api_base_url";

  const state = {
    apiBaseUrl: resolveInitialApiUrl(),
    conversations: [],
    activeConversationId: null,
    activeMessages: [],
    searchQuery: "",
    isSending: false,
    health: null,
  };

  // DOM References
  const el = {
    loadingScreen: document.getElementById("loadingScreen"),
    loader3dCanvas: document.getElementById("loader3dCanvas"),
    loaderStatusText: document.getElementById("loaderStatusText"),
    loaderProgressBar: document.getElementById("loaderProgressBar"),
    skipLoaderBtn: document.getElementById("skipLoaderBtn"),
    chatStage: document.getElementById("chatStage"),
    sidebar: document.getElementById("sidebar"),
    sidebarScrim: document.getElementById("sidebarScrim"),
    openSidebarBtn: document.getElementById("openSidebarBtn"),
    closeSidebarBtn: document.getElementById("closeSidebarBtn"),
    newChatBtn: document.getElementById("newChatBtn"),
    searchChatsInput: document.getElementById("searchChatsInput"),
    threadCountBadge: document.getElementById("threadCountBadge"),
    conversationList: document.getElementById("conversationList"),
    storageBadge: document.getElementById("storageBadge"),
    quantBadge: document.getElementById("quantBadge"),
    activeChatTitle: document.getElementById("activeChatTitle"),
    activeChatMeta: document.getElementById("activeChatMeta"),
    refreshHealthBtn: document.getElementById("refreshHealthBtn"),
    healthDot: document.getElementById("healthDot"),
    healthText: document.getElementById("healthText"),
    chatScrollArea: document.getElementById("chatScrollArea"),
    emptyState: document.getElementById("emptyState"),
    messagesList: document.getElementById("messagesList"),
    errorBanner: document.getElementById("errorBanner"),
    errorBannerText: document.getElementById("errorBannerText"),
    dismissErrorBtn: document.getElementById("dismissErrorBtn"),
    toggleTuningBtn: document.getElementById("toggleTuningBtn"),
    tuningDrawer: document.getElementById("tuningDrawer"),
    maxTokensRange: document.getElementById("maxTokensRange"),
    maxTokensVal: document.getElementById("maxTokensVal"),
    temperatureRange: document.getElementById("temperatureRange"),
    temperatureVal: document.getElementById("temperatureVal"),
    systemPromptInput: document.getElementById("systemPromptInput"),
    chatForm: document.getElementById("chatForm"),
    promptInput: document.getElementById("promptInput"),
    sendBtn: document.getElementById("sendBtn"),
    endpointLabel: document.getElementById("endpointLabel"),
    openSettingsBtn: document.getElementById("openSettingsBtn"),
    settingsModal: document.getElementById("settingsModal"),
    closeSettingsBtn: document.getElementById("closeSettingsBtn"),
    apiBaseUrlInput: document.getElementById("apiBaseUrlInput"),
    testConnectionBtn: document.getElementById("testConnectionBtn"),
    resetEndpointBtn: document.getElementById("resetEndpointBtn"),
    saveEndpointBtn: document.getElementById("saveEndpointBtn"),
    connectionTestResult: document.getElementById("connectionTestResult"),
  };

  function resolveInitialApiUrl() {
    const saved = localStorage.getItem(STORAGE_API_KEY);
    if (saved && saved.trim()) return normalizeBaseUrl(saved);
    const configured =
      (window.APP_CONFIG && (window.APP_CONFIG.API_BASE_URL || window.APP_CONFIG.VITE_API_URL)) ||
      "http://127.0.0.1:8000";
    return normalizeBaseUrl(configured);
  }

  function normalizeBaseUrl(url) {
    return url.trim().replace(/\/+$/, "");
  }

  async function apiFetch(path, options = {}) {
    const url = `${state.apiBaseUrl}${path}`;
    const response = await fetch(url, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(options.headers || {}),
      },
    });
    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try {
        const errBody = await response.json();
        detail = errBody.detail || errBody.message || detail;
      } catch {
        // Ignore parse failure
      }
      throw new Error(detail);
    }
    return response.json();
  }

  function showError(msg) {
    el.errorBannerText.textContent = msg;
    el.errorBanner.hidden = false;
  }

  function hideError() {
    el.errorBanner.hidden = true;
  }

  function toggleSidebar(open) {
    el.sidebar.classList.toggle("is-open", open);
    el.sidebarScrim.hidden = !open;
  }

  function updateEndpointLabel() {
    el.endpointLabel.textContent = state.apiBaseUrl;
  }

  async function refreshHealth() {
    try {
      const data = await apiFetch("/health", { method: "GET" });
      state.health = data;

      el.healthDot.className = "pulse-dot";
      if (data.model_status === "ready") {
        el.healthDot.classList.add("pulse-dot--ready");
        el.healthText.textContent = "Model Ready";
      } else if (data.model_status === "loading" || data.model_status === "uninitialized") {
        el.healthDot.classList.add("pulse-dot--loading");
        el.healthText.textContent = "Warming Model...";
      } else if (data.model_status === "low_memory") {
        el.healthDot.classList.add("pulse-dot--error");
        el.healthText.textContent = "Low RAM (Needs 2GB)";
        if (data.detail && data.detail.error) {
          showError(data.detail.error);
        }
      } else {
        el.healthDot.classList.add("pulse-dot--error");
        el.healthText.textContent = "Model Error";
      }

      if (data.mongodb_connected) {
        el.storageBadge.textContent = "MongoDB";
        el.storageBadge.className = "status-tag status-tag--emerald";
      } else {
        el.storageBadge.textContent = "Memory";
        el.storageBadge.className = "status-tag status-tag--brass";
      }

      el.quantBadge.textContent = data.quantization_mode || "pending";
      return data;
    } catch {
      el.healthDot.className = "pulse-dot pulse-dot--error";
      el.healthText.textContent = "Backend Offline";
      el.storageBadge.textContent = "Offline";
      el.storageBadge.className = "status-tag status-tag--muted";
      el.quantBadge.textContent = "—";
      return null;
    }
  }

  async function loadConversations() {
    try {
      const items = await apiFetch("/api/conversations", { method: "GET" });
      state.conversations = Array.isArray(items) ? items : [];
      renderConversationList();
    } catch (err) {
      showError(`Could not reach backend (${state.apiBaseUrl}): ${err.message}`);
    }
  }

  async function selectConversation(conversationId) {
    hideError();
    try {
      const detail = await apiFetch(`/api/conversations/${conversationId}`, { method: "GET" });
      state.activeConversationId = detail.id;
      state.activeMessages = detail.messages || [];
      el.activeChatTitle.textContent = detail.title || "Conversation";
      el.activeChatMeta.textContent = `${detail.message_count} messages · Saved in ${
        state.health && state.health.mongodb_connected ? "MongoDB" : "Session Store"
      }`;
      if (detail.system_prompt) {
        el.systemPromptInput.value = detail.system_prompt;
      }
      renderConversationList();
      renderMessages();
      toggleSidebar(false);
    } catch (err) {
      showError(`Failed to load conversation: ${err.message}`);
    }
  }

  function startNewConversation() {
    hideError();
    state.activeConversationId = null;
    state.activeMessages = [];
    el.activeChatTitle.textContent = "New Conversation";
    el.activeChatMeta.textContent = "Persistent session · Qwen2.5-0.5B-Instruct";
    renderConversationList();
    renderMessages();
    toggleSidebar(false);
    el.promptInput.focus();
  }

  async function renameConversation(conv) {
    const nextTitle = window.prompt("Rename conversation:", conv.title);
    if (!nextTitle || !nextTitle.trim()) return;
    try {
      const updated = await apiFetch(`/api/conversations/${conv.id}`, {
        method: "PATCH",
        body: JSON.stringify({ title: nextTitle.trim() }),
      });
      state.conversations = state.conversations.map((item) =>
        item.id === conv.id ? updated : item
      );
      if (state.activeConversationId === conv.id) {
        el.activeChatTitle.textContent = updated.title;
      }
      renderConversationList();
    } catch (err) {
      showError(`Rename failed: ${err.message}`);
    }
  }

  async function deleteConversation(conv) {
    if (!window.confirm(`Delete "${conv.title}" permanently?`)) return;
    try {
      await apiFetch(`/api/conversations/${conv.id}`, { method: "DELETE" });
      state.conversations = state.conversations.filter((item) => item.id !== conv.id);
      if (state.activeConversationId === conv.id) {
        startNewConversation();
      } else {
        renderConversationList();
      }
    } catch (err) {
      showError(`Delete failed: ${err.message}`);
    }
  }

  function renderConversationList() {
    const q = state.searchQuery.trim().toLowerCase();
    const filtered = state.conversations.filter((conv) => {
      if (!q) return true;
      return (
        (conv.title || "").toLowerCase().includes(q) ||
        (conv.last_message_preview || "").toLowerCase().includes(q)
      );
    });

    el.threadCountBadge.textContent = String(state.conversations.length);
    el.conversationList.innerHTML = "";

    if (filtered.length === 0) {
      const empty = document.createElement("div");
      empty.className = "conversation-empty";
      empty.textContent = q
        ? "No conversations match your search."
        : "No saved chats yet. Ask a question to create your first MongoDB thread.";
      el.conversationList.appendChild(empty);
      return;
    }

    for (const conv of filtered) {
      const item = document.createElement("div");
      item.className = "conv-item";
      if (conv.id === state.activeConversationId) {
        item.classList.add("conv-item--active");
      }

      const body = document.createElement("div");
      body.className = "conv-item__body";

      const title = document.createElement("div");
      title.className = "conv-item__title";
      title.textContent = conv.title || "New Chat";

      const preview = document.createElement("div");
      preview.className = "conv-item__preview";
      preview.textContent = conv.last_message_preview || "Empty conversation";

      body.append(title, preview);

      const actions = document.createElement("div");
      actions.className = "conv-item__actions";

      const renameBtn = document.createElement("button");
      renameBtn.type = "button";
      renameBtn.className = "conv-action-btn";
      renameBtn.title = "Rename";
      renameBtn.innerHTML =
        '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>';
      renameBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        renameConversation(conv);
      });

      const deleteBtn = document.createElement("button");
      deleteBtn.type = "button";
      deleteBtn.className = "conv-action-btn conv-action-btn--danger";
      deleteBtn.title = "Delete";
      deleteBtn.innerHTML =
        '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/></svg>';
      deleteBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        deleteConversation(conv);
      });

      actions.append(renameBtn, deleteBtn);
      item.append(body, actions);
      item.addEventListener("click", () => selectConversation(conv.id));
      el.conversationList.appendChild(item);
    }
  }

  function escapeHtml(text) {
    return text
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatInlineMarkdown(text) {
    let html = escapeHtml(text);
    html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
    html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
    html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");
    return html;
  }

  function renderRichContent(container, rawText) {
    const segments = rawText.split(/```([a-zA-Z0-9_-]*)\r?\n([\s\S]*?)```/g);
    // segments pattern: [text, lang, code, text, lang, code, ...]
    for (let i = 0; i < segments.length; i += 3) {
      const prose = segments[i];
      if (prose && prose.trim()) {
        const blocks = prose.trim().split(/\n{2,}/);
        for (const block of blocks) {
          const lines = block.split("\n");
          const isList = lines.every((l) => /^[-*]\s+/.test(l.trim()));
          if (isList) {
            const ul = document.createElement("ul");
            for (const line of lines) {
              const li = document.createElement("li");
              li.innerHTML = formatInlineMarkdown(line.trim().replace(/^[-*]\s+/, ""));
              ul.appendChild(li);
            }
            container.appendChild(ul);
          } else {
            const p = document.createElement("p");
            p.innerHTML = lines.map((line) => formatInlineMarkdown(line)).join("<br />");
            container.appendChild(p);
          }
        }
      }

      if (i + 2 < segments.length) {
        const lang = segments[i + 1] || "code";
        const code = segments[i + 2] || "";
        const wrap = document.createElement("div");
        wrap.className = "code-block";

        const head = document.createElement("div");
        head.className = "code-block__head";
        const langSpan = document.createElement("span");
        langSpan.textContent = lang;
        const copyBtn = document.createElement("button");
        copyBtn.type = "button";
        copyBtn.className = "copy-code-btn";
        copyBtn.textContent = "Copy";
        copyBtn.addEventListener("click", async () => {
          try {
            await navigator.clipboard.writeText(code);
            copyBtn.textContent = "Copied";
            setTimeout(() => {
              copyBtn.textContent = "Copy";
            }, 1400);
          } catch {
            copyBtn.textContent = "Failed";
          }
        });
        head.append(langSpan, copyBtn);

        const pre = document.createElement("pre");
        const codeEl = document.createElement("code");
        codeEl.textContent = code.replace(/\n$/, "");
        pre.appendChild(codeEl);

        wrap.append(head, pre);
        container.appendChild(wrap);
      }
    }
  }

  function renderMessages() {
    const hasMessages = state.activeMessages.length > 0 || state.isSending;
    el.emptyState.hidden = hasMessages;
    el.messagesList.hidden = !hasMessages;
    el.messagesList.innerHTML = "";

    for (const msg of state.activeMessages) {
      const row = document.createElement("div");
      row.className = `msg-row msg-row--${msg.role}`;

      const avatar = document.createElement("div");
      avatar.className = `msg-avatar msg-avatar--${msg.role}`;
      avatar.textContent = msg.role === "user" ? "YOU" : "QW";

      const bubble = document.createElement("div");
      bubble.className = `msg-bubble msg-bubble--${msg.role}`;
      renderRichContent(bubble, msg.content);

      if (msg.role === "assistant" && msg.meta) {
        const meta = document.createElement("div");
        meta.className = "msg-meta";
        const parts = [];
        if (msg.meta.latency_ms != null) parts.push(`${msg.meta.latency_ms} ms`);
        if (msg.meta.tokens_generated != null) parts.push(`${msg.meta.tokens_generated} tok`);
        if (msg.meta.quantization) parts.push(msg.meta.quantization);
        meta.textContent = parts.join(" · ");
        bubble.appendChild(meta);
      }

      if (msg.role === "user") {
        row.append(bubble, avatar);
      } else {
        row.append(avatar, bubble);
      }
      el.messagesList.appendChild(row);
    }

    if (state.isSending) {
      const row = document.createElement("div");
      row.className = "msg-row msg-row--assistant";

      const avatar = document.createElement("div");
      avatar.className = "msg-avatar msg-avatar--assistant";
      avatar.textContent = "QW";

      const bubble = document.createElement("div");
      bubble.className = "msg-bubble msg-bubble--assistant";
      bubble.innerHTML =
        '<div class="typing-dots" aria-label="Generating response"><span></span><span></span><span></span></div>';

      row.append(avatar, bubble);
      el.messagesList.appendChild(row);
    }

    el.chatScrollArea.scrollTop = el.chatScrollArea.scrollHeight;
  }

  async function sendMessage(text) {
    const trimmed = text.trim();
    if (!trimmed || state.isSending) return;
    hideError();

    const optimisticUser = {
      id: `temp-${Date.now()}`,
      role: "user",
      content: trimmed,
    };
    state.activeMessages.push(optimisticUser);
    state.isSending = true;
    el.promptInput.value = "";
    autoResizeTextarea();
    el.sendBtn.disabled = true;
    renderMessages();

    try {
      const payload = {
        conversation_id: state.activeConversationId,
        message: trimmed,
        max_new_tokens: Number(el.maxTokensRange.value),
        temperature: Number(el.temperatureRange.value),
      };
      const customSys = el.systemPromptInput.value.trim();
      if (customSys) {
        payload.system_prompt = customSys;
      }

      const data = await apiFetch("/api/chat", {
        method: "POST",
        body: JSON.stringify(payload),
      });

      state.activeConversationId = data.conversation.id;
      // Replace optimistic user message with persisted user + assistant messages
      state.activeMessages.pop();
      state.activeMessages.push(data.user_message, data.assistant_message);

      el.activeChatTitle.textContent = data.conversation.title;
      el.activeChatMeta.textContent = `${data.conversation.message_count} messages · Saved in ${
        state.health && state.health.mongodb_connected ? "MongoDB" : "Session Store"
      }`;

      await loadConversations();
      await refreshHealth();
    } catch (err) {
      state.activeMessages.pop();
      showError(`Generation failed: ${err.message}`);
    } finally {
      state.isSending = false;
      el.sendBtn.disabled = false;
      renderMessages();
      el.promptInput.focus();
    }
  }

  function autoResizeTextarea() {
    el.promptInput.style.height = "auto";
    el.promptInput.style.height = `${Math.min(el.promptInput.scrollHeight, 180)}px`;
  }

  function openSettingsModal() {
    el.apiBaseUrlInput.value = state.apiBaseUrl;
    el.connectionTestResult.hidden = true;
    el.settingsModal.hidden = false;
  }

  function closeSettingsModal() {
    el.settingsModal.hidden = true;
  }

  // Event Bindings
  el.openSidebarBtn.addEventListener("click", () => toggleSidebar(true));
  el.closeSidebarBtn.addEventListener("click", () => toggleSidebar(false));
  el.sidebarScrim.addEventListener("click", () => toggleSidebar(false));
  el.newChatBtn.addEventListener("click", startNewConversation);
  el.dismissErrorBtn.addEventListener("click", hideError);
  el.refreshHealthBtn.addEventListener("click", refreshHealth);

  el.searchChatsInput.addEventListener("input", (e) => {
    state.searchQuery = e.target.value;
    renderConversationList();
  });

  el.toggleTuningBtn.addEventListener("click", () => {
    const isHidden = el.tuningDrawer.hidden;
    el.tuningDrawer.hidden = !isHidden;
    el.toggleTuningBtn.setAttribute("aria-expanded", String(isHidden));
  });

  el.maxTokensRange.addEventListener("input", () => {
    el.maxTokensVal.textContent = el.maxTokensRange.value;
  });

  el.temperatureRange.addEventListener("input", () => {
    el.temperatureVal.textContent = el.temperatureRange.value;
  });

  el.promptInput.addEventListener("input", autoResizeTextarea);
  el.promptInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      el.chatForm.requestSubmit();
    }
  });

  el.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    sendMessage(el.promptInput.value);
  });

  document.querySelectorAll(".starter-card").forEach((card) => {
    card.addEventListener("click", () => {
      const prompt = card.getAttribute("data-prompt");
      if (prompt) sendMessage(prompt);
    });
  });

  el.openSettingsBtn.addEventListener("click", openSettingsModal);
  el.closeSettingsBtn.addEventListener("click", closeSettingsModal);
  el.settingsModal.addEventListener("click", (e) => {
    if (e.target === el.settingsModal) closeSettingsModal();
  });

  el.testConnectionBtn.addEventListener("click", async () => {
    const candidate = normalizeBaseUrl(el.apiBaseUrlInput.value);
    el.connectionTestResult.hidden = false;
    el.connectionTestResult.textContent = `Testing ${candidate}/health ...`;
    try {
      const res = await fetch(`${candidate}/health`);
      const json = await res.json();
      el.connectionTestResult.textContent = `Connected: status=${json.status}, model=${json.model_status}, quantization=${json.quantization_mode}, storage=${json.storage_mode}`;
    } catch (err) {
      el.connectionTestResult.textContent = `Failed to connect: ${err.message}`;
    }
  });

  el.resetEndpointBtn.addEventListener("click", () => {
    localStorage.removeItem(STORAGE_API_KEY);
    const defaultUrl =
      (window.APP_CONFIG && window.APP_CONFIG.API_BASE_URL) || "http://127.0.0.1:8000";
    el.apiBaseUrlInput.value = normalizeBaseUrl(defaultUrl);
  });

  el.saveEndpointBtn.addEventListener("click", async () => {
    const nextUrl = normalizeBaseUrl(el.apiBaseUrlInput.value);
    if (!nextUrl) return;
    localStorage.setItem(STORAGE_API_KEY, nextUrl);
    state.apiBaseUrl = nextUrl;
    updateEndpointLabel();
    closeSettingsModal();
    await refreshHealth();
    await loadConversations();
  });

  function start3DLoader() {
    const canvas = el.loader3dCanvas;
    if (!canvas) return () => {};
    const ctx = canvas.getContext("2d");
    if (!ctx) return () => {};

    const size = 280;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = size * dpr;
    canvas.height = size * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const cx = size / 2;
    const cy = size / 2;
    const fov = 320;
    let running = true;
    let rafId = 0;

    // 3D Geodesic Icosahedron Core
    const phi = (1 + Math.sqrt(5)) / 2;
    const rawIco = [
      [-1, phi, 0], [1, phi, 0], [-1, -phi, 0], [1, -phi, 0],
      [0, -1, phi], [0, 1, phi], [0, -1, -phi], [0, 1, -phi],
      [phi, 0, -1], [phi, 0, 1], [-phi, 0, -1], [-phi, 0, 1],
    ].map(([x, y, z]) => {
      const len = Math.hypot(x, y, z);
      return [x / len, y / len, z / len];
    });

    const icoEdges = [
      [0, 11], [0, 5], [0, 1], [0, 7], [0, 10],
      [1, 5], [5, 11], [11, 10], [10, 7], [7, 1],
      [3, 9], [3, 4], [3, 2], [3, 6], [3, 8],
      [4, 9], [9, 8], [8, 6], [6, 2], [2, 4],
      [1, 9], [5, 4], [11, 2], [10, 6], [7, 8],
      [9, 5], [4, 11], [2, 10], [6, 7], [8, 1],
    ];

    const icoFaces = [
      [0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11],
      [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8],
      [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9],
      [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1],
    ];

    // Outer 3D Quantized Cube Cage
    const cubeVerts = [
      [-1, -1, -1], [1, -1, -1], [1, 1, -1], [-1, 1, -1],
      [-1, -1, 1], [1, -1, 1], [1, 1, 1], [-1, 1, 1],
    ];
    const cubeEdges = [
      [0, 1], [1, 2], [2, 3], [3, 0],
      [4, 5], [5, 6], [6, 7], [7, 4],
      [0, 4], [1, 5], [2, 6], [3, 7],
    ];

    // Orbiting 3D Particles
    const sparks = Array.from({ length: 28 }, (_, idx) => ({
      angle: (idx / 28) * Math.PI * 2,
      radius: 82 + (idx % 3) * 14,
      tilt: ((idx % 5) - 2) * 0.28,
      speed: 0.012 + (idx % 4) * 0.004,
      color: idx % 2 === 0 ? "243, 177, 92" : "63, 216, 164",
    }));

    let tiltX = 0.25;
    let tiltY = 0;
    let targetTiltX = 0.25;
    let targetTiltY = 0;

    function onMove(e) {
      const rect = canvas.getBoundingClientRect();
      const nx = (e.clientX - rect.left) / rect.width - 0.5;
      const ny = (e.clientY - rect.top) / rect.height - 0.5;
      targetTiltY = nx * 0.9;
      targetTiltX = ny * 0.9;
    }

    canvas.addEventListener("pointermove", onMove);

    function rotatePoint([x, y, z], ax, ay, az) {
      // X rotation
      const cy1 = Math.cos(ax);
      const sy1 = Math.sin(ax);
      const y1 = y * cy1 - z * sy1;
      const z1 = y * sy1 + z * cy1;
      // Y rotation
      const cx2 = Math.cos(ay);
      const sx2 = Math.sin(ay);
      const x2 = x * cx2 + z1 * sx2;
      const z2 = -x * sx2 + z1 * cx2;
      // Z rotation
      const cz3 = Math.cos(az);
      const sz3 = Math.sin(az);
      return [x2 * cz3 - y1 * sz3, x2 * sz3 + y1 * cz3, z2];
    }

    function project([x, y, z], scale) {
      const zOffset = z * scale + 260;
      const factor = fov / Math.max(60, zOffset);
      return {
        x: cx + x * scale * factor,
        y: cy + y * scale * factor,
        z: z * scale,
        factor,
      };
    }

    let t = 0;
    function render() {
      if (!running) return;
      t += 0.016;
      tiltX += (targetTiltX - tiltX) * 0.08;
      tiltY += (targetTiltY - tiltY) * 0.08;

      ctx.clearRect(0, 0, size, size);

      // Volumetric core glow
      const halo = ctx.createRadialGradient(cx, cy, 4, cx, cy, 112);
      halo.addColorStop(0, "rgba(63, 216, 164, 0.26)");
      halo.addColorStop(0.45, "rgba(243, 177, 92, 0.12)");
      halo.addColorStop(1, "rgba(9, 11, 15, 0)");
      ctx.fillStyle = halo;
      ctx.beginPath();
      ctx.arc(cx, cy, 112, 0, Math.PI * 2);
      ctx.fill();

      // 1. Project & depth-sort inner 3D icosahedron faces
      const icoWorld = rawIco.map((v) => rotatePoint(v, t * 0.8 + tiltX, t * 1.15 + tiltY, t * 0.35));
      const icoProj = icoWorld.map((v) => project(v, 52));

      const sortedFaces = icoFaces
        .map((face) => {
          const avgZ = (icoWorld[face[0]][2] + icoWorld[face[1]][2] + icoWorld[face[2]][2]) / 3;
          return { face, avgZ };
        })
        .sort((a, b) => b.avgZ - a.avgZ);

      for (const { face, avgZ } of sortedFaces) {
        const p0 = icoProj[face[0]];
        const p1 = icoProj[face[1]];
        const p2 = icoProj[face[2]];
        const light = Math.max(0.05, Math.min(0.32, (0.5 - avgZ * 0.5) * 0.34));
        ctx.fillStyle = avgZ < 0 ? `rgba(63, 216, 164, ${light.toFixed(3)})` : `rgba(243, 177, 92, ${(light * 0.7).toFixed(3)})`;
        ctx.beginPath();
        ctx.moveTo(p0.x, p0.y);
        ctx.lineTo(p1.x, p1.y);
        ctx.lineTo(p2.x, p2.y);
        ctx.closePath();
        ctx.fill();
      }

      // Inner icosahedron glowing edges
      for (const [a, b] of icoEdges) {
        const pa = icoProj[a];
        const pb = icoProj[b];
        const depthAlpha = Math.max(0.22, Math.min(0.95, 0.55 - ((pa.z + pb.z) / 2) * 0.006));
        ctx.strokeStyle = `rgba(63, 216, 164, ${depthAlpha.toFixed(3)})`;
        ctx.lineWidth = 1.45;
        ctx.beginPath();
        ctx.moveTo(pa.x, pa.y);
        ctx.lineTo(pb.x, pb.y);
        ctx.stroke();
      }

      // Inner icosahedron nodes
      for (const p of icoProj) {
        const r = Math.max(1.6, 2.8 * p.factor);
        ctx.fillStyle = p.z < 0 ? "#3fd8a4" : "rgba(243, 177, 92, 0.8)";
        ctx.beginPath();
        ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
        ctx.fill();
      }

      // 2. Outer counter-rotating 3D quantized cube wireframe
      const cubeWorld = cubeVerts.map((v) =>
        rotatePoint(v, -t * 0.45 + tiltX * 0.8, -t * 0.75 + tiltY * 0.8, t * 0.2)
      );
      const cubeProj = cubeWorld.map((v) => project(v, 58));

      for (const [a, b] of cubeEdges) {
        const pa = cubeProj[a];
        const pb = cubeProj[b];
        const alpha = Math.max(0.18, Math.min(0.85, 0.48 - ((pa.z + pb.z) / 2) * 0.005));
        ctx.strokeStyle = `rgba(243, 177, 92, ${alpha.toFixed(3)})`;
        ctx.lineWidth = 1.3;
        ctx.beginPath();
        ctx.moveTo(pa.x, pa.y);
        ctx.lineTo(pb.x, pb.y);
        ctx.stroke();
      }

      for (const p of cubeProj) {
        ctx.fillStyle = "#f3b15c";
        ctx.beginPath();
        ctx.arc(p.x, p.y, 2.6 * p.factor, 0, Math.PI * 2);
        ctx.fill();
      }

      // 3. Two tilted 3D gyroscopic rings + orbiting packets
      for (let ringIdx = 0; ringIdx < 2; ringIdx++) {
        const ringTiltX = ringIdx === 0 ? 1.15 + tiltX * 0.4 : -0.95 + tiltX * 0.4;
        const ringTiltY = ringIdx === 0 ? 0.35 + t * 0.3 : -0.45 - t * 0.25;
        const steps = 48;
        ctx.beginPath();
        for (let i = 0; i <= steps; i++) {
          const ang = (i / steps) * Math.PI * 2;
          const pt = rotatePoint([Math.cos(ang), Math.sin(ang), 0], ringTiltX, ringTiltY, 0);
          const pr = project(pt, 96);
          if (i === 0) ctx.moveTo(pr.x, pr.y);
          else ctx.lineTo(pr.x, pr.y);
        }
        ctx.strokeStyle = ringIdx === 0 ? "rgba(243, 177, 92, 0.28)" : "rgba(63, 216, 164, 0.26)";
        ctx.lineWidth = 1.1;
        ctx.stroke();

        // Orbiting tracer dot on each ring
        const orbAng = t * (ringIdx === 0 ? 2.1 : -1.7);
        const orbPt = rotatePoint([Math.cos(orbAng), Math.sin(orbAng), 0], ringTiltX, ringTiltY, 0);
        const orbPr = project(orbPt, 96);
        ctx.fillStyle = ringIdx === 0 ? "#f3b15c" : "#3fd8a4";
        ctx.beginPath();
        ctx.arc(orbPr.x, orbPr.y, 3.2 * orbPr.factor, 0, Math.PI * 2);
        ctx.fill();
      }

      // 4. Orbiting 3D depth particles
      for (const sp of sparks) {
        sp.angle += sp.speed;
        const px = Math.cos(sp.angle) * (sp.radius / 96);
        const py = Math.sin(sp.angle) * sp.tilt;
        const pz = Math.sin(sp.angle) * (sp.radius / 96);
        const rot = rotatePoint([px, py, pz], tiltX * 0.5, tiltY * 0.5, 0);
        const pr = project(rot, 96);
        const alpha = Math.max(0.15, Math.min(0.8, 0.48 - pr.z * 0.004));
        ctx.fillStyle = `rgba(${sp.color}, ${alpha.toFixed(3)})`;
        ctx.beginPath();
        ctx.arc(pr.x, pr.y, 1.8 * pr.factor, 0, Math.PI * 2);
        ctx.fill();
      }

      rafId = window.requestAnimationFrame(render);
    }

    rafId = window.requestAnimationFrame(render);

    return () => {
      running = false;
      window.cancelAnimationFrame(rafId);
      canvas.removeEventListener("pointermove", onMove);
    };
  }

  function dismissLoadingScreen(stop3D) {
    if (!el.loadingScreen || el.loadingScreen.classList.contains("is-hidden")) return;
    el.loadingScreen.classList.add("is-hidden");
    window.setTimeout(() => {
      if (stop3D) stop3D();
    }, 600);
  }

  // Boot with 3D Loading Screen
  const stop3DLoader = start3DLoader();
  let dismissed = false;
  const finishBoot = () => {
    if (dismissed) return;
    dismissed = true;
    if (el.loaderProgressBar) el.loaderProgressBar.style.width = "100%";
    if (el.loaderStatusText) el.loaderStatusText.textContent = "Studio Ready";
    window.setTimeout(() => dismissLoadingScreen(stop3DLoader), 350);
  };

  if (el.skipLoaderBtn) {
    el.skipLoaderBtn.addEventListener("click", finishBoot);
  }

  updateEndpointLabel();
  if (el.loaderProgressBar) el.loaderProgressBar.style.width = "42%";

  const minSplashDelay = new Promise((resolve) => window.setTimeout(resolve, 1600));
  const healthPromise = refreshHealth().then((health) => {
    if (el.loaderProgressBar) el.loaderProgressBar.style.width = "76%";
    if (el.loaderStatusText) {
      el.loaderStatusText.textContent =
        health && health.mongodb_connected
          ? "MongoDB Atlas connected · Loading threads..."
          : "Syncing studio workspace...";
    }
    if (health && health.model_status === "loading") {
      setTimeout(refreshHealth, 4000);
    }
    return health;
  });
  const convPromise = loadConversations();

  Promise.allSettled([minSplashDelay, healthPromise, convPromise]).then(finishBoot);
})();
