// VoiceOrder — office dashboard. Refreshes every 5 seconds so new orders appear live.

const REFRESH_MS = 5000;
const NEXT_STATUS = { new: ["packed", "cancelled"], packed: ["dispatched", "cancelled"], dispatched: ["delivered"] };
const ACTION_LABEL = { packed: "Packed", dispatched: "Dispatched", delivered: "Delivered", cancelled: "Cancel" };

const $ = (sel) => document.querySelector(sel);
const rupees = (n) => "₹" + Math.round(Number(n)).toLocaleString("en-IN");
const escapeHtml = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

let lastSeenId = null;

async function api(path, options = {}) {
  const res = await fetch(path, { headers: { "Content-Type": "application/json" }, ...options });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || "Request failed");
  return data;
}

function showMessage(text, kind) {
  const box = $("#message");
  box.textContent = text;
  box.className = "msg " + kind;
  setTimeout(() => box.classList.add("hidden"), 5000);
}

function timeLabel(ts) {
  const d = new Date(ts.replace(" ", "T"));
  const today = new Date().toDateString() === d.toDateString();
  return today
    ? d.toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" })
    : d.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}

function renderOrders(orders) {
  const newestId = orders.length ? orders[0].id : null;
  $("#ordersBody").innerHTML = orders.map((o) => {
    const fresh = lastSeenId !== null && o.id > lastSeenId;
    const lines = o.items.map((i) => `${escapeHtml(i.product_name)} × ${i.qty} ${escapeHtml(i.unit)}`).join("<br>");
    const actions = (NEXT_STATUS[o.status] || []).map((s) =>
      `<button type="button" data-id="${o.id}" data-status="${s}" class="${s === "cancelled" ? "ghost" : ""}">${ACTION_LABEL[s]}</button>`).join("");
    return `<tr class="${fresh ? "flash" : ""}">
      <td>${o.id}</td>
      <td>${timeLabel(o.created_at)}<div class="sub" style="color:var(--muted);font-size:12px">${escapeHtml(o.salesman_name)}</div></td>
      <td><b>${escapeHtml(o.shop_name)}</b><div style="color:var(--muted);font-size:12px">${escapeHtml(o.shop_area)}</div></td>
      <td class="lines">${lines}</td>
      <td><b>${rupees(o.total)}</b></td>
      <td><span class="badge ${o.status}">${o.status}</span></td>
      <td class="actions">${actions}</td>
    </tr>`;
  }).join("") || `<tr><td colspan="7" class="empty">No orders yet.</td></tr>`;

  if (lastSeenId !== null && newestId > lastSeenId) {
    showMessage(`New order #${newestId} from ${orders[0].shop_name}`, "ok");
  }
  lastSeenId = newestId ?? lastSeenId ?? 0;
}

function renderDashboard(d) {
  $("#sOrders").textContent = d.today_orders;
  $("#sRevenue").textContent = rupees(d.today_revenue);
  $("#sPending").textContent = d.pending_orders;
  $("#sLow").textContent = d.low_stock.length;

  const max = Math.max(1, ...d.daily.map((x) => x.revenue));
  $("#bars").innerHTML = d.daily.map((x, i) => `
    <div class="bar ${i === d.daily.length - 1 ? "today" : ""}" title="${x.date}: ${rupees(x.revenue)}">
      <div class="amt">${x.revenue ? rupees(x.revenue) : ""}</div>
      <div class="fill" style="height:${(x.revenue / max) * 100}%"></div>
      <div class="lbl">${i === d.daily.length - 1 ? "Today" : x.label}</div>
    </div>`).join("");

  $("#lowStock").innerHTML = d.low_stock.map((p) => `
    <li><span>${escapeHtml(p.name)}</span>
        <span class="warn-text">${p.stock} ${escapeHtml(p.unit)} <span class="sub">/ min ${p.reorder_level}</span></span></li>`
  ).join("") || `<li class="empty">All stock is healthy.</li>`;

  $("#inactive").innerHTML = d.inactive_shops.map((s) => `
    <li><span>${escapeHtml(s.name)}<div class="sub">${escapeHtml(s.area)}</div></span>
        <span class="warn-text">${s.days_since === null ? "never ordered" : s.days_since + " days"}</span></li>`
  ).join("") || `<li class="empty">Every shop ordered recently.</li>`;

  $("#topProducts").innerHTML = d.top_products.map((p) => `
    <li><span>${escapeHtml(p.name)}<div class="sub">${p.qty} ${escapeHtml(p.unit)}</div></span><b>${rupees(p.revenue)}</b></li>`
  ).join("") || `<li class="empty">No sales yet.</li>`;

  $("#salesmen").innerHTML = d.salesmen.map((s) => `
    <li><span>${escapeHtml(s.name)}<div class="sub">${s.orders} orders</div></span><b>${rupees(s.revenue)}</b></li>`
  ).join("");
}

async function refresh() {
  try {
    const [orders, dash] = await Promise.all([api("/api/orders?limit=15"), api("/api/dashboard")]);
    renderOrders(orders);
    renderDashboard(dash);
    $("#liveDot").className = "badge matched";
    $("#liveDot").textContent = "● live";
  } catch (e) {
    $("#liveDot").className = "badge unknown";
    $("#liveDot").textContent = "● offline";
  }
}

$("#ordersBody").addEventListener("click", async (e) => {
  const btn = e.target.closest("button[data-status]");
  if (!btn) return;
  if (btn.dataset.status === "cancelled" && !confirm("Cancel this order? Stock will be added back.")) return;
  btn.disabled = true;
  try {
    await api(`/api/orders/${btn.dataset.id}/status`, {
      method: "PATCH", body: JSON.stringify({ status: btn.dataset.status }),
    });
    refresh();
  } catch (err) {
    showMessage(err.message, "err");
    btn.disabled = false;
  }
});

refresh();
setInterval(refresh, REFRESH_MS);
