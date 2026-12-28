/* Virfi - recomendação de tamanho por foto.
   Botão flutuante:
     <script src=".../widget.js" data-store-key="pk_..." data-product-id="SKU" defer></script>
   Opcionais:
     data-color="#aa3355"        cor do botão
     data-text="Meu tamanho"     texto do botão
     data-position="left"        canto esquerdo (padrão: direito)
     data-bottom="90"            distância do rodapé em px, para não cobrir outro botão
     data-hint="off"             não mostra o balão de apresentação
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
  const label = (script.dataset.text || "").trim().slice(0, 40) || "Descubra seu tamanho";
  const side = script.dataset.position === "left" ? "left" : "right";
  const bottom = Math.min(400, Math.max(0, parseInt(script.dataset.bottom, 10) || 20));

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
    front: {
      title: "Foto de frente", tip: "De frente para a câmera, olhando para ela.",
      checks: ["Pés na largura do quadril", "Braços um pouco afastados do corpo", "Cabeça e pés aparecendo", "Câmera na altura da cintura, a 3 m"],
    },
    side: {
      title: "Foto de lado", tip: "Vire de lado (90°): só um ombro deve aparecer.",
      checks: ["Pés juntos", "Braços soltos ao longo do corpo", "Olhando para a frente", "Mesma distância da primeira foto"],
    },
  };
  // Contornos do guia da câmera (viewBox 100 x 200)
  const GUIDES = {
    front: '<circle cx="50" cy="22" r="12"/><path d="M45 34 L44 39 L31 44 L20 98 L26 100 L36 60 L38 88 L34 104 L36 190 L46 190 L49 112 L51 112 L54 190 L64 190 L66 104 L62 88 L64 60 L74 100 L80 98 L69 44 L56 39 L55 34"/>',
    side: '<circle cx="50" cy="22" r="12"/><path d="M46 34 L42 46 L40 66 L45 88 L40 104 L44 146 L44 190 L60 190 L54 184 L55 146 L60 104 L56 90 L59 62 L55 44 L53 34"/>',
  };
  const figure = (view) => `<svg viewBox="0 0 100 200" aria-hidden="true">${GUIDES[view]}</svg>`;

  // Ícones: conteúdo fixo deste arquivo
  const icon = (paths) => `<svg class="ic" viewBox="0 0 24 24" aria-hidden="true">${paths}</svg>`;
  const ICONS = {
    tape: icon('<rect x="2" y="8" width="20" height="8" rx="2"/><path d="M6 8v3M10 8v4M14 8v3M18 8v4"/>'),
    camera: icon('<path d="M4 8h3l2-3h6l2 3h3v11H4z"/><circle cx="12" cy="13" r="3.5"/>'),
    upload: icon('<path d="M12 16V4M7 9l5-5 5 5M4 17v3h16v-3"/>'),
    shirt: icon('<path d="M8 4 3 7l2 4 2-1v10h10V10l2 1 2-4-5-3a4 4 0 0 1-8 0z"/>'),
    space: icon('<path d="M3 12h18M7 8l-4 4 4 4M17 8l4 4-4 4"/>'),
    lock: icon('<rect x="5" y="11" width="14" height="9" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>'),
  };

  // Shadow DOM: o CSS da loja não interfere no widget e vice-versa
  const host = document.createElement("div");
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `
    <style>
      :host { all: initial; display: block; --c: ${color}; --on: ${onColor}; --ink: #17181c; --soft: #5f6470;
              --line: #e3e4e9; --tint: #f5f6f8; --b: ${bottom}px; }
      * { box-sizing: border-box; font-family: system-ui, -apple-system, "Segoe UI", sans-serif; }
      .ic { width: 20px; height: 20px; flex: none; fill: none; stroke: currentColor; stroke-width: 1.7; stroke-linecap: round; stroke-linejoin: round; }
      button { -webkit-tap-highlight-color: transparent; }

      /* botão flutuante e balão */
      .fab { position: fixed; ${side}: 20px; bottom: calc(var(--b) + env(safe-area-inset-bottom, 0px)); z-index: 2147483000;
             display: flex; align-items: center; gap: 10px; min-height: 52px; max-width: calc(100vw - 40px); border: 0; border-radius: 26px;
             padding: 0 22px 0 18px; background: var(--c); color: var(--on); font-size: 15px; font-weight: 600; cursor: pointer;
             box-shadow: 0 6px 20px rgba(0,0,0,.22), 0 0 0 1px rgba(255,255,255,.35) inset; transition: transform .15s, box-shadow .15s;
             animation: rise .35s ease-out both; }
      .fab:hover { transform: translateY(-2px); box-shadow: 0 10px 26px rgba(0,0,0,.26), 0 0 0 1px rgba(255,255,255,.35) inset; }
      .fab .ic { width: 22px; height: 22px; }
      .hint { position: fixed; ${side}: 20px; bottom: calc(var(--b) + 64px + env(safe-area-inset-bottom, 0px)); z-index: 2147483000;
              width: min(270px, calc(100vw - 40px)); background: #fff; color: var(--ink); border-radius: 14px; padding: 12px 36px 12px 14px;
              font-size: 13px; line-height: 1.4; box-shadow: 0 8px 28px rgba(0,0,0,.18); cursor: pointer; animation: rise .35s ease-out both; }
      .hint b { display: block; font-size: 14px; margin-bottom: 2px; }
      .hint button { position: absolute; top: 4px; right: 4px; width: 30px; height: 30px; border: 0; background: none; color: var(--soft); font-size: 18px; cursor: pointer; }

      /* painel */
      .panel { display: flex; flex-direction: column; background: #fff; color: var(--ink); border-radius: 18px; font-size: 14px; overflow: hidden; }
      .floating .panel { position: fixed; ${side}: 20px; bottom: calc(var(--b) + 64px); z-index: 2147483000; width: min(392px, calc(100vw - 40px));
             max-height: min(680px, calc(100vh - var(--b) - 84px)); box-shadow: 0 18px 60px rgba(0,0,0,.24); animation: rise .25s ease-out both; }
      .inline .panel { max-width: 460px; margin: 0 auto; border: 1px solid var(--line); }
      .head { padding: 14px 16px 10px; border-bottom: 1px solid var(--line); }
      .brand { display: flex; align-items: center; gap: 8px; font-weight: 700; font-size: 14px; }
      .brand .ic { color: var(--c); }
      .close { margin-left: auto; width: 34px; height: 34px; border: 0; border-radius: 50%; background: var(--tint); font-size: 20px; line-height: 1; cursor: pointer; color: var(--soft); }
      .progress { display: flex; gap: 5px; margin-top: 10px; }
      .progress i { flex: 1; height: 4px; border-radius: 2px; background: var(--line); }
      .progress i.on { background: var(--c); }
      .step { margin: 6px 0 0; font-size: 12px; color: var(--soft); }
      .body { padding: 16px 18px 18px; overflow: auto; overscroll-behavior: contain; }

      h2 { margin: 0 0 6px; font-size: 20px; line-height: 1.25; letter-spacing: -.2px; }
      h2:focus { outline: none; }
      p { margin: 8px 0; line-height: 1.45; }
      .muted { color: var(--soft); font-size: 12.5px; }
      .lead { color: var(--soft); }
      .how { list-style: none; margin: 14px 0; padding: 0; display: grid; gap: 8px; }
      .how li { display: flex; gap: 12px; align-items: center; background: var(--tint); border-radius: 12px; padding: 10px 12px; line-height: 1.35; }
      .how b { display: block; }
      .how span { color: var(--soft); font-size: 12.5px; }
      .private { display: flex; gap: 8px; align-items: flex-start; color: var(--soft); font-size: 12.5px; }

      label, legend { display: block; margin: 12px 0 0; padding: 0; font-weight: 600; font-size: 13.5px; }
      input[type=number] { width: 100%; margin-top: 5px; padding: 11px 12px; border: 1px solid #c9cbd2; border-radius: 10px; font-size: 16px; color: inherit; background: #fff; }
      .pair { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
      fieldset { border: 0; margin: 14px 0 0; padding: 0; min-width: 0; }
      legend { margin: 0; }
      .choices { display: flex; gap: 6px; margin-top: 6px; }
      .choices label { flex: 1; position: relative; margin: 0; }
      .choices input { position: absolute; opacity: 0; width: 1px; height: 1px; }
      .choices span { display: flex; align-items: center; justify-content: center; min-height: 42px; padding: 6px; text-align: center; border: 1px solid #c9cbd2; border-radius: 10px; font-weight: 500; cursor: pointer; }
      .choices input:checked + span { border: 2px solid var(--c); background: var(--tint); font-weight: 700; }
      .choices input:focus-visible + span { outline: 3px solid #6b8cff; outline-offset: 2px; }
      .check { display: flex; gap: 10px; font-weight: 400; margin-top: 14px; line-height: 1.4; font-size: 13px; }
      .check input { width: 18px; height: 18px; flex: none; margin: 1px 0 0; accent-color: var(--c); }
      a { color: inherit; }

      .btn { display: flex; width: 100%; align-items: center; justify-content: center; gap: 8px; margin-top: 12px; min-height: 46px; padding: 10px 14px;
             border: 1px solid var(--c); border-radius: 12px; background: var(--c); color: var(--on); font-size: 15px; font-weight: 600; cursor: pointer; }
      .btn.ghost { background: #fff; color: #262a36; border-color: #c9cbd2; margin-top: 8px; }
      .link { display: block; margin: 8px auto 0; border: 0; background: none; color: var(--soft); text-decoration: underline; cursor: pointer; padding: 6px; font-size: 13px; }
      button:disabled { opacity: .5; cursor: default; }

      .guide { display: flex; gap: 14px; align-items: center; margin: 12px 0; background: var(--tint); border-radius: 14px; padding: 12px; }
      .guide > svg { width: 76px; height: 152px; flex: none; fill: #dfe2ea; stroke: #4c5261; stroke-width: 1.8; }
      .guide ul { margin: 0; padding: 0; list-style: none; display: grid; gap: 8px; font-size: 13px; line-height: 1.35; }
      .guide li { position: relative; padding-left: 20px; }
      .guide li::before { content: "✓"; position: absolute; left: 0; color: #1f7a3d; font-weight: 700; }
      .shots { display: flex; gap: 10px; margin: 10px 0; }
      .shots figure { flex: 1; margin: 0; text-align: center; font-size: 12.5px; color: var(--soft); }
      .shots img { display: block; width: 100%; height: 200px; object-fit: contain; background: var(--tint); border-radius: 12px; margin-bottom: 4px; }

      .size { display: flex; justify-content: space-between; gap: 8px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 10px; margin: 6px 0; }
      .best { text-align: center; border: 2px solid var(--c); border-radius: 16px; padding: 14px; margin: 10px 0 6px; }
      .best em { display: block; font-style: normal; font-size: 13px; color: var(--soft); }
      .best strong { display: block; font-size: 48px; line-height: 1.15; }
      .meter { height: 6px; border-radius: 3px; background: var(--line); margin: 6px auto; max-width: 200px; overflow: hidden; }
      .meter i { display: block; height: 100%; background: var(--c); }
      .warn, .error { border-radius: 10px; padding: 10px 12px; font-size: 13px; }
      .warn { background: #fff4d6; } .error { background: #fdecea; }
      img.preview { width: 100%; border-radius: 12px; }
      details { margin-top: 14px; border-top: 1px solid var(--line); } summary { cursor: pointer; font-weight: 600; padding: 12px 0; }
      .measures { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
      .measures div { background: var(--tint); border-radius: 10px; padding: 8px 10px; }
      .measures span { display: block; font-size: 12px; color: var(--soft); }
      .center { text-align: center; }
      .spinner { width: 46px; height: 46px; margin: 28px auto; border: 4px solid var(--line); border-top-color: var(--c); border-radius: 50%; animation: spin 1s linear infinite; }

      /* câmera */
      .camera { position: fixed; inset: 0; z-index: 2147483001; background: #000; color: #fff; display: flex; flex-direction: column; }
      .stage { position: relative; flex: 1; min-height: 0; }
      .stage video { width: 100%; height: 100%; object-fit: contain; }
      .stage video.mirror { transform: scaleX(-1); }
      .stage svg { position: absolute; left: 0; top: 3%; width: 100%; height: 94%; fill: none; stroke: #fff; stroke-width: 1;
                   stroke-dasharray: 4 3; opacity: .7; pointer-events: none; }
      .count { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center;
               font-size: 140px; font-weight: 700; text-shadow: 0 2px 12px #000; pointer-events: none; }
      .bar { display: flex; flex-wrap: wrap; gap: 8px; justify-content: center; align-items: center; padding: 12px 12px calc(12px + env(safe-area-inset-bottom, 0px)); }
      .bar p { width: 100%; text-align: center; margin: 0; }
      .bar button, .bar select { min-height: 46px; padding: 10px 16px; border: 0; border-radius: 10px; font-size: 14px; cursor: pointer; }
      .bar .shoot { background: #fff; color: #000; font-weight: 700; }

      @keyframes spin { to { transform: rotate(360deg); } }
      @keyframes rise { from { opacity: 0; transform: translateY(10px); } }
      [hidden] { display: none !important; }
      :focus-visible { outline: 3px solid #6b8cff; outline-offset: 2px; }
      @media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } .spinner { animation: spin 4s linear infinite !important; } }
      @media (max-width: 480px) {
        .floating .panel { left: 0; right: 0; bottom: 0; width: 100%; max-height: 94vh; max-height: 94dvh; border-radius: 20px 20px 0 0; }
        .floating .fab[aria-expanded="true"] { display: none; }
        .fab { min-height: 48px; font-size: 14px; ${side}: 14px; }
        .hint { ${side}: 14px; }
      }
    </style>
    <div class="${target ? "inline" : "floating"}">
      <div class="hint" hidden><b>Não sabe qual tamanho pedir?</b>Duas fotos e, em cerca de 2 minutos, indicamos o seu.<button type="button" aria-label="Dispensar">×</button></div>
      <button class="fab" type="button" aria-expanded="false" aria-haspopup="dialog">${ICONS.tape}<span></span></button>
      <section class="panel" role="dialog" aria-label="Descubra seu tamanho" hidden></section>
      <div class="camera" role="dialog" aria-label="Câmera" hidden></div>
    </div>`;
  root.querySelector(".fab span").textContent = label;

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
  const withIcon = (node, markup) => {
    node.insertAdjacentHTML("afterbegin", markup);
    return node;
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
  const STEPS = ["Seus dados", "Foto de frente", "Foto de lado", "Conferir e enviar"];
  const screen = (step, ...nodes) => {
    urls.forEach((u) => URL.revokeObjectURL(u));
    urls = [];
    const head = el("div", "", "head");
    const brand = el("div", "", "brand");
    brand.append(html(ICONS.tape).firstChild, el("span", "Provador de medidas"));
    if (!target) {
      const close = button("×", () => toggle(), "close");
      close.setAttribute("aria-label", "Fechar");
      brand.append(close);
    }
    head.append(brand);
    if (step) {
      const bar = el("div", "", "progress");
      bar.setAttribute("aria-hidden", "true");
      for (let i = 1; i <= STEPS.length; i++) bar.append(el("i", "", i <= step ? "on" : ""));
      head.append(bar, el("p", `Passo ${step} de ${STEPS.length} · ${STEPS[step - 1]}`, "step"));
    }
    const body = el("div", "", "body");
    body.append(...nodes.filter(Boolean));
    panel.replaceChildren(head, body);
    const title = panel.querySelector("h2");
    if (title && opened) {
      title.tabIndex = -1;
      title.focus({ preventScroll: true });
    }
  };

  // ---------- apresentação ----------
  const introStep = () => {
    const how = html(`
      <ul class="how">
        <li>${ICONS.shirt}<div><b>Vista uma roupa justa</b><span>Quanto mais justa, mais preciso o resultado.</span></div></li>
        <li>${ICONS.space}<div><b>Separe um espaço de 3 metros</b><span>Fundo liso, boa luz e o corpo inteiro visível.</span></div></li>
        <li>${ICONS.camera}<div><b>Duas fotos: frente e lado</b><span>A câmera tem contagem regressiva; não precisa de ajuda.</span></div></li>
      </ul>`);
    screen(0,
      el("h2", "Ache seu tamanho sem fita métrica"),
      el("p", "Informe altura e peso, tire duas fotos e veja o tamanho indicado para você.", "lead"),
      how,
      html(`${ICONS.lock}<span>Suas fotos são usadas só para o cálculo e apagadas em seguida. <a href="${origin}/privacidade" target="_blank" rel="noopener">Aviso de privacidade</a></span>`, "private"),
      button("Começar", dataStep),
    );
  };

  // ---------- passo 1: dados ----------
  const choices = (name, title, options) =>
    `<fieldset><legend>${title}</legend><div class="choices">${options.map(([value, text]) =>
      `<label><input type="radio" name="${name}" value="${value}" required><span>${text}</span></label>`).join("")}</div></fieldset>`;

  const dataStep = () => {
    const form = html(`
      <form>
        <h2>Conte um pouco sobre você</h2>
        <div class="pair">
          <label>Altura (cm)<input name="height_cm" type="number" min="120" max="220" inputmode="numeric" placeholder="ex.: 170" required></label>
          <label>Peso (kg)<input name="weight_kg" type="number" min="30" max="250" step="0.1" inputmode="decimal" placeholder="ex.: 68" required></label>
        </div>
        ${choices("sex", "Modelagem do corpo", [["female", "Feminina"], ["male", "Masculina"]])}
        ${choices("top_fit", "Roupa de cima nas fotos", [["justa", "Justa ou sem camisa"], ["normal", "Normal"], ["larga", "Larga"]])}
        ${choices("bottom_fit", "Roupa de baixo nas fotos", [["justa", "Justa"], ["normal", "Normal"], ["larga", "Larga"]])}
        <p class="muted">Informe a roupa que você vai usar nas fotos: isso ajusta o cálculo.</p>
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
    const guide = html(`${figure(view)}<ul>${VIEWS[view].checks.map((t) => `<li>${t}</li>`).join("")}</ul>`, "guide");
    screen(
      view === "front" ? 2 : 3,
      el("h2", VIEWS[view].title),
      message && el("p", message, "error"),
      el("p", VIEWS[view].tip, "lead"),
      guide,
      navigator.mediaDevices?.getUserMedia && withIcon(button("Tirar foto agora", () => openCamera(view)), ICONS.camera),
      withIcon(button("Enviar foto do aparelho", () => input.click(), "btn ghost"), ICONS.upload),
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
      box.append(img, el("span", VIEWS[view].title), button("Refazer esta", () => {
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
    screen(4, el("h2", "Ficaram boas?"), el("p", "Confira se o corpo aparece inteiro, da cabeça aos pés, sem cortes.", "lead"), shots, form);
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
    const status = el("p", "Enviando as fotos…", "center lead");
    status.setAttribute("role", "status");
    screen(0, el("h2", "Calculando suas medidas", "center"), el("div", "", "spinner"), status,
      el("p", "Leva até um minuto. Não feche esta tela.", "center muted"));
    const later = [[4000, "Localizando o corpo nas fotos…"], [12000, "Calculando as medidas…"], [30000, "Quase lá…"]]
      .map(([ms, text]) => setTimeout(() => { status.textContent = text; }, ms));
    try {
      jobId = (await (await call("/measurements", { method: "POST", body: data })).json()).job_id;
      show(await wait(jobId));
    } catch (error) {
      screen(
        0,
        el("h2", "Não deu certo"),
        el("p", error.message, "error"),
        el("p", "Costuma ajudar: fundo liso, luz de frente e o corpo inteiro na foto.", "muted"),
        button("Revisar fotos", reviewStep),
        button("Voltar aos dados", dataStep, "btn ghost"),
      );
    } finally {
      later.forEach(clearTimeout);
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
    const nodes = [el("h2", "Seu resultado")];
    const found = job.recommendations.filter((r) => r.sizes.length);
    if (!found.length) nodes.push(el("p", "Nenhum tamanho desta loja teve boa compatibilidade com as suas medidas. Compare-as com a tabela da peça.", "warn"));
    found.forEach((product) => {
      const [first, ...others] = product.sizes.slice(0, 3);
      const best = el("div", "", "best");
      const meter = el("div", "", "meter");
      const fill = el("i");
      fill.style.width = `${first.compatibility}%`;
      meter.append(fill);
      best.append(el("em", `${product.name} · seu tamanho`), el("strong", first.size), meter,
        el("span", `${first.compatibility}% de compatibilidade`), el("em", first.notes.join(" · ")));
      nodes.push(best);
      others.forEach((s) => {
        const row = el("div", "", "size");
        row.append(el("strong", `Tamanho ${s.size}`), el("span", [`${s.compatibility}%`, ...s.notes].join(" · ")));
        nodes.push(row);
      });
      if (tryon && product.product_id === productId) nodes.push(tryOnButton(product));
    });
    warnings.forEach((w) => nodes.push(el("p", w, "warn")));
    nodes.push(el("p", `Confiança da leitura: ${confidence}. As medidas são estimativas.`, "muted"));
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
        screen(0, el("h2", "Dados apagados"), el("p", "Suas medidas foram removidas.", "lead"), button("Começar de novo", introStep));
      }, "link"),
    );
    screen(0, ...nodes);
  };

  // ---------- abertura ----------
  const hint = $(".hint");
  const HINT_KEY = "virfi-dica";
  const dismissHint = () => {
    hint.hidden = true;
    try { localStorage.setItem(HINT_KEY, "1"); } catch { /* armazenamento bloqueado pelo navegador */ }
  };
  const offerHint = () => {
    if (target || script.dataset.hint === "off") return;
    try { if (localStorage.getItem(HINT_KEY)) return; } catch { return; }
    setTimeout(() => { if (panel.hidden) hint.hidden = false; }, 2500);
    setTimeout(() => { hint.hidden = true; }, 14000);
  };
  hint.querySelector("button").addEventListener("click", (event) => { event.stopPropagation(); dismissHint(); });
  hint.addEventListener("click", () => toggle());

  const toggle = () => {
    opened = true;
    dismissHint();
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
        // Página de um produto sem tabela cadastrada: não há o que recomendar
        if (productId && !config.product) {
          host.remove();
          return console.warn(`Virfi: o produto "${productId}" não está cadastrado no painel.`);
        }
        tryon = config.tryon;
        if (config.product && config.product.sex !== "unisex") person.sex = config.product.sex;
        mount(introStep);
        offerHint();
      });
  // Chave ou site não autorizado continuam sem mostrar nada; servidor fora do ar avisa o cliente
  load().catch((error) => {
    console.warn("Virfi:", error.message);
    if (!error.offline) return;
    mount(() => screen(0, el("h2", "Indisponível no momento"), el("p", OFFLINE, "warn"),
      button("Tentar de novo", () => load().catch(() => {}))));
  });
})();
