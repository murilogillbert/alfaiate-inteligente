/* Virfi - recomendação de tamanho por foto.
   Botão flutuante:
     <script src=".../widget.js" data-store-key="pk_..." data-product-id="SKU" defer></script>
   Cor dos botões (opcional): data-color="#aa3355"
   Dentro de um bloco da página:
     <div id="virfi"></div>
     <script src=".../widget.js" data-store-key="pk_..." data-target="#virfi" defer></script> */
(() => {
  const script = document.currentScript;
  const key = script.dataset.storeKey;
  const productId = script.dataset.productId || "";
  const target = script.dataset.target;
  const color = /^#[0-9a-f]{6}$/i.test(script.dataset.color) ? script.dataset.color : "#1f2a44";
  // Texto claro ou escuro conforme a cor escolhida pela loja
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16));
  const onColor = 0.299 * r + 0.587 * g + 0.114 * b > 150 ? "#111" : "#fff";
  const origin = new URL(script.src).origin;
  // Preenchido pelo servidor quando as fotos são processadas em outro endereço
  const server = "__PROCESSAMENTO__";
  const api = (server.startsWith("http") ? server : origin) + "/api/public";
  if (!key) return;

  const OFFLINE = "A medição está indisponível no momento. Tente novamente mais tarde.";

  const call = async (path, options = {}) => {
    // Servidor desligado ou inalcançável: o navegador nem devolve uma resposta
    const res = await fetch(api + path, { ...options, headers: { "X-Store-Key": key } }).catch(() => {
      throw Object.assign(new Error(OFFLINE), { offline: true });
    });
    if (!res.ok) {
      if (res.status >= 500) throw Object.assign(new Error(OFFLINE), { offline: true });
      const body = await res.json().catch(() => ({}));
      throw new Error(typeof body.detail === "string" ? body.detail : "Confira os dados e tente novamente.");
    }
    return res.status === 204 ? null : res;
  };

  const VIEWS = {
    front: { title: "Foto de frente", tip: "De frente para a câmera, pés na largura do quadril e braços um pouco afastados do corpo." },
    side: { title: "Foto de lado", tip: "Vire de lado (90°), deixando só um ombro à mostra, pés juntos, braços soltos ao longo do corpo, olhando para a frente." },
  };
  // Contornos do guia da câmera (viewBox 100 x 200)
  const GUIDES = {
    front: '<circle cx="50" cy="22" r="12"/><path d="M45 34 L44 39 L31 44 L20 98 L26 100 L36 60 L38 88 L34 104 L36 190 L46 190 L49 112 L51 112 L54 190 L64 190 L66 104 L62 88 L64 60 L74 100 L80 98 L69 44 L56 39 L55 34"/>',
    side: '<circle cx="50" cy="22" r="12"/><path d="M46 34 L42 46 L40 66 L45 88 L40 104 L44 146 L44 190 L60 190 L54 184 L55 146 L60 104 L56 90 L59 62 L55 44 L53 34"/>',
  };
  const figure = (view) => `<svg viewBox="0 0 100 200" aria-hidden="true">${GUIDES[view]}</svg>`;

  // Shadow DOM: o CSS da loja não interfere no widget e vice-versa
  const host = document.createElement("div");
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
    <style>
      :host { all: initial; display: block; --c: ${color}; --on: ${onColor}; }
      * { box-sizing: border-box; font-family: system-ui, sans-serif; }
      .fab { position: fixed; right: 20px; bottom: 20px; z-index: 2147483000; border: 0; border-radius: 28px;
             padding: 14px 20px; background: var(--c); color: var(--on); font-size: 15px; cursor: pointer;
             box-shadow: 0 4px 14px rgba(0,0,0,.25); }
      .panel { background: #fff; color: #1c1c1e; border-radius: 14px; padding: 18px; font-size: 14px; }
      .floating .panel { position: fixed; right: 20px; bottom: 84px; z-index: 2147483000; width: min(380px, calc(100vw - 40px));
             max-height: min(660px, calc(100vh - 110px)); overflow: auto; box-shadow: 0 10px 40px rgba(0,0,0,.25); }
      .inline .panel { max-width: 440px; margin: 0 auto; border: 1px solid #e2e2e6; }
      h2 { margin: 0 0 4px; font-size: 18px; } h3 { margin: 14px 0 6px; font-size: 15px; }
      p { margin: 6px 0; line-height: 1.4; }
      .muted { color: #6b6b72; font-size: 12px; }
      label { display: block; margin: 10px 0 4px; font-weight: 600; }
      input[type=number], select { width: 100%; margin-top: 4px; padding: 9px; border: 1px solid #c8c8cd; border-radius: 8px; font-size: 15px; }
      .check { display: flex; gap: 8px; font-weight: 400; margin-top: 12px; line-height: 1.35; }
      .btn { width: 100%; margin-top: 10px; padding: 12px; border: 1px solid var(--c); border-radius: 8px; background: var(--c); color: var(--on); font-size: 14px; cursor: pointer; }
      .btn.ghost { background: #fff; color: #2b3040; }
      .link { border: 0; background: none; color: #2b3040; text-decoration: underline; cursor: pointer; padding: 6px 0; font-size: 13px; }
      button:disabled { opacity: .5; cursor: default; }
      .example { display: flex; justify-content: center; }
      .example svg { height: 150px; fill: #eceef3; stroke: #555b68; stroke-width: 1.5; }
      .shots { display: flex; gap: 10px; }
      .shots figure { flex: 1; margin: 0; text-align: center; }
      .shots img { width: 100%; height: 190px; object-fit: contain; background: #f4f4f6; border-radius: 8px; }
      .size { display: flex; justify-content: space-between; gap: 8px; padding: 8px 10px; border: 1px solid #e2e2e6; border-radius: 8px; margin: 6px 0; }
      .warn { background: #fff4d6; border-radius: 8px; padding: 8px 10px; }
      .error { background: #fde2e1; border-radius: 8px; padding: 8px 10px; }
      img.preview { width: 100%; border-radius: 8px; }
      .camera { position: fixed; inset: 0; z-index: 2147483001; background: #000; color: #fff; display: flex; flex-direction: column; }
      .stage { position: relative; flex: 1; min-height: 0; }
      .stage video { width: 100%; height: 100%; object-fit: contain; }
      .stage video.mirror { transform: scaleX(-1); }
      .stage svg { position: absolute; left: 0; top: 3%; width: 100%; height: 94%; fill: none; stroke: #fff; stroke-width: 1;
                   stroke-dasharray: 4 3; opacity: .7; pointer-events: none; }
      .count { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
               font-size: 120px; font-weight: 700; text-shadow: 0 2px 12px #000; pointer-events: none; }
      .bar { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; align-items: center; padding: 10px; }
      .bar p { width: 100%; text-align: center; margin: 0; }
      .bar button, .bar select { padding: 11px 16px; border: 0; border-radius: 8px; font-size: 14px; cursor: pointer; }
      .bar select { width: auto; margin: 0; }
      .bar .shoot { background: #fff; color: #000; font-weight: 700; }
      [hidden] { display: none !important; }
      :focus-visible { outline: 3px solid #6b8cff; outline-offset: 2px; }
      h2:focus { outline: none; }
      .top { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; }
      .progress { flex: 1; display: flex; gap: 4px; }
      .progress i { flex: 1; height: 4px; border-radius: 2px; background: #e2e2e6; }
      .progress i.on { background: var(--c); }
      .close { margin-left: auto; border: 0; background: none; font-size: 22px; line-height: 1; cursor: pointer; color: #6b6b72; padding: 2px 6px; }
      .spinner { width: 42px; height: 42px; margin: 24px auto; border: 4px solid #e2e2e6; border-top-color: var(--c); border-radius: 50%; animation: spin 1s linear infinite; }
      @keyframes spin { to { transform: rotate(360deg); } }
      @media (prefers-reduced-motion: reduce) { .spinner { animation-duration: 4s; } }
      .center { text-align: center; }
      .best { text-align: center; border: 2px solid var(--c); border-radius: 12px; padding: 12px; margin: 8px 0; }
      .best strong { display: block; font-size: 42px; line-height: 1.15; }
      details { margin-top: 14px; } summary { cursor: pointer; font-weight: 600; padding: 6px 0; }
      .measures { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
      .measures div { background: #f4f4f6; border-radius: 8px; padding: 7px 10px; }
      .measures span { display: block; font-size: 12px; color: #6b6b72; }
      @media (max-width: 480px) {
        .floating .panel { left: 0; right: 0; bottom: 0; width: 100%; max-height: 92vh; max-height: 92dvh; border-radius: 16px 16px 0 0; }
        .floating .fab[aria-expanded="true"] { display: none; }
        input[type=number], select { font-size: 16px; }
      }
    </style>
    <div class="${target ? "inline" : "floating"}">
      <button class="fab" type="button" aria-expanded="false">Qual é o meu tamanho?</button>
      <section class="panel" role="dialog" aria-label="Alfaiate Inteligente" hidden></section>
      <div class="camera" role="dialog" aria-label="Câmera" hidden></div>
    </div>`;

  const $ = (sel) => root.querySelector(sel);
  const fab = $(".fab"), panel = $(".panel"), camera = $(".camera");
  const el = (tag, text, cls) => {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  };
  const button = (text, onClick, cls = "btn") => {
    const b = el("button", text, cls);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  };
  const html = (markup, cls) => {
    const node = el("div", "", cls);
    node.innerHTML = markup; // só conteúdo fixo deste arquivo
    return node;
  };

  const person = { height_cm: "", sex: "", weight_kg: "", top_fit: "", bottom_fit: "" };
  const photos = { front: null, side: null };
  let tryon = false, jobId = null, stream = null, facing = "user", timer = null, urls = [];

  const url = (blob) => {
    const u = URL.createObjectURL(blob);
    urls.push(u);
    return u;
  };
  let opened = false;  // não rouba o foco da página antes de a pessoa interagir
  const screen = (step, ...nodes) => {
    urls.forEach((u) => URL.revokeObjectURL(u));
    urls = [];
    const top = el("div", "", "top");
    if (step) {
      const bar = el("div", "", "progress");
      bar.setAttribute("role", "img");
      bar.setAttribute("aria-label", `Passo ${step} de 4`);
      for (let i = 1; i <= 4; i++) bar.append(el("i", "", i <= step ? "on" : ""));
      top.append(bar);
    }
    if (!target) {
      const close = button("×", () => toggle(), "close");
      close.setAttribute("aria-label", "Fechar");
      top.append(close);
    }
    panel.replaceChildren(top, ...nodes.filter(Boolean));
    panel.scrollTop = 0;
    const title = panel.querySelector("h2");
    if (title && opened) {
      title.tabIndex = -1;
      title.focus({ preventScroll: true });
    }
  };

  // ---------- passo 1: dados ----------
  const dataStep = () => {
    const form = html(`
      <form>
        <h2>Descubra o seu tamanho</h2>
        <p>Informe seus dados e tire duas fotos de corpo inteiro.</p>
        <label>Altura (cm)<input name="height_cm" type="number" min="120" max="220" inputmode="numeric" required></label>
        <label>Peso (kg)<input name="weight_kg" type="number" min="30" max="250" step="0.1" inputmode="decimal" required></label>
        <label>Modelagem do corpo
          <select name="sex" required><option value="">Selecione</option><option value="female">Feminina</option><option value="male">Masculina</option></select>
        </label>
        <label>Roupa de cima nas fotos
          <select name="top_fit" required><option value="">Selecione</option><option value="justa">Justa ou sem camisa</option><option value="normal">Normal</option><option value="larga">Larga</option></select>
        </label>
        <label>Roupa de baixo nas fotos
          <select name="bottom_fit" required><option value="">Selecione</option><option value="justa">Justa</option><option value="normal">Normal</option><option value="larga">Larga</option></select>
        </label>
        <p class="muted">Roupa justa dá o resultado mais preciso.</p>
        <button class="btn" type="submit">Continuar</button>
      </form>`).querySelector("form");
    for (const name of Object.keys(person)) form.elements[name].value = person[name];
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      for (const name of Object.keys(person)) person[name] = form.elements[name].value;
      photoStep("front");
    });
    screen(1, form);
  };

  // ---------- passos 2 e 3: fotos ----------
  const next = (view) => (view === "front" && !photos.side ? photoStep("side") : reviewStep());

  const photoStep = (view, message) => {
    const input = el("input");
    input.type = "file";
    input.accept = "image/*";
    input.name = view;
    input.hidden = true;
    input.addEventListener("change", () => {
      if (!input.files[0]) return;
      photos[view] = input.files[0];
      next(view);
    });
    screen(
      view === "front" ? 2 : 3,
      el("h2", VIEWS[view].title),
      message && el("p", message, "error"),
      html(figure(view), "example"),
      el("p", VIEWS[view].tip),
      el("p", "Use um fundo liso. Câmera na altura da cintura, a cerca de 3 metros, com o corpo inteiro aparecendo.", "muted"),
      navigator.mediaDevices?.getUserMedia && button("Tirar foto agora", () => openCamera(view)),
      button("Enviar foto do aparelho", () => input.click(), "btn ghost"),
      input,
      button("Voltar", () => (view === "front" ? dataStep() : photoStep("front")), "link"),
    );
  };

  // ---------- câmera ----------
  const stopStream = () => {
    clearInterval(timer);
    stream?.getTracks().forEach((t) => t.stop());
    stream = null;
  };
  const closeCamera = () => {
    stopStream();
    camera.hidden = true;
    camera.replaceChildren();
  };

  let audio = null;
  const beep = (freq) => {
    if (!audio) return;
    const osc = audio.createOscillator(), gain = audio.createGain();
    osc.frequency.value = freq;
    gain.gain.value = 0.2;
    osc.connect(gain).connect(audio.destination);
    osc.start();
    osc.stop(audio.currentTime + 0.15);
  };

  const openCamera = async (view) => {
    closeCamera();
    camera.hidden = false;
    const video = el("video");
    video.muted = true;
    video.playsInline = true;
    video.className = facing === "user" ? "mirror" : "";
    const stage = html(figure(view), "stage");
    const count = el("div", "", "count");
    stage.prepend(video);
    stage.append(count);

    const delay = el("select");
    delay.setAttribute("aria-label", "Tempo para se posicionar");
    for (const s of [3, 10, 15]) delay.append(new Option(`${s} segundos`, s, s === 10, s === 10));
    const shoot = button("Iniciar contagem", () => countdown(view, video, count, Number(delay.value), shoot), "shoot");
    shoot.disabled = true;
    const flip = button("Virar câmera", () => {
      facing = facing === "user" ? "environment" : "user";
      openCamera(view);
    }, "");
    const bar = el("div", "", "bar");
    bar.append(el("p", `${VIEWS[view].title}: encaixe o corpo no contorno.`), delay, shoot, flip, button("Fechar", closeCamera, ""));
    camera.replaceChildren(stage, bar);

    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: facing, width: { ideal: 1920 }, height: { ideal: 1080 } },
        audio: false,
      });
      // A pessoa pode ter fechado enquanto o navegador pedia permissão
      if (!video.isConnected) return media.getTracks().forEach((t) => t.stop());
      stream = media;
      video.srcObject = media;
      await video.play();
      shoot.disabled = false;
    } catch (error) {
      if (!video.isConnected) return;
      closeCamera();
      photoStep(view, error.name === "NotAllowedError"
        ? "A câmera não foi autorizada. Libere o acesso no navegador ou envie uma foto do aparelho."
        : "Não consegui abrir a câmera. Envie uma foto do aparelho.");
    }
  };

  const countdown = (view, video, count, seconds, shoot) => {
    const Context = window.AudioContext || window.webkitAudioContext;
    audio ||= Context ? new Context() : null;
    audio?.resume();
    shoot.disabled = true;
    let left = seconds;
    const tick = () => {
      count.textContent = left;
      beep(left <= 3 ? 880 : 520);
      left -= 1;
    };
    tick();
    timer = setInterval(() => {
      if (left > 0) return tick();
      clearInterval(timer);
      beep(1320);
      const canvas = document.createElement("canvas");
      canvas.width = video.videoWidth;
      canvas.height = video.videoHeight;
      canvas.getContext("2d").drawImage(video, 0, 0); // sem espelhar
      canvas.toBlob((blob) => {
        closeCamera();
        photos[view] = blob;
        next(view);
      }, "image/jpeg", 0.92);
    }, 1000);
  };

  // ---------- passo 4: conferir e enviar ----------
  const reviewStep = () => {
    const shots = el("div", "", "shots");
    for (const view of ["front", "side"]) {
      const box = el("figure");
      const img = el("img");
      img.alt = VIEWS[view].title;
      box.append(img, button("Trocar", () => {
        photos[view] = null;
        photoStep(view);
      }, "link"));
      shots.append(box);
    }
    const form = html(`
      <form>
        <label class="check"><input name="consent" type="checkbox" required>
          <span>Autorizo o uso das fotos para calcular minhas medidas. Elas são apagadas após o processamento e o resultado em até 24 horas.
          <a href="${origin}/privacidade" target="_blank" rel="noopener">Aviso de privacidade</a></span></label>
        <button class="btn" type="submit">Calcular meu tamanho</button>
      </form>`).querySelector("form");
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      send();
    });
    screen(4, el("h2", "Confira as fotos"), el("p", "O corpo inteiro precisa aparecer, da cabeça aos pés."), shots, form);
    shots.querySelectorAll("img").forEach((img, i) => { img.src = url(photos[i ? "side" : "front"]); });
  };

  const wait = async (id) => {
    for (let i = 0; i < 400; i++) {
      const job = await (await call(`/jobs/${id}`)).json();
      if (job.status === "done") return job;
      if (job.status === "failed") throw new Error(job.error);
      await new Promise((r) => setTimeout(r, 1500));
    }
    throw new Error("O processamento está demorando. Tente novamente mais tarde.");
  };

  const send = async () => {
    const data = new FormData();
    for (const [name, value] of Object.entries(person)) data.append(name, value);
    data.append("front", photos.front, "frente.jpg");
    data.append("side", photos.side, "lado.jpg");
    data.append("product_id", productId);
    data.append("consent", "true");
    screen(0, el("h2", "Analisando suas fotos…", "center"), el("div", "", "spinner"),
      el("p", "Isso pode levar até um minuto. Não feche esta tela.", "center muted"));
    try {
      jobId = (await (await call("/measurements", { method: "POST", body: data })).json()).job_id;
      show(await wait(jobId));
    } catch (error) {
      screen(
        0,
        el("h2", "Não deu certo"),
        el("p", error.message, "error"),
        button("Revisar fotos", reviewStep),
        button("Voltar ao início", dataStep, "btn ghost"),
      );
    }
  };

  // ---------- resultado ----------
  const LABELS = { height: "Altura", chest: "Busto/tórax", under_bust: "Sob o busto", waist: "Cintura", hips: "Quadril",
    thigh: "Coxa", neck: "Pescoço", shoulder_width: "Ombros", arm_length: "Braço", inseam: "Entrepernas" };

  const tryOnButton = (product) => {
    const b = button(`Ver em mim: ${product.name}`, async () => {
      b.disabled = true;
      b.textContent = "Gerando a visualização…";
      try {
        const data = new FormData();
        data.append("front", photos.front, "frente.jpg");
        data.append("product_id", product.product_id);
        data.append("consent", "true");
        const { job_id } = await (await call("/tryon", { method: "POST", body: data })).json();
        await wait(job_id);
        const blob = await (await call(`/jobs/${job_id}/image`)).blob();
        const img = el("img", "", "preview");
        img.alt = `Visualização de ${product.name}`;
        img.src = url(blob);
        b.replaceWith(img, el("p", "Imagem ilustrativa: não representa o caimento. Use o tamanho recomendado."));
      } catch (error) {
        b.replaceWith(el("p", error.message, "error"));
      }
    }, "btn ghost");
    return b;
  };

  const forget = () => {
    photos.front = photos.side = null;
  };

  const show = (job) => {
    const { measurements, warnings, confidence } = job.result;
    const nodes = [el("h2", "Seu resultado"), el("p", `Confiança da leitura: ${confidence}`, "muted")];
    warnings.forEach((w) => nodes.push(el("p", w, "warn")));
    const found = job.recommendations.filter((r) => r.sizes.length);
    if (!found.length) nodes.push(el("p", "Nenhum tamanho desta loja teve boa compatibilidade. Veja as suas medidas abaixo.", "warn"));
    found.forEach((product) => {
      const [first, ...others] = product.sizes.slice(0, 3);
      const best = el("div", "", "best");
      best.append(el("span", product.name), el("strong", first.size),
        el("span", [`${first.compatibility}% de compatibilidade`, ...first.notes].join(" · ")));
      nodes.push(best);
      others.forEach((s) => {
        const row = el("div", "", "size");
        row.append(el("strong", `Tamanho ${s.size}`), el("span", [`${s.compatibility}%`, ...s.notes].join(" · ")));
        nodes.push(row);
      });
      if (tryon && product.product_id === productId) nodes.push(tryOnButton(product));
    });
    const details = el("details");
    details.open = !found.length;
    const grid = el("div", "", "measures");
    Object.entries(LABELS).forEach(([k, label]) => {
      if (!measurements[k]) return;
      const item = el("div");
      item.append(el("span", label), el("strong", `${(measurements[k].value * 100).toFixed(1).replace(".", ",")} cm`));
      grid.append(item);
    });
    details.append(el("summary", "Suas medidas (estimativas)"), grid);
    nodes.push(details);
    nodes.push(
      button("Refazer", () => { forget(); dataStep(); }, "btn ghost"),
      button("Apagar meus dados agora", async () => {
        try {
          await call(`/jobs/${jobId}`, { method: "DELETE" });
        } catch (error) {
          return panel.append(el("p", error.message, "error"));
        }
        forget();
        Object.keys(person).forEach((k) => { person[k] = ""; });
        screen(0, el("h2", "Dados apagados"), button("Começar de novo", dataStep));
      }, "link"),
    );
    screen(0, ...nodes);
  };

  // ---------- abertura ----------
  const toggle = () => {
    opened = true;
    panel.hidden = !panel.hidden;
    fab.setAttribute("aria-expanded", String(!panel.hidden));
    if (panel.hidden) {
      closeCamera();
      fab.focus();
    } else panel.querySelector("h2")?.focus({ preventScroll: true });
  };
  fab.addEventListener("click", toggle);
  root.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    if (!camera.hidden) closeCamera();
    else if (!target && !panel.hidden) toggle();
  });
  root.addEventListener("pointerdown", () => { opened = true; });
  window.addEventListener("pagehide", closeCamera);

  const mount = (firstScreen) => {
    const place = target ? document.querySelector(target) : document.body;
    if (!place) return console.warn("Virfi: não encontrei o elemento", target);
    if (target) {
      fab.hidden = true;
      panel.hidden = false;
      panel.setAttribute("role", "region");
    }
    firstScreen();
    place.append(host);
  };
  const load = () =>
    call(`/config?product_id=${encodeURIComponent(productId)}`)
      .then((res) => res.json())
      .then((config) => {
        if (!config.available) return host.remove(); // sem créditos: não mostra nada
        tryon = config.tryon;
        if (config.product && config.product.sex !== "unisex") person.sex = config.product.sex;
        mount(dataStep);
      });
  // Chave ou site não autorizado continuam sem mostrar nada; servidor fora do ar avisa o cliente
  load().catch((error) => {
    console.warn("Virfi:", error.message);
    if (!error.offline) return;
    mount(() => screen(0, el("h2", "Indisponível no momento"), el("p", OFFLINE, "warn"),
      button("Tentar de novo", () => load().catch(() => {}))));
  });
})();
