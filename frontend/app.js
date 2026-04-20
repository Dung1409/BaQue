const API = {
  gateway: "http://localhost:8080",
};

const STATE = {
  userId: "U0001",
  cart: [],
  products: [],
  recommendations: [],
  threadId: null,
  recentActions: [],
};

const productsEl = document.getElementById("products");
const cartItemsEl = document.getElementById("cartItems");
const cartCountEl = document.getElementById("cartCount");
const chatLogEl = document.getElementById("chatLog");
const recommendationsEl = document.getElementById("recommendations");
const recommendBadgeEl = document.getElementById("recommendBadge");
const recommendMetaEl = document.getElementById("recommendMeta");
const chatInputEl = document.getElementById("chatInput");
const analyticsModelBadgeEl = document.getElementById("analyticsModelBadge");
const analyticsSummaryEl = document.getElementById("analyticsSummary");
const analyticsBehaviorTotalEl = document.getElementById("analyticsBehaviorTotal");
const analyticsChatTotalEl = document.getElementById("analyticsChatTotal");
const analyticsTopActionsEl = document.getElementById("analyticsTopActions");
const analyticsSourcesEl = document.getElementById("analyticsSources");

const ACTION_LABELS = {
  view: "xem",
  click: "nhấp",
  add_to_cart: "thêm giỏ",
  remove_from_cart: "xóa giỏ",
  wishlist: "yêu thích",
  compare: "so sánh",
  checkout: "thanh toán",
  purchase: "mua hàng",
};

function money(vndString) {
  const value = Number.parseInt(vndString, 10);
  return Number.isFinite(value) ? `${value.toLocaleString("vi-VN")} VND` : vndString;
}

function pushRecentAction(action) {
  if (!action) {
    return;
  }

  STATE.recentActions.push(action);
  if (STATE.recentActions.length > 20) {
    STATE.recentActions = STATE.recentActions.slice(-20);
  }
}

function uniqueContextProductIds() {
  const ids = [];
  const seen = new Set();

  STATE.cart.map((item) => item.product_id).forEach((id) => {
    if (!id || seen.has(id)) {
      return;
    }
    seen.add(id);
    ids.push(id);
  });

  return ids.slice(0, 6);
}

function inferChatAction(message) {
  const lower = (message || "").toLowerCase();
  if (lower.includes("so sánh") || lower.includes("compare") || lower.includes("khác nhau")) {
    return "compare";
  }
  return "click";
}

function renderProducts(items) {
  productsEl.innerHTML = "";

  if (!items.length) {
    productsEl.innerHTML = "<p>Không tìm thấy sản phẩm phù hợp.</p>";
    return;
  }

  items.forEach((p, idx) => {
    const card = document.createElement("article");
    card.className = "product-card";
    card.style.animationDelay = `${idx * 45}ms`;
    card.innerHTML = `
      <h3>${p.name}</h3>
      <div class="product-meta">${p.category}</div>
      <div class="price">${money(p.price)}</div>
      <div class="product-meta">${p.product_id}</div>
      <button data-id="${p.product_id}">Thêm vào giỏ</button>
    `;

    card.querySelector("button").addEventListener("click", () => addToCart(p.product_id));
    productsEl.appendChild(card);
  });
}

function renderCart() {
  cartItemsEl.innerHTML = "";

  if (!STATE.cart.length) {
    cartItemsEl.innerHTML = "<p>Giỏ hàng đang rỗng.</p>";
    cartCountEl.textContent = "0 sản phẩm";
    return;
  }

  STATE.cart.forEach((item) => {
    const div = document.createElement("div");
    div.className = "cart-item";
    div.innerHTML = `
      <div class="cart-item-main">
        <strong>${item.name || item.product_id}</strong>
        <span class="cart-item-sub">${item.product_id} • ${money(item.price || "0")}</span>
      </div>
      <div class="cart-item-actions">
        <button type="button" data-role="dec">-</button>
        <span>${item.quantity}</span>
        <button type="button" data-role="inc">+</button>
      </div>
    `;

    div.querySelector('[data-role="inc"]').addEventListener("click", () => addToCart(item.product_id));
    div.querySelector('[data-role="dec"]').addEventListener("click", () => removeFromCart(item.product_id));
    cartItemsEl.appendChild(div);
  });

  const totalQty = STATE.cart.reduce((sum, item) => sum + item.quantity, 0);
  cartCountEl.textContent = `${totalQty} sản phẩm`;
}

function addBubble(role, content) {
  const div = document.createElement("div");
  div.className = `bubble ${role}`;
  div.textContent = content;
  chatLogEl.appendChild(div);
  chatLogEl.scrollTop = chatLogEl.scrollHeight;
}

async function loadProducts(query = "") {
  const url = new URL(`${API.gateway}/api/products/search`);
  if (query) {
    url.searchParams.set("q", query);
  }

  const res = await fetch(url);
  const data = await res.json();
  STATE.products = data.items || [];
  renderProducts(STATE.products);
}

async function loadCart() {
  const cartRes = await fetch(`${API.gateway}/api/cart/${STATE.userId}`);
  const cartData = await cartRes.json();
  STATE.cart = cartData.items || [];
  renderCart();
}

async function addToCart(productId) {
  await fetch(`${API.gateway}/api/cart/items`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      user_id: STATE.userId,
      product_id: productId,
      quantity: 1,
    }),
  });

  await loadCart();

  addBubble("assistant", `Đã thêm ${productId} vào giỏ hàng của bạn.`);
  pushRecentAction("add_to_cart");
  await requestRecommendations({ observedProductId: productId });
  await refreshAnalytics();
}

async function removeFromCart(productId) {
  await fetch(`${API.gateway}/api/cart/items/remove`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      user_id: STATE.userId,
      product_id: productId,
      quantity: 1,
    }),
  });

  await loadCart();

  addBubble("assistant", `Đã giảm số lượng ${productId} trong giỏ hàng.`);
  pushRecentAction("remove_from_cart");
  await requestRecommendations({ observedProductId: productId });
  await refreshAnalytics();
}

function renderRecommendations(payload) {
  STATE.recommendations = payload.items || [];

  const confidence = typeof payload.confidence === "number" ? Math.round(payload.confidence * 100) : null;
  const action = payload.predicted_action || "view";
  const actionLabel = ACTION_LABELS[action] || action;
  const modelTag = payload.model_ready ? "model_best" : "fallback";
  const source = payload.retrieval_source || payload.source || "unknown";

  recommendBadgeEl.textContent = `${actionLabel}${confidence !== null ? ` • ${confidence}%` : ""}`;
  recommendMetaEl.textContent = `Nguồn dự đoán: ${modelTag}; nguồn dữ liệu: ${source}.`;

  if (!STATE.recommendations.length) {
    recommendationsEl.innerHTML = "<p>Chưa có sản phẩm gợi ý phù hợp.</p>";
    return;
  }

  recommendationsEl.innerHTML = "";
  STATE.recommendations.forEach((item) => {
    const card = document.createElement("article");
    card.className = "recommend-card";
    card.innerHTML = `
      <h4>${item.name}</h4>
      <div class="product-meta">${item.category}</div>
      <div class="price">${money(item.price)}</div>
      <div class="product-meta">${item.product_id}</div>
      <div class="recommend-actions">
        <button type="button" data-role="add">Thêm giỏ</button>
        <button type="button" data-role="ask">Hỏi chat</button>
      </div>
    `;

    card.querySelector('[data-role="add"]').addEventListener("click", () => addToCart(item.product_id));
    card.querySelector('[data-role="ask"]').addEventListener("click", async () => {
      const msg = `Gợi ý thêm sản phẩm tương tự ${item.name}`;
      chatInputEl.value = msg;
      await sendChat(msg);
    });

    recommendationsEl.appendChild(card);
  });
}

async function requestRecommendations({ query = "", observedAction = "", observedProductId = "" } = {}) {
  if (observedAction) {
    pushRecentAction(observedAction);
  }

  const res = await fetch(`${API.gateway}/api/recommend`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      user_id: STATE.userId,
      query,
      recent_actions: STATE.recentActions.slice(-8),
      context_product_ids: uniqueContextProductIds(),
      observed_action: observedAction,
      observed_product_id: observedProductId,
      limit: 6,
    }),
  });

  const data = await res.json();
  renderRecommendations(data);
}

function renderBreakdown(containerEl, values, labelKey) {
  containerEl.innerHTML = "";
  if (!Array.isArray(values) || !values.length) {
    const empty = document.createElement("span");
    empty.className = "analytics-tag";
    empty.textContent = "chưa có dữ liệu";
    containerEl.appendChild(empty);
    return;
  }

  const maxCount = Math.max(...values.map((item) => Number(item.count || 0)), 1);

  values.forEach((item) => {
    const count = Number(item.count || 0);
    const ratio = Math.max(4, Math.round((count / maxCount) * 100));

    const row = document.createElement("div");
    row.className = "analytics-row";
    row.innerHTML = `
      <div class="analytics-row-head">
        <span>${item[labelKey] || "unknown"}</span>
        <strong>${count}</strong>
      </div>
      <div class="analytics-bar-track">
        <div class="analytics-bar-fill" style="width:${ratio}%"></div>
      </div>
    `;
    containerEl.appendChild(row);
  });
}

function renderAnalytics(payload) {
  const model = payload.model || {};
  const behavior = payload.behavior || {};
  const chat = payload.chat || {};

  analyticsModelBadgeEl.textContent = model.model_ready ? "model_best ready" : "fallback";
  analyticsSummaryEl.textContent = model.model_ready
    ? `Model ${model.model_best || "best"} đang sẵn sàng phục vụ inference.`
    : `Model chưa sẵn sàng: ${model.model_reason || "không rõ nguyên nhân"}.`;

  analyticsBehaviorTotalEl.textContent = `${behavior.total_events || 0}`;
  analyticsChatTotalEl.textContent = `${chat.messages || 0}`;

  renderBreakdown(analyticsTopActionsEl, behavior.top_actions || [], "action");
  renderBreakdown(analyticsSourcesEl, chat.source_distribution || [], "source");
}

async function refreshAnalytics() {
  try {
    const res = await fetch(`${API.gateway}/api/ai/analytics`);
    const data = await res.json();
    renderAnalytics(data);
  } catch (_error) {
    analyticsModelBadgeEl.textContent = "offline";
    analyticsSummaryEl.textContent = "Không thể tải analytics từ hệ thống AI.";
  }
}

async function sendChat(message) {
  addBubble("user", message);

  const observedAction = inferChatAction(message);
  pushRecentAction(observedAction);

  const contextProductIds = uniqueContextProductIds().slice(0, 3);
  const res = await fetch(`${API.gateway}/api/chat/messages`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      user_id: STATE.userId,
      thread_id: STATE.threadId,
      message,
      context_product_ids: contextProductIds,
    }),
  });

  const data = await res.json();
  STATE.threadId = data.thread_id;
  addBubble("assistant", data.answer || "Xin lỗi, hiện tại chưa thể trả lời.");

  if (Array.isArray(data.related_products) && data.related_products.length) {
    renderRecommendations({
      predicted_action: observedAction,
      confidence: 0.0,
      model_ready: false,
      source: data.source,
      retrieval_source: data.source,
      items: data.related_products,
    });
  }

  await requestRecommendations({ query: message, observedAction });
  await refreshAnalytics();
}

document.getElementById("searchBtn").addEventListener("click", async () => {
  const q = document.getElementById("searchInput").value.trim();
  pushRecentAction("click");
  await loadProducts(q);
  await requestRecommendations({ query: q, observedAction: "click" });
  await refreshAnalytics();
});

document.getElementById("chatForm").addEventListener("submit", async (event) => {
  event.preventDefault();
  const input = document.getElementById("chatInput");
  const message = input.value.trim();
  if (!message) {
    return;
  }

  input.value = "";
  await sendChat(message);
});

(async function bootstrap() {
  addBubble("assistant", "Chào bạn, mình có thể gợi ý sản phẩm dựa trên giỏ hàng và nội dung chat.");
  await loadProducts("");
  await loadCart();
  await requestRecommendations({ observedAction: "view" });
  await refreshAnalytics();
})();
