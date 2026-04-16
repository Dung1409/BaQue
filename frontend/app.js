const API_BASE = `${window.location.protocol}//${window.location.hostname}:8000/api`;

const productsList = document.getElementById("productsList");
const refreshProductsBtn = document.getElementById("refreshProducts");

const recommendForm = document.getElementById("recommendForm");
const recommendNotice = document.getElementById("recommendNotice");
const recommendList = document.getElementById("recommendList");

const chatForm = document.getElementById("chatForm");
const chatAnswer = document.getElementById("chatAnswer");
const chatNotice = document.getElementById("chatNotice");
const chatSuggestions = document.getElementById("chatSuggestions");
const chatContexts = document.getElementById("chatContexts");

function prettyJson(data) {
  return JSON.stringify(data, null, 2);
}

function toUserErrorMessage(error) {
  if (error instanceof TypeError) {
    return "Khong ket noi duoc backend (port 8000). Kiem tra backend dang chay va cho phep CORS.";
  }
  return error.message || "Loi khong xac dinh.";
}

function renderRecommendations(target, items) {
  target.innerHTML = "";
  items.forEach((item, index) => {
    const li = document.createElement("li");

    const title = document.createElement("div");
    title.textContent = `${index + 1}. ${item.name || "No name"}`;
    li.appendChild(title);

    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = `${item.category || "Unknown"} | ${item.price || 0} | score ${Number(item.score || 0).toFixed(3)}`;
    li.appendChild(meta);

    target.appendChild(li);
  });
}

function renderProducts(target, items) {
  target.innerHTML = "";
  items.forEach((item) => {
    const li = document.createElement("li");

    const title = document.createElement("div");
    title.textContent = item.name || "No name";
    li.appendChild(title);

    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = `${item.category_name || "Unknown"} | ${item.price || 0}`;
    li.appendChild(meta);

    target.appendChild(li);
  });
}

async function loadProducts() {
  productsList.innerHTML = "<li>Dang tai...</li>";
  try {
    const response = await fetch(`${API_BASE}/products/?_ts=${Date.now()}`);
    if (!response.ok) {
      throw new Error(`Products API failed: ${response.status}`);
    }

    const data = await response.json();
    const items = Array.isArray(data) ? data : data.results || [];

    if (!items.length) {
      productsList.innerHTML = "<li>Chua co san pham.</li>";
      return;
    }

    renderProducts(productsList, items.slice(0, 8));
  } catch (error) {
    productsList.innerHTML = `<li>Loi: ${toUserErrorMessage(error)}</li>`;
  }
}

recommendForm.addEventListener("submit", async (event) => {
  event.preventDefault();

  const userId = document.getElementById("recommendUserId").value.trim();
  const topK = Number(document.getElementById("recommendTopK").value);

  recommendNotice.textContent = "Dang xu ly recommendation...";
  recommendList.innerHTML = "";

  try {
    const response = await fetch(`${API_BASE}/recommend/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ user_id: userId, top_k: topK })
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(prettyJson(data));
    }

    const results = Array.isArray(data.results) ? data.results : [];
    if (!results.length) {
      recommendNotice.textContent = "Chua co du lieu ca nhan hoa, vui long tao them hanh vi user.";
      return;
    }

    recommendNotice.textContent = `Da tim thay ${results.length} goi y cho user '${userId}'.`;
    renderRecommendations(recommendList, results);
  } catch (error) {
    recommendNotice.textContent = `Loi: ${toUserErrorMessage(error)}`;
  }
});

chatForm.addEventListener("submit", async (event) => {
  event.preventDefault();

  const userId = document.getElementById("chatUserId").value.trim();
  const question = document.getElementById("chatQuestion").value.trim();

  chatAnswer.textContent = "Dang xu ly...";
  chatNotice.textContent = "";
  chatSuggestions.innerHTML = "";
  chatContexts.textContent = "";

  try {
    const response = await fetch(`${API_BASE}/chat/`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json"
      },
      body: JSON.stringify({ user_id: userId, question, top_k: 3 })
    });

    const data = await response.json();
    if (!response.ok) {
      throw new Error(prettyJson(data));
    }

    chatAnswer.textContent = data.answer || "Khong co cau tra loi.";

    const suggestions = Array.isArray(data.suggested_products) ? data.suggested_products : [];
    if (suggestions.length) {
      chatNotice.textContent = `San pham goi y (${suggestions.length})`;
      renderRecommendations(chatSuggestions, suggestions);
    } else {
      chatNotice.textContent = "Chua co san pham goi y tuong ung.";
    }

    chatContexts.textContent = prettyJson(data.contexts || []);
  } catch (error) {
    chatAnswer.textContent = `Loi: ${toUserErrorMessage(error)}`;
  }
});

refreshProductsBtn.addEventListener("click", loadProducts);
loadProducts();
