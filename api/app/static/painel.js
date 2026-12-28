const $ = (s) => document.querySelector(s);
const NAMES = { chest: "busto", waist: "cintura", hips: "quadril" };
const MEASURES = Object.keys(NAMES);
const LOW_CREDITS = 50;
let token = sessionStorage.getItem("token");
let editing = null;
let products = [];
let store = null;
let resetToken = location.hash.startsWith("#reset=") ? location.hash.slice(7) : "";
if (resetToken) history.replaceState(null, "", location.pathname);  // tira o token da barra de endereço

let hideTimer = null;
const say = (text, ok = false) => {
  clearTimeout(hideTimer);
  $("#message").textContent = text;
  $("#message").hidden = !text;
  $("#message").classList.toggle("ok", ok);
  if (text && ok) hideTimer = setTimeout(() => say(""), 4000);  // erro fica até ser fechado
};

// Evita clique duplo enquanto o pedido está em andamento
async function busy(button, work) {
  if (button) button.disabled = true;
  try { return await work(); }
  finally { if (button) button.disabled = false; }
}

async function api(path, { method = "GET", json, body, blob } = {}) {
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
  if (res.status === 204) return null;
  return blob ? res.blob() : res.json();
}

const node = (tag, text = "", cls = "") => {
  const n = document.createElement(tag);
  if (text) n.textContent = text;
  if (cls) n.className = cls;
  return n;
};
const cell = (...children) => { const td = node("td"); td.append(...children); return td; };
const action = (text, fn, cls) => {
  const b = node("button", text, cls);
  b.type = "button";
  b.addEventListener("click", () => busy(b, fn).catch((e) => say(e.message)));
  return b;
};

// ---------- abas ----------
function showTab() {
  const tabs = [...document.querySelectorAll("[data-tab]")];
  const wanted = location.hash.slice(1);
  const current = tabs.some((t) => t.dataset.tab === wanted) ? wanted : "resumo";
  tabs.forEach((t) => { t.hidden = t.dataset.tab !== current; });
  document.querySelectorAll("#tabs a").forEach((a) => {
    if (a.hash === `#${current}`) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
}
addEventListener("hashchange", () => { say(""); showTab(); });

// ---------- carregamento ----------
async function refresh() {
  $("#reset-box").hidden = !resetToken;
  $("#auth").hidden = !!token || !!resetToken;
  $("#app").hidden = $("#logout").hidden = !token || !!resetToken;
  if (!token || resetToken) return;
  [store, products] = await Promise.all([api("/store"), api("/products")]);
  $("#who").textContent = store.name;
  $("#account").textContent = store.email;
  $("#origins").elements.origins.value = store.allowed_origins.join("\n");
  showOverview();
  showProducts();
  showSnippets();
  await showBilling();
  $("#history").replaceChildren(...store.history.map((h) => {
    const li = node("li");
    li.append(node("span", `${new Date(h.at).toLocaleString("pt-BR")} — ${h.reason}`), node("strong", `${h.delta > 0 ? "+" : ""}${h.delta}`));
    return li;
  }));
  showTab();
}

function showOverview() {
  const { days } = store.usage;
  const sum = (list) => list.reduce((total, d) => total + d.count, 0);
  $("#credits").textContent = store.credits.toLocaleString("pt-BR");
  $("#used7").textContent = sum(days.slice(-7));
  $("#used30").textContent = sum(days);
  $("#total").textContent = products.length;

  const perDay = sum(days.slice(-7)) / 7;
  const left = perDay > 0 ? Math.floor(store.credits / perDay) : null;
  // Com consumo recente vale a duração estimada; sem consumo, o saldo
  $("#low").hidden = store.credits > 0 && (left !== null ? left > 7 : store.credits > LOW_CREDITS);
  $("#low").textContent = store.credits === 0
    ? "Sem créditos: o widget não aparece na sua loja."
    : `Créditos acabando${left !== null ? `: no ritmo dos últimos 7 dias, duram cerca de ${left} dia(s)` : ""}.`;

  const peak = Math.max(1, ...days.map((d) => d.count));
  const br = (date) => date.split("-").reverse().join("/");
  $("#from").textContent = br(days[0].date);
  $("#peak").textContent = sum(days) ? `maior dia: ${peak}` : "Sem imagens no período";
  $("#chart").setAttribute("aria-label", `${sum(days)} imagens processadas nos últimos 30 dias`);
  $("#chart").replaceChildren(...days.map((d) => {
    const bar = node("div", "", d.count ? "used" : "");
    bar.style.height = `${Math.round((100 * d.count) / peak)}%`;
    bar.title = `${br(d.date)}: ${d.count}`;
    return bar;
  }));

  const checks = [
    [products.length > 0, "Cadastrar um produto com a tabela de medidas", "#produtos"],
    [store.allowed_origins.length > 0, "Autorizar o endereço da sua loja", "#instalar"],
    [sum(days) > 0, "Instalar o código e receber a primeira foto", "#instalar"],
  ];
  $("#steps").hidden = checks.every(([done]) => done);
  $("#checklist").replaceChildren(...checks.map(([done, text, href]) => {
    const li = node("li", "", done ? "done" : "");
    const link = node("a", text);
    link.href = href;
    li.append(link);
    return li;
  }));
}

// ---------- produtos ----------
const thumbs = new Map();  // evita baixar a mesma foto a cada atualização

function thumbnail(product) {
  if (!product.has_image) return node("span", "—", "nothumb");
  const img = node("img", "", "thumb");
  img.alt = product.name;
  if (!thumbs.has(product.id)) {
    thumbs.set(product.id, api(`/products/${product.id}/image`, { blob: true }).then((b) => URL.createObjectURL(b)));
  }
  thumbs.get(product.id).then((url) => { img.src = url; }).catch(() => thumbs.delete(product.id));
  return img;
}

function showProducts() {
  const term = $("#search").value.trim().toLowerCase();
  const list = products.filter((p) => `${p.name} ${p.external_id}`.toLowerCase().includes(term));
  $("#empty").hidden = list.length > 0;
  $("#empty").textContent = term ? "Nenhum produto com esse nome ou código."
    : "Você ainda não tem produtos. Crie o primeiro ou importe uma planilha.";
  $("#products").closest("table").hidden = !list.length;
  $("#products").replaceChildren(...list.map((p) => {
    const tr = node("tr");
    const tags = node("span");
    tags.append(...p.sizes.map((s) => node("span", s.label, "tag")));
    tr.append(
      cell(thumbnail(p)),
      cell(p.external_id),
      cell(p.name),
      cell(tags),
      cell(
        action("Editar", async () => openEditor(p), "ghost"),
        action("Duplicar", async () => openEditor({ ...p, id: null, external_id: "" }), "ghost"),
        action("Excluir", async () => {
          if (!confirm(`Excluir ${p.name}?`)) return;
          await api(`/products/${p.id}`, { method: "DELETE" });
          thumbs.delete(p.id);
          if (editing === p.id) closeEditor();
          await refresh();
        }, "danger"),
      ),
    );
    ["Foto", "Código", "Nome", "Tamanhos", ""].forEach((label, i) => { tr.cells[i].dataset.label = label; });
    tr.cells[4].className = "actions";
    return tr;
  }));
}

function sizeRow(size = {}) {
  const tr = node("tr");
  const input = (name, value, type = "number") => {
    const i = node("input");
    i.name = name;
    i.type = type;
    if (type === "number") { i.step = "0.5"; i.min = "20"; i.max = "250"; }
    i.value = value ?? "";
    i.setAttribute("aria-label", name);
    return i;
  };
  const label = input("tamanho", size.label, "text");
  label.required = true;
  label.maxLength = 12;
  tr.append(cell(label));
  for (const key of MEASURES) {
    tr.append(cell(input(`${NAMES[key]} mínimo`, size[key]?.[0]), " a ", input(`${NAMES[key]} máximo`, size[key]?.[1])));
  }
  tr.append(cell(action("Remover", async () => tr.remove(), "ghost")));
  return tr;
}

function readSizes() {
  return [...$("#sizes").rows].map((tr) => {
    const [label, ...values] = [...tr.querySelectorAll("input")].map((i) => i.value.trim());
    const size = { label };
    MEASURES.forEach((key, n) => {
      const [low, high] = [values[2 * n], values[2 * n + 1]];
      if (!low && !high) return;
      if (!low || !high) throw new Error(`Tamanho ${label}: preencha o mínimo e o máximo de ${NAMES[key]}.`);
      size[key] = [Number(low), Number(high)];
    });
    return size;
  });
}

function openEditor(product) {
  const form = $("#product");
  form.reset();
  editing = product?.id ?? null;
  if (product) for (const k of ["external_id", "name", "category", "fit", "sex"]) form.elements[k].value = product[k];
  const sizes = product?.sizes ?? [{ label: "P" }, { label: "M" }, { label: "G" }];
  $("#sizes").replaceChildren(...sizes.map(sizeRow));
  $("#form-title").textContent = editing ? `Editando ${product.name}` : "Novo produto";
  $("#editor").hidden = false;
  $("#editor").scrollIntoView({ behavior: "smooth" });
  form.elements.external_id.focus({ preventScroll: true });
}

function closeEditor() {
  editing = null;
  $("#editor").hidden = true;
}

// ---------- planilha ----------
const COLUMNS = ["codigo", "nome", "tipo", "modelagem", "publico", "tamanho", "busto", "cintura", "quadril"];
const OPTIONS = {
  category: { "de cima": "top", "parte de cima": "top", top: "top", "de baixo": "bottom", "parte de baixo": "bottom", bottom: "bottom", "peça única": "one-piece", "one-piece": "one-piece" },
  fit: { "": "regular", regular: "regular", justa: "slim", slim: "slim", ampla: "loose", loose: "loose" },
  sex: { "": "unisex", unissex: "unisex", unisex: "unisex", feminino: "female", female: "female", masculino: "male", male: "male" },
};

function parseCsv(text) {
  const clean = text.replace(/^\uFEFF/, "");
  const sep = clean.split("\n")[0].includes(";") ? ";" : ",";
  const rows = [];
  let row = [], value = "", quoted = false;
  for (let i = 0; i < clean.length; i++) {
    const c = clean[i];
    if (quoted) {
      if (c === '"' && clean[i + 1] === '"') { value += '"'; i++; }
      else if (c === '"') quoted = false;
      else value += c;
    } else if (c === '"') quoted = true;
    else if (c === sep) { row.push(value); value = ""; }
    else if (c === "\n") { row.push(value); rows.push(row); row = []; value = ""; }
    else if (c !== "\r") value += c;
  }
  if (value || row.length) rows.push([...row, value]);
  return rows.filter((r) => r.some((v) => v.trim()));
}

function range(text, where) {
  if (!text) return null;
  const m = text.match(/^([\d.,]+)\s*(?:-|a)\s*([\d.,]+)$/);
  if (!m) throw new Error(`${where}: use o formato 70-75 (recebi "${text}").`);
  return [m[1], m[2]].map((n) => Number(n.replace(",", ".")));
}

function csvProducts(text) {
  const [head, ...rows] = parseCsv(text);
  const index = Object.fromEntries(head.map((h, i) => [h.trim().toLowerCase(), i]));
  const missing = COLUMNS.filter((c) => !(c in index));
  if (missing.length) throw new Error(`Faltam colunas: ${missing.join(", ")}.`);
  const found = new Map();
  rows.forEach((row, n) => {
    const get = (name) => (row[index[name]] ?? "").trim();
    const where = `Linha ${n + 2}`;
    const code = get("codigo");
    if (!code) throw new Error(`${where}: falta o código.`);
    if (!found.has(code)) {
      const pick = (field, column) => {
        const value = OPTIONS[field][get(column).toLowerCase()];
        if (!value) throw new Error(`${where}: não entendi ${column} "${get(column)}".`);
        return value;
      };
      found.set(code, {
        external_id: code, name: get("nome"), category: pick("category", "tipo"),
        fit: pick("fit", "modelagem"), sex: pick("sex", "publico"), sizes: [],
      });
    }
    const size = { label: get("tamanho") };
    for (const key of MEASURES) {
      const value = range(get(NAMES[key]), where);
      if (value) size[key] = value;
    }
    found.get(code).sizes.push(size);
  });
  return [...found.values()];
}

const csvValue = (v) => (/[;"\n]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v);

function download(name, rows) {
  const text = "\uFEFF" + [COLUMNS, ...rows].map((r) => r.map((v) => csvValue(String(v))).join(";")).join("\r\n");
  const link = node("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

async function importCsv(file) {
  const log = $("#import-log");
  log.replaceChildren(node("li", "Lendo o arquivo…"));
  const list = csvProducts(await file.text());  // erro de formato: nada é enviado
  const existing = new Map(products.map((p) => [p.external_id, p.id]));
  let saved = 0;
  const errors = [];
  for (const product of list) {
    log.replaceChildren(node("li", `Enviando ${saved + errors.length + 1} de ${list.length}…`));
    const id = existing.get(product.external_id);
    try {
      await api(id ? `/products/${id}` : "/products", { method: id ? "PUT" : "POST", json: product });
      saved++;
    } catch (error) {
      errors.push(`${product.external_id}: ${error.message}`);
    }
  }
  log.replaceChildren(node("li", `${saved} de ${list.length} produto(s) salvos.`), ...errors.map((e) => node("li", e)));
  await refresh();
}

// ---------- instalação ----------
const attr = (v) => v.replaceAll("&", "&amp;").replaceAll('"', "&quot;").replaceAll("<", "&lt;");
const DEFAULT_TEXT = "Descubra seu tamanho";
let platform = "html";

const HOW_TO = {
  html: ["Escolha um produto, se a página for de uma peça específica.", "Cole o código antes de </body>.", "Salve e publique a página."],
  shopify: ["Cadastre aqui cada produto usando como código o final do endereço dele na loja (em /products/camisa-linho, o código é camisa-linho).",
    "No admin da Shopify: Loja virtual > Temas > Editar código > layout/theme.liquid.", "Cole o código antes de </body> e salve. Ele vale para todas as páginas de produto."],
  woo: ["Cadastre aqui cada produto com o mesmo SKU do WooCommerce.",
    "Cole o código num plugin de trechos de código (como o Code Snippets) ou no functions.php do tema filho.", "Ative: o botão aparece nas páginas de produto que têm SKU."],
  other: ["Procure na sua plataforma o campo para scripts ou HTML personalizado.", "Cole o código. Sem produto escolhido, o botão recomenda entre todos os produtos cadastrados.",
    "Para recomendar a peça da página, peça ao desenvolvedor para preencher data-product-id com o código do produto."],
};

function showSnippets() {
  const select = $("#snippet-product");
  const chosen = select.value;
  select.replaceChildren(new Option("Todos (loja inteira)", ""),
    ...products.map((p) => new Option(`${p.name} (${p.external_id})`, p.external_id)));
  select.value = products.some((p) => p.external_id === chosen) ? chosen : "";
  writeSnippets();
}

function buttonOptions() {
  return {
    text: $("#text").value.trim(),
    color: $("#color").value,
    position: $("#position").value,
    bottom: String(Math.min(400, Math.max(0, parseInt($("#bottom").value, 10) || 0))),
    hint: $("#hint").checked ? "" : "off",
  };
}

function writeSnippets() {
  const code = $("#snippet-product").value;
  const o = buttonOptions();
  const src = store.snippet.match(/src="([^"]+)"/)[1];
  const data = { "store-key": store.public_key };
  if (o.color !== "#1f2a44") data.color = o.color;
  if (o.text && o.text !== DEFAULT_TEXT) data.text = o.text;
  if (o.position === "left") data.position = "left";
  if (o.bottom !== "20") data.bottom = o.bottom;
  if (o.hint) data.hint = o.hint;
  const attrs = Object.entries(data).map(([k, v]) => ` data-${k}="${attr(v)}"`).join("");
  const tag = (extra) => `<script src="${src}"${attrs}${extra} defer></script>`;
  const product = code ? ` data-product-id="${attr(code)}"` : "";

  const snippets = {
    html: tag(product),
    other: tag(product),
    shopify: tag('{% if product %} data-product-id="{{ product.handle }}"{% endif %}'),
    // Em PHP, o "%" do restante do código precisa ser dobrado para o printf
    woo: `add_action('wp_footer', function () {
  if (!function_exists('is_product') || !is_product()) return;
  $produto = wc_get_product(get_the_ID());
  if (!$produto || !$produto->get_sku()) return;
  printf('${tag(' data-product-id="\u0000"').replaceAll("'", "&#39;").replaceAll("%", "%%").replace("\u0000", "%s")}',
    esc_attr($produto->get_sku()));
});`,
  };
  $("#snippet").value = snippets[platform];
  $("#product-picker").hidden = !["html", "other"].includes(platform);
  $("#inline-box").hidden = !["html", "other"].includes(platform);
  $("#snippet-inline").value = `<div id="virfi"></div>\n${tag(`${product} data-target="#virfi"`)}`;
  $("#how-to").replaceChildren(...HOW_TO[platform].map((text) => node("li", text)));

  const query = new URLSearchParams({ key: store.public_key, product: code, color: o.color, text: o.text,
    position: o.position, bottom: o.bottom, hint: o.hint });
  $("#try").href = `/demo?${query}`;
  $("#try-inline").href = `/demo?${query}&inline=1`;

  const preview = $("#preview-button");
  preview.textContent = o.text || DEFAULT_TEXT;
  preview.style.background = o.color;
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(o.color.slice(i, i + 2), 16));
  preview.style.color = 0.299 * r + 0.587 * g + 0.114 * b > 150 ? "#111" : "#fff";
  preview.style.left = o.position === "left" ? "12px" : "auto";
  preview.style.right = o.position === "left" ? "auto" : "12px";
  preview.style.bottom = `${12 + Math.min(120, Number(o.bottom) / 2)}px`;
}

// ---------- créditos ----------
const STATUS = { pending: "aguardando pagamento", paid: "paga", cancelled: "cancelada", refunded: "devolvida" };
const money = (v) => v.toLocaleString("pt-BR", { style: "currency", currency: "BRL" });

async function showBilling() {
  const billing = await api("/billing");
  $("#packs").replaceChildren(...billing.packs.flatMap((pack) => [
    action(`${pack.credits.toLocaleString("pt-BR")} créditos por ${money(pack.price)}`, async () => {
      say("");
      const order = await api("/orders", { method: "POST", json: { credits: pack.credits } });
      if (order.checkout_url) location.href = order.checkout_url;
      else await refresh();
    }),
    " ",
  ]));
  $("#instructions").textContent = billing.online ? ""
    : billing.instructions || "Depois de criar o pedido, combine o pagamento com a Virfi.";
  $("#orders").replaceChildren(...billing.orders.map((o) => {
    const li = node("li");
    li.append(node("span", `${new Date(o.created_at).toLocaleDateString("pt-BR")} — ${o.credits} créditos, ${money(o.price)}: ${STATUS[o.status]}`));
    if (o.status !== "pending") return li;
    if (o.checkout_url) {
      const pay = node("a", "Pagar");
      pay.href = o.checkout_url;
      li.append(pay, " ", action("Verificar pagamento", async () => {
        await api(`/orders/${o.id}/check`, { method: "POST" });
        await refresh();
      }), " ");
    }
    li.append(action("Cancelar", async () => {
      await api(`/orders/${o.id}`, { method: "DELETE" });
      await refresh();
    }));
    return li;
  }));
}

// ---------- sessão e formulários ----------
function logout() {
  token = null;
  sessionStorage.removeItem("token");
  thumbs.clear();
  closeEditor();
  $("#who").textContent = "";
  refresh();
}

function keep(newToken) {
  token = newToken;
  sessionStorage.setItem("token", token);
}

function onSubmit(id, handler) {
  $(id).addEventListener("submit", async (event) => {
    event.preventDefault();
    say("");
    try {
      const done = await busy(event.submitter, () => handler(event.target));
      await refresh();
      if (done) say(done, true);
    } catch (error) { say(error.message); }
  });
}

for (const id of ["#login", "#register"]) {
  onSubmit(id, async (form) => {
    const data = Object.fromEntries(new FormData(form));
    keep((await api(`/auth/${form.id}`, { method: "POST", json: data })).token);
    form.reset();
  });
}
document.querySelectorAll("[data-auth]").forEach((b) => b.addEventListener("click", () => {
  say("");
  for (const id of ["login", "register", "forgot"]) $(`#${id}`).hidden = id !== b.dataset.auth;
}));
$("#message").addEventListener("click", () => say(""));
for (const id of ["#color", "#text", "#position", "#bottom", "#hint"]) $(id).addEventListener("input", writeSnippets);
$("#platforms").addEventListener("click", (event) => {
  const chosen = event.target.closest("[data-platform]");
  if (!chosen) return;
  platform = chosen.dataset.platform;
  for (const b of $("#platforms").children) b.setAttribute("aria-pressed", String(b === chosen));
  writeSnippets();
});
onSubmit("#forgot", async (form) => {
  const res = await api("/auth/forgot", { method: "POST", json: Object.fromEntries(new FormData(form)) });
  form.hidden = true;
  $("#login").hidden = false;
  return res.email ? "Se houver uma conta com esse e-mail, o link chegará em instantes."
    : "O envio de e-mail não está configurado. Peça o link à Virfi.";
});
onSubmit("#reset", async (form) => {
  const { password } = Object.fromEntries(new FormData(form));
  keep((await api("/auth/reset", { method: "POST", json: { token: resetToken, password } })).token);
  resetToken = "";
  form.reset();
});
onSubmit("#password", async (form) => {
  keep((await api("/store/password", { method: "POST", json: Object.fromEntries(new FormData(form)) })).token);
  form.reset();
  return "Senha trocada.";
});
onSubmit("#origins", async (form) => {
  await api("/store", { method: "PUT", json: { allowed_origins: form.elements.origins.value.split("\n") } });
  return "Sites salvos.";
});
onSubmit("#product", async (form) => {
  const { external_id, name, category, fit, sex } = Object.fromEntries(new FormData(form));
  const image = form.elements.image.files[0];
  const saved = await api(editing ? `/products/${editing}` : "/products",
    { method: editing ? "PUT" : "POST", json: { external_id, name, category, fit, sex, sizes: readSizes() } });
  editing = saved.id;  // se a foto falhar, salvar de novo não duplica o produto
  if (image) {
    const body = new FormData();
    body.append("image", image);
    await api(`/products/${saved.id}/image`, { method: "PUT", body });
    thumbs.delete(saved.id);
  }
  closeEditor();
  return "Produto salvo.";
});

$("#new-product").addEventListener("click", () => openEditor(null));
$("#cancel").addEventListener("click", closeEditor);
$("#add-size").addEventListener("click", () => $("#sizes").append(sizeRow()));
$("#search").addEventListener("input", showProducts);
$("#snippet-product").addEventListener("change", writeSnippets);
document.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
  const field = $(b.dataset.copy);
  try {
    await navigator.clipboard.writeText(field.value);
    b.textContent = "Copiado";
  } catch {
    field.select();  // sem https o navegador não libera a área de transferência
    b.textContent = "Selecionado: use Ctrl+C";
  }
  setTimeout(() => { b.textContent = "Copiar"; }, 2000);
}));
$("#template").addEventListener("click", () => download("modelo-produtos.csv", [
  ["BLUSA-01", "Blusa canelada", "parte de cima", "regular", "feminino", "P", "82-88", "64-70", ""],
  ["BLUSA-01", "Blusa canelada", "parte de cima", "regular", "feminino", "M", "88-94", "70-76", ""],
]));
$("#export").addEventListener("click", () => {
  const words = { top: "parte de cima", bottom: "parte de baixo", "one-piece": "peça única", slim: "justa", regular: "regular",
    loose: "ampla", female: "feminino", male: "masculino", unisex: "unissex" };
  download("produtos.csv", products.flatMap((p) => p.sizes.map((s) => [
    p.external_id, p.name, words[p.category], words[p.fit], words[p.sex], s.label,
    ...MEASURES.map((k) => (s[k] ? `${s[k][0]}-${s[k][1]}` : "")),
  ])));
});
$("#import").addEventListener("change", async (event) => {
  const [file] = event.target.files;
  if (!file) return;
  say("");
  try { await importCsv(file); }
  catch (error) { $("#import-log").replaceChildren(); say(error.message); }
  event.target.value = "";
});
$("#logout").addEventListener("click", logout);
refresh().catch((e) => say(e.message));
