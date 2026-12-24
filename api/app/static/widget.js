/* Virfi - botão flutuante de recomendação de tamanho.
   <script src=".../widget.js" data-store-key="pk_..." data-product-id="SKU" defer></script> */
(() => {
  const script = document.currentScript;
  const key = script.dataset.storeKey;
  const productId = script.dataset.productId || "";
  const origin = new URL(script.src).origin;
  const api = origin + "/api/public";
  if (!key) return;

  const call = async (path, options = {}) => {
    const res = await fetch(api + path, { ...options, headers: { "X-Store-Key": key } });
    if (!res.ok) {
      const body = await res.json().catch(() => ({}));
      throw new Error(typeof body.detail === "string" ? body.detail : "Confira os dados e tente novamente.");
    }
    return res.status === 204 ? null : res;
  };

  // Shadow DOM: o CSS da loja não interfere no widget e vice-versa
  const host = document.createElement("div");
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
    <style>
      :host { all: initial; }
      * { box-sizing: border-box; font-family: system-ui, sans-serif; }
      .fab { position: fixed; right: 20px; bottom: 20px; z-index: 2147483000; border: 0; border-radius: 28px;
             padding: 14px 20px; background: #1f2a44; color: #fff; font-size: 15px; cursor: pointer;
             box-shadow: 0 4px 14px rgba(0,0,0,.25); }
      .panel { position: fixed; right: 20px; bottom: 84px; z-index: 2147483000; width: min(360px, calc(100vw - 40px));
               max-height: min(620px, calc(100vh - 110px)); overflow: auto; background: #fff; color: #1c1c1e;
               border-radius: 14px; box-shadow: 0 10px 40px rgba(0,0,0,.25); padding: 18px; font-size: 14px; }
      h2 { margin: 0 0 6px; font-size: 18px; } h3 { margin: 14px 0 6px; font-size: 15px; }
      p { margin: 6px 0; line-height: 1.4; }
      label { display: block; margin: 10px 0 4px; font-weight: 600; }
      input[type=number], select, input[type=file] { width: 100%; padding: 8px; border: 1px solid #c8c8cd; border-radius: 8px; }
      .check { display: flex; gap: 8px; font-weight: 400; margin-top: 12px; }
      button.main { width: 100%; margin-top: 14px; padding: 11px; border: 0; border-radius: 8px; background: #1f2a44; color: #fff; cursor: pointer; }
      button.link { border: 0; background: none; color: #1f2a44; text-decoration: underline; cursor: pointer; padding: 6px 0; }
      button:disabled { opacity: .5; cursor: default; }
      .size { display: flex; justify-content: space-between; padding: 8px 10px; border: 1px solid #e2e2e6; border-radius: 8px; margin: 6px 0; }
      .warn { background: #fff4d6; border-radius: 8px; padding: 8px 10px; }
      .error { background: #fde2e1; border-radius: 8px; padding: 8px 10px; }
      img.preview { width: 100%; border-radius: 8px; }
      [hidden] { display: none !important; }
    </style>
    <button class="fab" type="button" aria-expanded="false">Qual é o meu tamanho?</button>
    <section class="panel" role="dialog" aria-label="Alfaiate Inteligente" hidden>
      <form>
        <h2>Alfaiate Inteligente</h2>
        <p>Envie uma foto de corpo inteiro e descubra o tamanho ideal.</p>
        <p>Use roupa justa, braços um pouco afastados, câmera na altura da cintura a cerca de 3 metros.</p>
        <label>Altura (cm)<input name="height_cm" type="number" min="120" max="220" required></label>
        <label>Modelagem do corpo
          <select name="sex" required><option value="">Selecione</option><option value="female">Feminina</option><option value="male">Masculina</option></select>
        </label>
        <label>Peso (kg, opcional)<input name="weight_kg" type="number" min="30" max="250" step="0.1"></label>
        <label>Foto de frente<input name="front" type="file" accept="image/*" required></label>
        <label>Foto de lado (opcional, melhora a precisão)<input name="side" type="file" accept="image/*"></label>
        <label class="check"><input name="consent" type="checkbox" value="true" required>
          Autorizo o uso das fotos para calcular minhas medidas. Elas são apagadas após o processamento e o resultado em até 24 horas.
          <a href="${origin}/privacidade" target="_blank" rel="noopener">Aviso de privacidade</a></label>
        <button class="main" type="submit">Calcular</button>
      </form>
      <div class="out" aria-live="polite"></div>
    </section>`;

  const $ = (sel) => root.querySelector(sel);
  const fab = $(".fab"), panel = $(".panel"), form = $("form"), out = $(".out");
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  let tryon = false, jobId = null;

  fab.addEventListener("click", () => {
    panel.hidden = !panel.hidden;
    fab.setAttribute("aria-expanded", String(!panel.hidden));
  });

  const wait = async (id) => {
    for (let i = 0; i < 400; i++) {
      const job = await (await call(`/jobs/${id}`)).json();
      if (job.status === "done") return job;
      if (job.status === "failed") throw new Error(job.error);
      await new Promise((r) => setTimeout(r, 1500));
    }
    throw new Error("O processamento está demorando. Tente novamente mais tarde.");
  };

  const LABELS = { height: "Altura", chest: "Busto/tórax", under_bust: "Sob o busto", waist: "Cintura", hips: "Quadril",
    thigh: "Coxa", neck: "Pescoço", shoulder_width: "Ombros", arm_length: "Braço", inseam: "Entrepernas" };

  const tryOnButton = (product) => {
    const button = el("button", `Ver em mim: ${product.name}`, "link");
    button.type = "button";
    button.addEventListener("click", async () => {
      button.disabled = true;
      button.textContent = "Gerando a visualização…";
      try {
        const data = new FormData();
        data.append("front", form.elements.front.files[0]);
        data.append("product_id", product.product_id);
        data.append("consent", "true");
        const { job_id } = await (await call("/tryon", { method: "POST", body: data })).json();
        await wait(job_id);
        const blob = await (await call(`/jobs/${job_id}/image`)).blob();
        const img = el("img", "", "preview");
        img.alt = `Visualização de ${product.name}`;
        img.src = URL.createObjectURL(blob);
        button.replaceWith(img, el("p", "Imagem ilustrativa: não representa o caimento. Use o tamanho recomendado."));
      } catch (error) {
        button.replaceWith(el("p", error.message, "error"));
      }
    });
    return button;
  };

  const show = (job) => {
    const { measurements, warnings, confidence } = job.result;
    out.replaceChildren(el("h2", "Seu resultado"), el("p", `Confiança da leitura: ${confidence}`));
    warnings.forEach((w) => out.append(el("p", w, "warn")));
    out.append(el("h3", "Tamanhos recomendados"));
    const found = job.recommendations.filter((r) => r.sizes.length);
    if (!found.length) out.append(el("p", "Nenhum tamanho com boa compatibilidade nesta peça."));
    found.forEach((product) => {
      out.append(el("p", product.name));
      product.sizes.slice(0, 3).forEach((s) => {
        const row = el("div", "", "size");
        row.append(el("strong", `Tamanho ${s.size}`), el("span", `${s.compatibility}% ${s.notes.join(", ")}`));
        out.append(row);
      });
      if (tryon && product.product_id === productId) out.append(tryOnButton(product));
    });
    out.append(el("h3", "Suas medidas (estimativas)"));
    Object.entries(LABELS).forEach(([k, label]) => {
      if (measurements[k]) out.append(el("p", `${label}: ${(measurements[k].value * 100).toFixed(1)} cm`));
    });
    const again = el("button", "Refazer", "link");
    again.type = "button";
    again.addEventListener("click", () => { out.replaceChildren(); form.hidden = false; });
    const erase = el("button", "Apagar meus dados agora", "link");
    erase.type = "button";
    erase.addEventListener("click", async () => {
      await call(`/jobs/${jobId}`, { method: "DELETE" });
      form.reset();
      out.replaceChildren(el("p", "Dados apagados."));
      form.hidden = false;
    });
    out.append(again, document.createTextNode("  "), erase);
  };

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const data = new FormData(form);
    if (!form.elements.side.files.length) data.delete("side");
    if (!data.get("weight_kg")) data.delete("weight_kg");
    data.append("product_id", productId);
    form.hidden = true;
    out.replaceChildren(el("p", "Analisando suas fotos…"));
    try {
      jobId = (await (await call("/measurements", { method: "POST", body: data })).json()).job_id;
      show(await wait(jobId));
    } catch (error) {
      out.replaceChildren(el("p", error.message, "error"));
      form.hidden = false;
    }
  });

  call(`/config?product_id=${encodeURIComponent(productId)}`)
    .then((res) => res.json())
    .then((config) => {
      if (!config.available) return; // sem créditos: não mostra o botão
      tryon = config.tryon;
      if (config.product && config.product.sex !== "unisex") form.elements.sex.value = config.product.sex;
      document.body.append(host);
    })
    .catch((error) => console.warn("Virfi:", error.message));
})();
