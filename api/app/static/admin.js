const $ = (s) => document.querySelector(s);
const STATUS = { pending: "pendente", paid: "paga", cancelled: "cancelada", refunded: "devolvida" };
let token = sessionStorage.getItem("admin");

let stores = [];
const say = (text) => { $("#message").textContent = text; $("#message").hidden = !text; };
const money = (v) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

async function api(path, { method = "GET", json } = {}) {
  const headers = { "X-Admin-Token": token };
  if (json) headers["Content-Type"] = "application/json";
  const res = await fetch("/api/admin" + path, { method, headers, body: json && JSON.stringify(json) });
  if (res.status === 401) { logout(); throw new Error("Token inválido."); }
  if (!res.ok) throw new Error((await res.json().catch(() => ({}))).detail || `Erro ${res.status}`);
  return res.json();
}

// Só textContent: nomes de loja são texto escrito por terceiros
const cell = (content) => { const td = document.createElement("td"); td.append(content); return td; };
const action = (text, fn) => {
  const b = document.createElement("button");
  b.type = "button";
  b.className = "ghost";
  b.textContent = text;
  b.addEventListener("click", async () => {
    say("");
    b.disabled = true;  // evita liberar créditos duas vezes com clique duplo
    try { await fn(); } catch (e) { say(e.message); }
    b.disabled = false;
  });
  return b;
};
const row = (labels, ...cells) => {
  const tr = document.createElement("tr");
  tr.append(...cells.map(cell));
  labels.forEach((label, i) => { tr.cells[i].dataset.label = label; });
  tr.lastElementChild.className = "actions";
  return tr;
};

async function refresh() {
  $("#auth").hidden = !!token;
  $("#app").hidden = $("#logout").hidden = !token;
  if (!token) return;
  let orders;
  [orders, stores] = await Promise.all([api("/orders"), api("/stores")]);
  $("#no-orders").hidden = orders.length > 0;
  $("#orders").closest("table").hidden = !orders.length;
  $("#orders").replaceChildren(...orders.map((o) => row(
    ["Loja", "Pacote", "Situação", ""],
    `${o.store} (${o.email})`,
    `${o.credits} por ${money(o.price)}`,
    STATUS[o.status],
    o.status === "pending" ? action("Confirmar pagamento", async () => {
      if (!confirm(`Liberar ${o.credits} créditos para ${o.store}?`)) return;
      await api(`/orders/${o.id}/confirm`, { method: "POST" });
      await refresh();
    }) : "",
  )));
  showStores();
}

function showStores() {
  const term = $("#search").value.trim().toLowerCase();
  const list = stores.filter((s) => `${s.name} ${s.email}`.toLowerCase().includes(term));
  $("#stores").replaceChildren(...list.map((s) => {
    const buttons = document.createElement("span");
    buttons.append(
      action("Ajustar créditos", async () => {
        const amount = Number(prompt(`Quantos créditos somar a ${s.name}? Use negativo para retirar.`));
        if (!Number.isInteger(amount) || !amount) return;
        await api(`/stores/${s.id}/credits`, { method: "POST", json: { amount, reason: "ajuste manual" } });
        await refresh();
      }),
      " ",
      action("Link de nova senha", async () => {
        $("#link").value = (await api(`/stores/${s.id}/reset-link`, { method: "POST" })).link;
        $("#link-box").hidden = false;
        $("#link").select();
      }),
    );
    return row(["Loja", "E-mail", "Créditos", ""], s.name, s.email, String(s.credits), buttons);
  }));
}

function logout() {
  token = null;
  sessionStorage.removeItem("admin");
  refresh();
}

$("#login").addEventListener("submit", async (event) => {
  event.preventDefault();
  say("");
  token = event.target.elements.token.value.trim();
  event.target.reset();
  try { await refresh(); sessionStorage.setItem("admin", token); }
  catch (error) { say(error.message); }
});
$("#logout").addEventListener("click", logout);
$("#search").addEventListener("input", showStores);
$("#message").addEventListener("click", () => say(""));
refresh().catch((e) => say(e.message));
