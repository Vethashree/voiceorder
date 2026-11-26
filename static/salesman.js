// VoiceOrder — salesman app
// Voice input uses the browser's built-in speech recognition (works in Google Chrome).

const state = {
  products: [],
  shopById: {},
  lastOrder: null,    // the order just saved, for the WhatsApp bill
  productById: {},
  items: [],          // { product_id, qty, status, heard, note }
  lang: "ta-IN",
  coords: null,
};

const $ = (sel) => document.querySelector(sel);
const rupees = (n) => "₹" + Number(n).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const escapeHtml = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(", ") : data.detail;
    throw new Error(detail || "Something went wrong");
  }
  return data;
}

function showMessage(text, kind = "info") {
  const box = $("#message");
  box.textContent = text;
  box.className = "msg " + kind;
  window.scrollTo({ top: 0, behavior: "smooth" });
  if (kind === "ok") setTimeout(() => box.classList.add("hidden"), 6000);
}

function savePref(key, value) { try { localStorage.setItem(key, value); } catch (e) {} }
function loadPref(key) { try { return localStorage.getItem(key); } catch (e) { return null; } }

// ---------------------------------------------------------------- setup
async function init() {
  const [products, shops, salesmen] = await Promise.all([
    api("/api/products"), api("/api/shops"), api("/api/salesmen"),
  ]);
  state.products = products;
  products.forEach((p) => (state.productById[p.id] = p));

  $("#salesman").innerHTML = salesmen.map((s) => `<option value="${s.id}">${escapeHtml(s.name)}</option>`).join("");
  const savedSalesman = loadPref("vo-salesman");
  if (savedSalesman && salesmen.some((s) => String(s.id) === savedSalesman)) $("#salesman").value = savedSalesman;
  $("#salesman").addEventListener("change", (e) => savePref("vo-salesman", e.target.value));

  shops.forEach((s) => (state.shopById[s.id] = s));
  $("#shop").innerHTML += shops.map((s) =>
    `<option value="${s.id}">${escapeHtml(s.name)} — ${escapeHtml(s.area)}</option>`).join("");

  const savedLang = loadPref("vo-lang");
  if (savedLang) setLang(savedLang);

  // Location is optional: it helps the office see where the order was taken.
  if (navigator.geolocation) {
    navigator.geolocation.getCurrentPosition(
      (pos) => (state.coords = { lat: pos.coords.latitude, lng: pos.coords.longitude }),
      () => {}, { timeout: 8000 });
  }
  render();
}

function setLang(lang) {
  state.lang = lang;
  savePref("vo-lang", lang);
  document.querySelectorAll(".lang-toggle button").forEach((b) =>
    b.classList.toggle("active", b.dataset.lang === lang));
}

// ---------------------------------------------------------------- voice
const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
let listening = false;

function startListening() {
  if (!SpeechRecognition) {
    showMessage("Voice input needs Google Chrome. You can still type the order in the box.", "info");
    return;
  }
  recognition = new SpeechRecognition();
  recognition.lang = state.lang;
  recognition.interimResults = true;
  recognition.continuous = true;

  let finalText = "";
  recognition.onresult = (event) => {
    let interim = "";
    for (let i = event.resultIndex; i < event.results.length; i++) {
      const r = event.results[i];
      if (r.isFinal) finalText += r[0].transcript + " ";
      else interim += r[0].transcript;
    }
    $("#transcript").value = (finalText + interim).trim();
  };
  recognition.onerror = (event) => {
    if (event.error === "not-allowed") showMessage("Microphone permission was blocked. Allow the mic in Chrome's address bar and try again.", "err");
    else if (event.error === "no-speech") showMessage("Didn't hear anything. Tap the mic and speak a little louder.", "info");
    else if (event.error === "network") showMessage("Chrome's speech service needs internet. You can type the order instead.", "err");
    else showMessage("Voice error: " + event.error, "err");
  };
  recognition.onend = () => {
    listening = false;
    updateMic();
    if ($("#transcript").value.trim()) parseText();
  };

  $("#transcript").value = "";
  hideDone();
  recognition.start();
  listening = true;
  updateMic();
}

function stopListening() {
  if (recognition) recognition.stop();
}

function updateMic() {
  $("#mic").classList.toggle("listening", listening);
  $("#micHint").textContent = listening
    ? "Listening… tap again when you finish"
    : "Tap and say: shop name, then the items";
}

// ---------------------------------------------------------------- parsing
async function parseText() {
  hideDone();
  const text = $("#transcript").value.trim();
  if (!text) return showMessage("Speak or type the order first.", "info");
  try {
    const result = await api("/api/parse", { method: "POST", body: JSON.stringify({ text }) });
    let shopWarning = "";
    if (result.shop && !result.shop.unknown) $("#shop").value = result.shop.id;
    if (result.shop && result.shop.unknown) {
      $("#shop").value = "";
      shopWarning = `Shop "${result.shop.name}" is not in the list. Please choose the shop. `;
    }
    const newItems = result.items.map((it) => ({
      product_id: it.product_id,
      qty: it.qty,
      status: it.status,
      heard: it.heard,
      note: it.note,
    }));
    // The text box always holds the whole order, so reading it again REPLACES the
    // list (otherwise pressing "Read order" twice would add every item twice).
    state.items = newItems;
    render();
    const unsure = newItems.filter((i) => i.status !== "matched").length;
    if (!newItems.length) showMessage(shopWarning + "No items understood. Try again or add items by hand.", "info");
    else if (unsure) showMessage(shopWarning + `${unsure} item(s) need a quick check (marked in yellow/red).`, "info");
    else if (shopWarning) showMessage(shopWarning, "info");
    else $("#message").classList.add("hidden");
  } catch (e) {
    showMessage(e.message, "err");
  }
}

// ---------------------------------------------------------------- items table
function lineAmounts(item) {
  const p = state.productById[item.product_id];
  if (!p || !(item.qty > 0)) return { sub: 0, gst: 0 };
  const sub = p.price * item.qty;
  return { sub, gst: (sub * p.gst_rate) / 100 };
}

function statusLabel(s) {
  return { matched: "✓", check: "Check", unknown: "?" }[s] || "✓";
}

function render() {
  const productOptions = (selected) =>
    `<option value="">— choose —</option>` +
    state.products.map((p) =>
      `<option value="${p.id}" ${p.id === selected ? "selected" : ""}>${escapeHtml(p.name)} (₹${p.price}/${p.unit})</option>`
    ).join("");

  $("#itemsBody").innerHTML = state.items.map((item, idx) => {
    const p = state.productById[item.product_id];
    const { sub } = lineAmounts(item);
    return `<tr data-idx="${idx}">
      <td><span class="badge ${item.status || "matched"}">${statusLabel(item.status)}</span></td>
      <td>
        <select class="product">${productOptions(item.product_id)}</select>
        ${item.heard ? `<div class="heard">Heard: “${escapeHtml(item.heard)}”</div>` : ""}
        ${item.note ? `<div class="note">${escapeHtml(item.note)}</div>` : ""}
      </td>
      <td><input class="qty" type="number" min="0" step="0.25" value="${item.qty}">
          <div class="heard">${p ? escapeHtml(p.unit) : ""}</div></td>
      <td class="num">${rupees(sub)}</td>
      <td><button type="button" class="ghost remove" aria-label="Remove">✕</button></td>
    </tr>`;
  }).join("");

  $("#noItems").classList.toggle("hidden", state.items.length > 0);

  let subtotal = 0, gst = 0;
  state.items.forEach((i) => { const a = lineAmounts(i); subtotal += a.sub; gst += a.gst; });
  $("#subtotal").textContent = rupees(subtotal);
  $("#gst").textContent = rupees(gst);
  $("#total").textContent = rupees(subtotal + gst);
}

$("#itemsBody").addEventListener("change", (e) => {
  const row = e.target.closest("tr");
  if (!row) return;
  const item = state.items[Number(row.dataset.idx)];
  if (e.target.classList.contains("product")) {
    item.product_id = e.target.value ? Number(e.target.value) : null;
    item.status = item.product_id ? "matched" : "unknown";
    item.note = null;
  }
  if (e.target.classList.contains("qty")) item.qty = parseFloat(e.target.value) || 0;
  render();
});

$("#itemsBody").addEventListener("click", (e) => {
  if (!e.target.classList.contains("remove")) return;
  state.items.splice(Number(e.target.closest("tr").dataset.idx), 1);
  render();
});

// ---------------------------------------------------------------- submit
async function submitOrder() {
  const shopId = Number($("#shop").value);
  const salesmanId = Number($("#salesman").value);
  if (!shopId) return showMessage("Choose the shop (or say its name).", "err");
  if (!state.items.length) return showMessage("Add at least one item.", "err");
  if (state.items.some((i) => !i.product_id)) return showMessage("Some items have no product chosen.", "err");
  if (state.items.some((i) => !(i.qty > 0))) return showMessage("Every quantity must be more than 0.", "err");

  const btn = $("#submitBtn");
  btn.disabled = true;
  try {
    const order = await api("/api/orders", {
      method: "POST",
      body: JSON.stringify({
        shop_id: shopId,
        salesman_id: salesmanId,
        items: state.items.map((i) => ({ product_id: i.product_id, qty: i.qty })),
        raw_text: $("#transcript").value.trim(),
        lat: state.coords?.lat ?? null,
        lng: state.coords?.lng ?? null,
      }),
    });
    $("#message").classList.add("hidden");
    showDone(order);
    state.items = [];
    $("#transcript").value = "";
    $("#shop").value = "";
    render();
    state.products = await api("/api/products");          // refresh stock
    state.products.forEach((p) => (state.productById[p.id] = p));
  } catch (e) {
    showMessage(e.message, "err");
  } finally {
    btn.disabled = false;
  }
}

// ---------------------------------------------------------------- WhatsApp bill
const fmtQty = (q) => String(Number(q));          // 2.0 -> "2", 0.5 -> "0.5"

function buildBill(order) {
  const date = new Date(order.created_at.replace(" ", "T"))
    .toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  const lines = order.items.map((i, n) =>
    `${n + 1}. ${i.product_name} × ${fmtQty(i.qty)} ${i.unit} = ${rupees(i.line_total)}`);
  return [
    `*${order.shop_name}* – Order #${order.id}`,
    `வணக்கம்! உங்கள் ஆர்டர் பதிவு செய்யப்பட்டது.`,
    `Your order has been booked.`,
    ``,
    ...lines,
    ``,
    `Subtotal: ${rupees(order.subtotal)}`,
    `GST: ${rupees(order.gst)}`,
    `*Total: ${rupees(order.total)}*`,
    ``,
    `Salesman: ${order.salesman_name}`,
    `Date: ${date}`,
    `நன்றி! Thank you 🙏`,
  ].join("\n");
}

// Accepts "98765 43210", "+91 9876543210", "09876543210" -> "919876543210"
function waNumber(raw) {
  let d = String(raw || "").replace(/\D/g, "");
  if (d.length === 11 && d.startsWith("0")) d = d.slice(1);
  if (d.length === 12 && d.startsWith("91")) d = d.slice(2);
  return /^[6-9]\d{9}$/.test(d) ? "91" + d : null;
}

function showDone(order) {
  state.lastOrder = order;
  $("#doneId").textContent = order.id;
  $("#doneSummary").textContent = buildBill(order).replace(/\*/g, "");
  const shop = state.shopById[order.shop_id];
  $("#waPhone").value = shop?.phone || "";
  $("#doneCard").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "smooth" });
}

function hideDone() {
  $("#doneCard").classList.add("hidden");
}

async function sendWhatsApp() {
  const order = state.lastOrder;
  if (!order) return;
  const raw = $("#waPhone").value.trim();
  const number = waNumber(raw);
  if (raw && !number) {
    return showMessage("That doesn't look like a 10-digit mobile number. Fix it, or leave it empty to pick a contact in WhatsApp.", "err");
  }
  const text = encodeURIComponent(buildBill(order));
  // With a number: opens that chat. Without: WhatsApp asks which contact to send to.
  const url = number ? `https://wa.me/${number}?text=${text}` : `https://wa.me/?text=${text}`;
  window.open(url, "_blank", "noopener");

  // Remember the number for this shop, so next time it is filled in automatically.
  const shop = state.shopById[order.shop_id];
  if (number && shop && shop.phone !== number.slice(2)) {
    try {
      const updated = await api(`/api/shops/${order.shop_id}/phone`, {
        method: "PATCH", body: JSON.stringify({ phone: number.slice(2) }),
      });
      state.shopById[updated.id] = updated;
    } catch (e) { /* not critical: the bill was still opened in WhatsApp */ }
  }
}

// ---------------------------------------------------------------- events
$("#mic").addEventListener("click", () => (listening ? stopListening() : startListening()));
$("#parseBtn").addEventListener("click", parseText);
$("#clearBtn").addEventListener("click", () => { state.items = []; $("#transcript").value = ""; render(); });
$("#addItem").addEventListener("click", () => {
  state.items.push({ product_id: null, qty: 1, status: "unknown", heard: "", note: null });
  render();
});
$("#submitBtn").addEventListener("click", submitOrder);
$("#waBtn").addEventListener("click", sendWhatsApp);
$("#newOrderBtn").addEventListener("click", () => { hideDone(); $("#transcript").focus(); });
document.querySelectorAll(".lang-toggle button").forEach((b) => b.addEventListener("click", () => setLang(b.dataset.lang)));
document.querySelectorAll(".ex").forEach((b) => b.addEventListener("click", () => {
  $("#transcript").value = b.textContent;
  parseText();
}));

init().catch((e) => showMessage("Could not load data: " + e.message, "err"));
