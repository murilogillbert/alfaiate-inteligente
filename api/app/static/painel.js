const $ = (s) => document.querySelector(s);
const FIELDS = { busto: "chest", torax: "chest", "tórax": "chest", cintura: "waist", quadril: "hips" };
const NAMES = { chest: "busto", waist: "cintura", hips: "quadril" };
let token = sessionStorage.getItem("token");
let editing = null;

const say = (text) => { $("#message").textContent = text; $("#message").hidden = !text; };

async function api(path, { method = "GET", json, body } = {}) {
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (json) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  const res = await fetch("/api" + path, { method, headers, body });
  if (res.status === 401 && token) logout();
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail;
    throw new Error(detail || `Erro ${res.status}`);
  }
  return res.status === 204 ? null : res.json();
}

function parseSizes(text) {
  return text.split("\n").filter((l) => l.trim()).map((line) => {
    const [label, ...parts] = line.split(";").map((p) => p.trim());
    const size = { label };
    for (const part of parts.filter(Boolean)) {
      const m = part.match(/^(\S+)\s+([\d.,]+)\s*-\s*([\d.,]+)$/);
      const field = m && FIELDS[m[1].toLowerCase()];
      if (!field) throw new Error(`Não entendi "${part}" no tamanho ${label}.`);
      size[field] = [m[2], m[3]].map((n) => Number(n.replace(",", ".")));
    }
    return size;
  });
}

const formatSizes = (sizes) => sizes.map((s) =>
  [s.label, ...Object.keys(NAMES).filter((k) => s[k]).map((k) => `${NAMES[k]} ${s[k][0]}-${s[k][1]}`)].join("; ")).join("\n");

const cell = (text) => { const td = document.createElement("td"); td.textContent = text; return td; };
const action = (text, fn) => {
  const b = document.createElement("button");
  b.type = "button";
  b.textContent = text;
  b.addEventListener("click", () => fn().catch((e) => say(e.message)));
  return b;
};

async function refresh() {
  $("#auth").hidden = !!token;
  $("#app").hidden = $("#logout").hidden = !token;
  if (!token) return;
  const [store, products] = await Promise.all([api("/store"), api("/products")]);
  $("#who").textContent = store.name;
  $("#credits").textContent = store.credits;
  $("#snippet").value = store.snippet;
  $("#origins").elements.origins.value = store.allowed_origins.join("\n");
  $("#history").replaceChildren(...store.history.slice(0, 8).map((h) => {
    const li = document.createElement("li");
    li.textContent = `${new Date(h.at).toLocaleString("pt-BR")} — ${h.reason}: ${h.delta > 0 ? "+" : ""}${h.delta}`;
    return li;
  }));
  $("#products").replaceChildren(...products.map((p) => {
    const tr = document.createElement("tr");
    const buttons = cell("");
    buttons.append(
      action("Editar", async () => {
        const f = $("#product");
        editing = p.id;
        for (const k of ["external_id", "name", "category", "fit", "sex"]) f.elements[k].value = p[k];
        f.elements.sizes.value = formatSizes(p.sizes);
        $("#form-title").textContent = `Editando ${p.name}`;
        f.scrollIntoView();
      }),
      " ",
      action("Excluir", async () => {
        if (!confirm(`Excluir ${p.name}?`)) return;
        await api(`/products/${p.id}`, { method: "DELETE" });
        await refresh();
      }),
    );
    tr.append(cell(p.external_id), cell(p.name + (p.has_image ? " (com foto)" : "")), cell(p.sizes.map((s) => s.label).join(", ")), buttons);
    return tr;
  }));
}

function logout() {
  token = null;
  sessionStorage.removeItem("token");
  $("#who").textContent = "";
  refresh();
}

function onSubmit(id, handler) {
  $(id).addEventListener("submit", async (event) => {
    event.preventDefault();
    say("");
    try { await handler(event.target); await refresh(); }
    catch (error) { say(error.message); }
  });
}

for (const id of ["#login", "#register"]) {
  onSubmit(id, async (form) => {
    const data = Object.fromEntries(new FormData(form));
    token = (await api(`/auth/${form.id}`, { method: "POST", json: data })).token;
    sessionStorage.setItem("token", token);
    form.reset();
  });
}
onSubmit("#origins", (form) =>
  api("/store", { method: "PUT", json: { allowed_origins: form.elements.origins.value.split("\n") } }));
onSubmit("#product", async (form) => {
  const { sizes, image, ...data } = Object.fromEntries(new FormData(form));
  const saved = await api(editing ? `/products/${editing}` : "/products",
    { method: editing ? "PUT" : "POST", json: { ...data, sizes: parseSizes(sizes) } });
  editing = saved.id;
  if (image.size) {
    const body = new FormData();
    body.append("image", image);
    await api(`/products/${saved.id}/image`, { method: "PUT", body });
  }
  form.reset();
});
$("#product").addEventListener("reset", () => { editing = null; $("#form-title").textContent = "Novo produto"; });
$("#logout").addEventListener("click", logout);
refresh().catch((e) => say(e.message));
