const $ = (s) => document.querySelector(s);
const STATUS = { pending: "pendente", paid: "paga", cancelled: "cancelada", refunded: "devolvida" };
let token = sessionStorage.getItem("admin");

const say = (text) => { $("#message").textContent = text; $("#message").hidden = !text; };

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
  b.textContent = text;
  b.addEventListener("click", () => { say(""); fn().catch((e) => say(e.message)); });
  return b;
};
const row = (...cells) => { const tr = document.createElement("tr"); tr.append(...cells.map(cell)); return tr; };

async function refresh() {
  $("#auth").hidden = !!token;
  $("#app").hidden = $("#logout").hidden = !token;
  if (!token) return;
  const [orders, stores] = await Promise.all([api("/orders"), api("/stores")]);
  $("#orders").replaceChildren(...orders.map((o) => row(
    `${o.store} (${o.email})`,
    `${o.credits} por R$ ${o.price.toFixed(2)}`,
    STATUS[o.status],
    o.status === "pending" ? action("Confirmar pagamento", async () => {
      if (!confirm(`Liberar ${o.credits} créditos para ${o.store}?`)) return;
      await api(`/orders/${o.id}/confirm`, { method: "POST" });
      await refresh();
    }) : "",
  )));
  $("#stores").replaceChildren(...stores.map((s) => {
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
    return row(s.name, s.email, String(s.credits), buttons);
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
refresh().catch((e) => say(e.message));
