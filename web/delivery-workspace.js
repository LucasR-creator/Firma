function group(task, type) {
  return { id: ++sequence, task, type, speed };
}
function inline(t) {
  return esc(t).replace(/`([^`]+)`|\*\*([^*]+)\*\*/g, (_, a, b) =>
    a ? "<code>" + a + "</code>" : "<b>" + b + "</b>",
  );
}
function webChunk(b) {
  return (
    /^(html?\b|[\w.-]+\.html?\b)/i.test(b.lang) ||
    /^\s*<(?:!doctype|html|div|body|form|main|section|head|button|style|canvas|header|article|svg|nav|h1)\b/i.test(
      b.code,
    )
  );
}
const previewPolicy =
  "<!doctype html><meta charset=\"utf-8\"><meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; form-action 'none'; base-uri 'none'\">";
function combineWeb(blocks, index) {
  const main = blocks[index];
  let html = main.code;
  const parts = blocks.filter((b) => b.group === main.group);
  if (parts.filter(webChunk).length !== 1) return html;
  const css = parts
    .filter((b) => /^(?:css\b|[\w.-]+\.css\b)/i.test(b.lang))
    .map((b) => b.code)
    .join("\n");
  const js = parts
    .filter((b) => /^(?:js\b|javascript\b|[\w.-]+\.js\b)/i.test(b.lang))
    .map((b) => b.code)
    .join("\n;\n");
  if (css) {
    html = html.replace(
      /<link\b[^>]*\bhref\s*=\s*["'](?![a-z]+:|\/\/)[^"']+\.css(?:[?#][^"']*)?["'][^>]*>/gi,
      "",
    );
    const style = "<style>" + css + "</style>";
    if (/<\/head\s*>/i.test(html)) html = html.replace(/<\/head\s*>/i, (m) => style + m);
    else html = style + html;
  }
  if (js) {
    html = html.replace(
      /<script\b[^>]*\bsrc\s*=\s*["'](?![a-z]+:|\/\/)[^"']+\.js(?:[?#][^"']*)?["'][^>]*>\s*<\/script\s*>/gi,
      "",
    );
    const script = "<script>" + js + "\n<\/script>";
    if (/<\/body\s*>/i.test(html)) html = html.replace(/<\/body\s*>/i, (m) => script + m);
    else html += script;
  }
  return html;
}
function cleanWeb(text) {
  const blocks = Array.from(
    text.matchAll(/^\s*\x60{3}([^\n]*)\n([\s\S]*?)^\s*\x60{3}\s*$/gm),
    (m) => ({ lang: m[1].trim(), code: m[2] }),
  );
  const idx = blocks.findIndex(webChunk);
  return idx < 0 ? text.trim() : combineWeb(blocks, idx);
}
function bootLab() {
  const send = (state, detail = "") =>
    parent.postMessage({ kind: "lab22", state, detail: String(detail).slice(0, 350) }, "*");
  for (const key of ["localStorage", "sessionStorage"]) {
    try {
      if (window[key]) continue;
    } catch {}
    const map = new Map();
    try {
      Object.defineProperty(window, key, {
        configurable: true,
        value: {
          get length() {
            return map.size;
          },
          key(i) {
            return [...map.keys()][i] ?? null;
          },
          getItem(k) {
            return map.get(String(k)) ?? null;
          },
          setItem(k, v) {
            map.set(String(k), String(v));
          },
          removeItem(k) {
            map.delete(String(k));
          },
          clear() {
            map.clear();
          },
        },
      });
    } catch {}
  }
  addEventListener("submit", (event) => {
    if (event.defaultPrevented) return;
    event.preventDefault();
    send(
      "warn",
      "Este formulário não tratou o envio localmente. Peça ao Davi para cadastrar e listar com JavaScript na página, sem servidor externo.",
    );
  });
  let issue = "",
    resource = "";
  function report() {
    const body = document.body;
    const visible =
      body &&
      [...body.querySelectorAll("*")].some(
        (el) =>
          !["SCRIPT", "NOSCRIPT", "STYLE", "TEMPLATE", "LINK", "META"].includes(el.tagName) &&
          el.getClientRects().length &&
          (el.matches("canvas,svg,img,video,button,form,select,input,textarea,hr") ||
            (el.offsetHeight > 2 && el.offsetWidth > 2)),
      );
    const empty = !body || (!body.innerText.trim() && !visible);
    if (issue) send("error", issue);
    else if (empty)
      send(
        "empty",
        resource ||
          "Nenhum conteúdo visível. Confira se o HTML está completo e inclui o JavaScript necessário.",
      );
    else if (resource) send("warn", resource);
    else send("ok");
  }
  addEventListener(
    "error",
    (e) => {
      if (e.message) issue = e.message + (e.lineno ? " · linha " + e.lineno : "");
      else if (["SCRIPT", "LINK"].includes(e.target?.tagName))
        resource = "Falta um recurso externo. Inclua o CSS e o JavaScript no próprio HTML.";
      report();
    },
    true,
  );
  addEventListener("unhandledrejection", (e) => {
    issue = String(e.reason?.message || e.reason);
    report();
  });
  addEventListener("securitypolicyviolation", (e) => {
    if (/^(script|style|connect)/.test(e.violatedDirective)) {
      resource = "A prévia é offline. Incorpore os scripts, estilos e dados no HTML.";
      report();
    }
  });
  addEventListener("load", () => {
    report();
    setTimeout(report, 500);
    setTimeout(report, 2400);
  });
}
function labDoc(html) {
  return (
    previewPolicy +
    "<script>(" +
    bootLab.toString() +
    ")()<" +
    "/script>\n" +
    html.replace(/^\s*<!doctype[^>]*>/i, "")
  );
}
async function checkSite(answer, photos) {
  let blocks = Array.from(answer.matchAll(/\x60{3}([^\n]*)\n([\s\S]*?)\x60{3}/g), (m) => ({
      lang: m[1].trim(),
      code: m[2],
    })),
    idx = blocks.findIndex(webChunk);
  if (idx < 0) return "";
  let html = renderProjectPhotos(combineWeb(blocks, idx), photos);
  return (
    await Promise.all(
      [390, 1280].map(
        (w) =>
          new Promise((resolve) => {
            let frame = document.createElement("iframe");
            frame.sandbox = "allow-scripts";
            frame.style.cssText =
              "position:fixed;left:-5000px;top:0;border:0;width:" +
              w +
              "px;height:" +
              (w === 390 ? 844 : 800) +
              "px;pointer-events:none";
            function done(result) {
              clearTimeout(timer);
              window.removeEventListener("message", receive);
              frame.remove();
              resolve(w + " px · " + result);
            }
            function receive(e) {
              if (e.source !== frame.contentWindow || e.data?.kind !== "firmaCheck") return;
              const { buttons, inputs, errors, overflow } = e.data;
              if (![buttons, inputs, errors].every(Number.isSafeInteger)) return;
              done(
                buttons +
                  " botão(ões), " +
                  inputs +
                  " campo(s), " +
                  errors +
                  " erro(s) de script, " +
                  (overflow ? "largura excedida" : "sem excesso horizontal"),
              );
            }
            let timer = setTimeout(() => done("verificação inconclusiva"), 6000);
            window.addEventListener("message", receive);
            frame.srcdoc =
              labDoc("") +
              '<script>(()=>{let errors=0;onerror=()=>{errors++};addEventListener("unhandledrejection",()=>errors++);addEventListener("load",()=>setTimeout(()=>parent.postMessage({kind:"firmaCheck",buttons:document.querySelectorAll("button").length,inputs:document.querySelectorAll("input,textarea,select").length,errors,overflow:document.documentElement.scrollWidth>innerWidth},"*"),300))})()<\/script>' +
              html;
            document.body.append(frame);
          }),
      ),
    )
  ).join(" | ");
}

function lab(index = -1) {
  const blocks = codeChunks.slice(),
    attached34 = blocks[index]?.photos34,
    fromChat = !!$("thread21"),
    back = index >= 0 ? current : null;
  let original = index < 0 ? "" : combineWeb(blocks, index);
  pc(
    "Firma OS · Testar tela",
    `<div class="bar"><button id="returnLab">Voltar</button><button id="toggleLab">Editar HTML</button><button id="desktopLab" aria-pressed="true">Computador</button><button id="mobileLab" aria-pressed="false">Celular</button><button id="runLab" class="accent">Executar</button><button id="downloadLab">Baixar HTML</button></div>
<div id="play"><textarea aria-label="Código HTML" placeholder="Cole o HTML com CSS e JavaScript e clique em Executar" id="editLab" spellcheck="false"></textarea><div id="screen"><div class="labEmpty">A prévia aparece aqui. Cole o HTML ou teste o exemplo abaixo.<br><button id="demoLab">Testar exemplo</button></div></div></div><div class="foot" id="labMsg" role="status" style="max-height:18vh;overflow:auto;overflow-wrap:anywhere">Cole seu HTML e clique em Executar. A prévia é local e não acessa a internet.</div>`,
  );
  let edit = $("editLab"),
    screen = $("screen"),
    mobile = false;
  edit.value = index >= 0 ? original : lab.draft || "";
  edit.hidden = index >= 0;
  const msg = $("labMsg");
  $("demoLab").onclick = () => {
    if (edit.value.trim() && !confirm("Substituir o código atual pelo exemplo?")) return;
    edit.value =
      '<main style="font:18px system-ui;padding:8%;color:#38265e"><h1>Olá, Firma!</h1><button style="font:inherit;padding:12px" onclick="this.textContent=String(Number(this.textContent)+1)">0</button> Clique para contar</main>';
    run();
  };
  function display(text, error = false) {
    screen.querySelector(".labWarning")?.remove();
    if (error && screen.querySelector("iframe")) {
      const note = document.createElement("div");
      note.className = "labWarning";
      note.textContent = text;
      screen.append(note);
    }
    msg.textContent = text;
    msg.style.color = error ? "#8c301c" : "#37305a";
    msg.style.fontWeight = error ? "700" : "400";
  }
  let dispose = () => {};
  function run() {
    dispose();
    const html = renderProjectPhotos(cleanWeb(edit.value), attached34);
    if (!html) {
      edit.hidden = false;
      if (screen.querySelector("iframe")) screen.replaceChildren();
      display("Cole o HTML no editor e clique em Executar.", true);
      edit.focus();
      return;
    }
    const f = document.createElement("iframe");
    f.title = "Prévia da entrega";
    f.setAttribute("sandbox", "allow-scripts allow-forms");
    f.referrerPolicy = "no-referrer";
    display("Carregando a prévia…");
    const timer = setTimeout(() => {
      if (f.isConnected)
        display("Sem sinal da prévia. Verifique o código em Editar HTML e tente novamente.", true);
    }, 5000);
    function receive(e) {
      if (!f.isConnected || e.source !== f.contentWindow || e.data?.kind !== "lab22") return;
      const { state, detail } = e.data;
      if (!["ok", "empty", "warn", "error"].includes(state) || typeof detail !== "string") return;
      clearTimeout(timer);
      display(
        state === "ok"
          ? "Prévia local · Dados temporários. Recursos externos bloqueados."
          : (state === "error" ? "Erro no código · " : "") + detail.slice(0, 350),
        state !== "ok",
      );
    }
    window.addEventListener("message", receive);
    dispose = () => {
      clearTimeout(timer);
      window.removeEventListener("message", receive);
    };
    f.srcdoc = labDoc(html);
    screen.replaceChildren(f);
    resizeLab();
    requestAnimationFrame(resizeLab);
  }
  const cleanup = () => {
    dispose();
    ro.disconnect();
    observer.disconnect();
    modal.removeEventListener("close", cleanup);
  };
  const observer = new MutationObserver(() => {
    if (!screen.isConnected) cleanup();
  });
  observer.observe(body, { childList: true });
  modal.addEventListener("close", cleanup);
  $("runLab").onclick = () => {
    if (innerWidth < 700 && edit.value.trim()) edit.hidden = true;
    run();
  };
  $("toggleLab").onclick = () => {
    edit.hidden = !edit.hidden;
    resizeLab();
  };
  $("returnLab").onclick = () =>
    fromChat ? chatRoom(chatIndex) : back ? historyView(back) : modal.close();
  function resizeLab() {
    const frame = screen.querySelector("iframe");
    if (!frame) return;
    const sw = screen.clientWidth,
      sh = screen.clientHeight;
    if (!sw || !sh) return;
    const w = mobile ? 390 : Math.max(1024, sw),
      zoom = Math.min(sw / w, 1),
      h = mobile ? Math.min(844, Math.ceil(sh / zoom)) : Math.ceil(sh / zoom);
    frame.style.cssText =
      "position:absolute;left:" +
      Math.max(0, (sw - w * zoom) / 2) +
      "px;top:" +
      Math.max(0, (sh - h * zoom) / 2) +
      "px;width:" +
      w +
      "px;height:" +
      h +
      "px;transform-origin:0 0;transform:scale(" +
      zoom +
      ");background:white;border:0";
  }
  screen.style.cssText = "position:relative;overflow:hidden;background:#aea6d3";
  let ro = new ResizeObserver(resizeLab);
  ro.observe(screen);
  for (let id of ["mobileLab", "desktopLab"])
    $(id).onclick = () => {
      mobile = id === "mobileLab";
      $("mobileLab").setAttribute("aria-pressed", mobile);
      $("desktopLab").setAttribute("aria-pressed", !mobile);
      resizeLab();
    };
  $("downloadLab").onclick = () =>
    saveAs("minha-tela.html", renderProjectPhotos(cleanWeb(edit.value), attached34));
  if (index >= 0 || edit.value.trim()) run();
  if (index < 0) {
    edit.oninput = () => (lab.draft = edit.value);
    edit.focus();
  }
}

function source(code, lang = "texto", photos34 = []) {
  let i = codeChunks.push({ code, lang, group: rich.group, photos34 }) - 1;
  return (
    '<div class="source"><div class="row"><span class="fill">' +
    esc(lang || "código") +
    '</span><button onclick="workbench(' +
    i +
    ')">Abrir no laboratório</button>' +
    (webChunk({ code, lang })
      ? '<button class="accent" onclick="lab(' + i + ')">Testar tela</button>'
      : "") +
    '<button onclick="copyText(this,renderCodeBlockPhotos(codeChunks[' +
    i +
    ']))">Copiar código</button><button onclick="saveCode(' +
    i +
    ')">Baixar</button></div><pre>' +
    esc(code) +
    "</pre></div>"
  );
}
function rich(text, photos = []) {
  rich.group = Symbol();
  let html = "",
    lines = text.replace(/\r\n?/g, "\n").split("\n");
  for (let j = 0; j < lines.length; j++) {
    let l = lines[j],
      t = l.trim(),
      m;
    if (!t) continue;
    if (t.startsWith("```")) {
      let chunk = [];
      while (++j < lines.length && !lines[j].trim().startsWith("```")) chunk.push(lines[j]);
      html += source(chunk.join("\n"), t.slice(3).trim(), photos);
      continue;
    }
    if ((m = t.match(/^(#{1,6})\s+(.*)/))) {
      let tag = m[1].length < 3 ? "h3" : "h4";
      html += "<" + tag + ">" + inline(m[2]) + "</" + tag + ">";
      continue;
    }
    if (
      t.includes("|") &&
      /^\s*\|?\s*:?-{3,}/.test(lines[j + 1] || "") &&
      lines[j + 1].includes("|")
    ) {
      let row = (v, k) =>
        "<tr>" +
        v
          .trim()
          .replace(/^\||\|$/g, "")
          .split("|")
          .map((q) => "<" + k + ">" + inline(q.trim()) + "</" + k + ">")
          .join("") +
        "</tr>";
      html += '<div class="wideTable"><table>' + row(t, "th");
      j++;
      while (lines[j + 1]?.includes("|")) html += row(lines[++j], "td");
      html += "</table></div>";
      continue;
    }
    let re = /^([-*+] |\d+[.)] )/;
    if (re.test(t)) {
      let tag = /^\d/.test(t) ? "ol" : "ul";
      html += "<" + tag + ">";
      while (true) {
        html += "<li>" + inline(lines[j].trim().replace(re, "")) + "</li>";
        if (!re.test(lines[j + 1]?.trim() || "")) break;
        j++;
      }
      html += "</" + tag + ">";
      continue;
    }
    html += /^---+$/.test(t) ? "<hr>" : "<p>" + inline(l) + "</p>";
  }
  return html;
}
async function copyText(b, text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    let t = document.createElement("textarea");
    modal.append(t);
    t.value = text;
    t.select();
    let ok = document.execCommand("copy");
    t.remove();
    if (!ok) {
      b.textContent = "Selecione o texto para copiar";
      return;
    }
  }
  let old = b.textContent;
  b.textContent = "Copiado!";
  setTimeout(() => (b.textContent = old), 1600);
}
function saveAs(name, text) {
  let link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 30000);
}
function saveCode(i) {
  let { lang, code } = codeChunks[i],
    ext = {
      javascript: "js",
      js: "js",
      python: "py",
      py: "py",
      css: "css",
      json: "json",
      html: "html",
      typescript: "ts",
      ts: "ts",
      sql: "sql",
      jsx: "jsx",
    }[lang.toLowerCase()];
  saveAs(
    "codigo-" + (i + 1) + "." + (typeof ext === "string" ? ext : "txt"),
    renderCodeBlockPhotos(codeChunks[i]),
  );
}
function log(a, task, text, model = "", job, step) {
  let g = job || group(task, "Individual");
  let v = {
    id: records.length + 1,
    learned: a.lessonsUsed || [],
    failureReport: a.state === "error" ? a.failureReport : "",
    firstFailure: a.firstFailure || "",
    partial: a.state === "error" ? a.live || "" : "",
    g,
    step: step || a.role,
    i: a.i,
    name: a.name,
    task,
    text,
    model,
    time: new Date().toLocaleTimeString("pt-BR"),
    duration: elapsed(a),
    error: a.state === "error",
    retry: a.state === "error" ? a.retry : null,
  };
  records.unshift(v);
  a.last = v;
  try {
    globalThis.firma37?.end(a, v);
  } catch (e) {
    console.warn("Registro indisponível", e);
  }
  $("total").textContent = records.length;
  refreshPC();
}
function historyView(v = records[0]) {
  current = v || null;
  tab = 0;
  listMode = false;
  pc(
    "Firma OS · Respostas",
    '<div class="bar"><button class="mobileList" onclick="toggleList()">Lista</button><button onclick="collab()">' +
      pixel("pair") +
      'Colaborar</button><button onclick="compose(0)">Nova tarefa</button><span class="fill"></span><span class="label" id="counter"></span><button id="saveBtn" onclick="saveGroup()">' +
      pixel("disk") +
      'Baixar tarefa</button></div><div class="workarea" id="workspace"><nav class="inset" id="folders" aria-label="Tarefas"></nav><section class="reader"><div id="tabs" class="tabstrip" role="tablist" aria-label="Conteúdo"></div><div class="letter inset" id="letter" tabindex="0" role="tabpanel"></div></section></div><div class="foot" id="bottom"></div>',
  );
  refreshPC();
  readRecord();
  if (!current) listMode = false;
}
function toggleList() {
  listMode = !listMode;
  $("workspace").classList.toggle("listing", listMode);
  document.querySelector(".mobileList").textContent = listMode ? "Voltar" : "Lista";
}
function saveGroup() {
  let list = records.filter((r) => r.g === current.g).reverse();
  saveAs(
    "Firma-tarefa-" + current.g.id + ".md",
    "# " +
      current.g.type +
      "\n\n" +
      current.g.task +
      evidence(current.g) +
      "\n\n" +
      list.map((r) => "## " + r.name + " — " + r.step + "\n\n" + r.text).join("\n\n"),
  );
}
function openRecord(id) {
  current = records.find((r) => r.id === id);
  tab = 0;
  if (listMode) toggleList();
  readRecord();
  document
    .querySelectorAll(".entry")
    .forEach((b) => b.classList.toggle("chosen", +b.dataset.record === id));
}
function refreshPC() {
  if (!$("folders") || !modal.open) return;
  let active = crew.filter((a) => ["work", "wait", "ask"].includes(a.state)),
    root = $("folders"),
    scroll = root.scrollTop,
    groups = [...new Set(records.map((v) => v.g))];
  $("counter").textContent = groups.length + " tarefa" + (groups.length === 1 ? "" : "s");
  let out = proposal ? '<button onclick="approval()">Aprovar divisão</button>' : "";
  if (active.length || meeting || flows.size)
    out +=
      '<div class="caption">Em andamento</div>' +
      [...flows].map((f) => "<p>" + esc(f.title) + "</p>").join("") +
      active
        .map(
          (a) =>
            '<button class="entry" onclick="compose(' +
            a.i +
            ')">' +
            face(a) +
            "<span>" +
            a.name +
            '<small data-live="' +
            a.i +
            '">' +
            status(a) +
            "</small></span></button>",
        )
        .join("");
  out += '<div class="caption">Minhas tarefas</div>';
  for (let g of groups) {
    out +=
      '<div class="folder">' + pixel("folder") + "<b>" + esc(g.task.slice(0, 140)) + "</b></div>";
    for (let v of records.filter((r) => r.g === g).reverse())
      out +=
        '<button data-record="' +
        v.id +
        '" class="entry ' +
        (v === current ? "chosen" : "") +
        '" onclick="openRecord(' +
        v.id +
        ')">' +
        face(crew[v.i]) +
        '<span class="fill">' +
        v.name +
        "<small>" +
        (v.error ? "Falha · " : "") +
        esc(v.step) +
        "</small></span><time>" +
        v.time.slice(0, 5) +
        "</time></button>";
  }
  root.innerHTML =
    out + (!records.length ? '<p class="muted">As respostas desta aba vão aparecer aqui.</p>' : "");
  root.scrollTop = scroll;
  if (!current && records.length) openRecord(records[0].id);
  if (!current) readRecord();
  if (current && current !== records[0] && $("latest")) {
    $("latest").hidden = false;
  }
}
function readRecord() {
  let v = current,
    letter = $("letter"),
    tabs = $("tabs"),
    foot = $("bottom");
  $("saveBtn").disabled = !v;
  codeChunks = [];
  tabs.innerHTML = "";
  if (!v) {
    let waiting = flows.size || meeting || crew.some((a) => a.abort);
    letter.innerHTML =
      '<div style="display:flex;min-height:100%"><div class="blank">' +
      pixel("pc") +
      "<h3>" +
      (waiting ? "Equipe em atividade" : "Sua caixa de entregas") +
      "</h3><p>" +
      (waiting
        ? esc(
            [...flows][0]?.title ||
              "A primeira resposta vai aparecer aqui assim que estiver pronta.",
          )
        : "Crie uma tarefa em conjunto ou envie um código para revisão. Cada participante ganha uma página própria.") +
      "</p>" +
      (waiting ? "" : '<button class="accent" onclick="collab()">Montar equipe</button>') +
      "</div></div>";
    foot.innerHTML = pixel("disk") + "Histórico temporário desta aba";
    return;
  }
  let formatted = rich(v.text, v.g.photos34),
    choices = [
      "Resposta",
      "Pedido",
      ...(codeChunks.length ? ["Código (" + codeChunks.length + ")"] : []),
      ...(v.g.sources?.length ? ["Fontes"] : []),
    ];
  let preview = codeChunks.findIndex(webChunk);
  if (preview >= 0) choices.push("Prévia");
  choices.forEach((name, k) => {
    let b = document.createElement("button");
    b.id = "tab" + k;
    b.textContent = name;
    b.setAttribute("role", "tab");
    b.setAttribute("aria-selected", tab === k);
    b.setAttribute("aria-controls", "letter");
    b.tabIndex = tab === k ? 0 : -1;
    b.onclick = () => {
      if (name === "Prévia") return lab(preview);
      tab = k;
      readRecord();
      $("tab" + tab).focus();
    };
    b.onkeydown = (e) => {
      let p = { ArrowRight: k + 1, ArrowLeft: k - 1, Home: 0, End: choices.length - 1 }[e.key];
      if (p !== undefined) {
        e.preventDefault();
        $("tab" + ((p + choices.length) % choices.length)).click();
      }
    };
    tabs.appendChild(b);
  });
  letter.setAttribute("aria-labelledby", "tab" + tab);
  let content = formatted;
  if (tab === 0 && preview >= 0 && v.g.photos34?.length)
    content =
      '<small style="display:block;margin:8px 0">Fotos anexadas · ' +
      v.g.photos34.length +
      ". Use Testar tela e Baixar HTML para guardar as imagens no site.</small>" +
      content;
  if (tab === 0 && preview >= 0)
    content =
      '<button class="accent" onclick="lab(' +
      preview +
      ')">Executar site criado</button>' +
      content;
  else if (tab === 0) {
    let delivery = records.find((r) => r.g === v.g && !r.error && /\x60{3}html/i.test(r.text));
    if (delivery)
      content =
        '<button onclick="openRecord(' +
        delivery.id +
        ')">Abrir entrega com HTML</button>' +
        content;
  }
  if (tab === 0 && !v.error) content = firma37.decorate(v) + content;
  if (tab === 1)
    content =
      '<h3>Pedido original</h3><div class="original">' +
      esc(v.g.task) +
      "</div>" +
      (v.g.task !== v.task
        ? "<details><summary>Ver material enviado a " +
          v.name +
          '</summary><div class="original">' +
          esc(v.task) +
          "</div></details>"
        : "");
  if (tab === 1 && v.g.photos34?.length)
    content +=
      '<h3>Fotos do site</h3><div class="row" style="flex-wrap:wrap">' +
      v.g.photos34
        .map(
          (x) =>
            '<figure style="width:110px;margin:4px"><img alt="" style="width:100%;height:74px;object-fit:cover;border:3px solid white;box-shadow:2px 2px #514568" src="' +
            x.url +
            '"><figcaption>' +
            esc(x.role) +
            "<small>" +
            esc(x.caption) +
            "</small></figcaption></figure>",
        )
        .join("") +
      "</div>";
  if (tab === 1 && v.learned?.length)
    content += "<p><b>Aulas enviadas</b> · " + v.learned.map(esc).join(" · ") + "</p>";
  if (tab === 0 && !v.error && v.step === "Ata final")
    content =
      '<button class="accent" onclick="collab(current,false,1)">Passar o plano para Davi</button>' +
      content;
  if (choices[tab] === "Fontes") content = showSources(v.g.sources);
  else if (tab === 2) {
    let items = codeChunks;
    codeChunks = [];
    content = items.map((b) => source(b.code, b.lang, b.photos34)).join("");
  }
  if (v.firstFailure && tab === 0)
    content =
      '<p class="alert">Histórico da recuperação · ' + esc(v.firstFailure) + "</p>" + content;
  if (v.error && tab === 0) {
    if (v.resume)
      content +=
        "<details><summary>Revisar material desta etapa · " +
        v.task.length +
        ' caracteres</summary><p>Edite o pedido e as referências, se necessário. As etapas concluídas serão preservadas.</p><textarea id="stepContext" rows="7">' +
        esc(v.task) +
        "</textarea></details>";
    if (v.failureReport)
      content +=
        '<button onclick="copyText(this,current.failureReport)">Copiar diagnóstico</button>';
    if (v.partial)
      content += "<button onclick=\"saveAs('parcial.md',current.partial)\">Baixar parcial</button>";
    if (v.resume || (v.retry && !v.obsolete))
      content +=
        '<button class="accent" id="retry" onclick="retryRecord()">' +
        (v.resume
          ? "Retomar desta etapa"
          : v.partial
            ? "Continuar do trecho salvo"
            : "Tentar novamente") +
        "</button>";
    if (v.resume || (v.retry && !v.obsolete)) {
      const options = catalog
        .filter((m) => backupAllowed(m.id) && m.id !== v.model)
        .sort((a, b) => routeOrder(a) - routeOrder(b));
      if (options.length)
        content +=
          '<div style="margin:12px 0"><label>Trocar modelo de ' +
          esc(v.name) +
          ' nesta aba<br><select id="retryModel" style="max-width:100%">' +
          options.map((m) => "<option>" + esc(m.id) + "</option>").join("") +
          '</select></label> <button onclick="retryRecord(true)">Trocar e retomar</button></div>';
    }
    if (loginTask(v.g.task)) content += loginLink();
    content += '<button onclick="models(current.i)">Modelos e diagnóstico</button>';
  }
  letter.innerHTML =
    '<div class="identity">' +
    face(crew[v.i]) +
    '<div class="fill"><strong>' +
    v.name +
    "</strong> · " +
    esc(v.step) +
    " · " +
    levels[v.g.speed || "medium"][0] +
    "<small>" +
    v.time +
    " · " +
    v.duration +
    " · " +
    esc(v.model || "OpenRouter") +
    '</small></div><span class="stamp">' +
    (v.error ? "FALHA" : "ENTREGUE") +
    "</span></div><article>" +
    content +
    "</article>";
  letter.scrollTop = 0;
  foot.innerHTML =
    '<button onclick="copyText(this,current.text)">Copiar resposta</button><button id="latest" onclick="openRecord(records[0].id)">Mais recente</button><span class="fill"></span>' +
    (v.error
      ? '<button onclick="compose(current.i)">Abrir ficha</button>'
      : '<button onclick="collab(current)">Encaminhar</button><button class="accent" onclick="collab(current,true)">Pedir revisão</button>');
  $("latest").hidden = v === records[0];
}

const recipes = {
  full: ["Equipe completa", 2, 1, 5, true],
  feature: ["Pesquisa, código e revisão", 2, 1, 5, true],
  senior: ["Davi · desenvolvimento direto", -1, 1, -1, false],
  seniorReview: ["Davi desenvolve e Rafa revisa", -1, 1, 5, true],
  code: ["Código com revisão", -1, 4, 5, true],
  words: ["Pesquisa e redação", 2, 3, 5, true],
  design: ["Design e desenvolvimento", 7, 1, 5, true],
  audit: ["Revisar código existente", -1, 5, -1, false],
  custom: ["Personalizar equipe", -1, 4, -1, false],
};
let draft = null;
function fromCard(i) {
  let t = $("job").value,
    src = crew[i].sources.slice();
  collab(null, false, i);
  $("brief").value = draft.task = t;
  draft.sources = src;
  netTools($("pairWeb"), draft);
}
function collab(origin = null, review = false, author = null, restore = false) {
  let analyst = hires().find((a) => a.role === "Inteligência de mercado"),
    writer = hires().find((a) => a.role === "Publicidade");
  if (analyst && writer)
    recipes.market26 = [
      "Mercado e anúncio · " + analyst.name + " + " + writer.name,
      analyst.i,
      writer.i,
      -1,
      false,
    ];
  else delete recipes.market26;
  if (!restore) {
    let preset = review
      ? "audit"
      : origin
        ? "custom"
        : author === 3
          ? "words"
          : author === 1
            ? "design"
            : author === 4
              ? "code"
              : author !== null
                ? "custom"
                : "feature";
    let [, help, main, judge, redo] = recipes[preset];
    if (author !== null) main = author;
    if (origin && !review && author === null)
      main = origin.g.type === "Reunião" ? 1 : origin.i === 1 ? 4 : 1;
    draft = {
      origin,
      preset,
      help,
      main,
      judge,
      redo,
      task: origin
        ? review
          ? "Revise a entrega, identifique problemas e sugira correções."
          : origin.g.type === "Reunião"
            ? "Execute o plano aprovado na reunião. Entregue a implementação pronta conforme os requisitos."
            : "Continue a partir desta entrega e faça a sua parte."
        : "",
      file: "",
      filename: "",
    };
  }
  let d = draft;
  if (!d.photos34) {
    d.owner34 = author === null ? null : crew[author];
    d.photos34 = mergeProjectPhotos(origin?.g, d.owner34);
  }
  d.extras ??= [];
  d.sources ??= d.origin?.g.type === "Reunião" ? [] : d.origin?.g.sources?.slice() || [];
  pc(
    "Firma OS · Trabalho conjunto",
    '<div class="well inset"><div class="row">' +
      pixel("pair") +
      '<b>Quem vai trabalhar junto?</b></div><label for="preset">Tipo de trabalho</label><select id="preset">' +
      Object.entries(recipes)
        .map(([id, [name]]) => '<option value="' + id + '">' + name + "</option>")
        .join("") +
      '</select><div id="stages"></div><div id="extraCrew"></div><label class="tick"><input type="checkbox" id="again">Devolver a revisão ao autor para corrigir</label><label for="brief">Pedido para a equipe</label><textarea id="brief" rows="4" maxlength="12000" placeholder="Ex. Bia, organize os requisitos de um cardápio. Lucas, faça o HTML. Rafa, revise o código."></textarea><label class="tick"><input type="checkbox" id="testWeb">Executar o HTML gerado em prévias isoladas antes da revisão</label><small>Roda JavaScript local em 390 e 1280 px. Verifica largura, campos, botões e erros iniciais.</small><div id="pairWeb"></div><div id="attach"></div><p class="alert" id="err" role="alert"></p><small>Confira o material antes de enviar. Cada etapa recebe as contribuições relevantes, com trechos abreviados para os textos longos de apoio. Todos recebem as fontes anexadas. Rafa lê o código sem executá-lo. Use um arquivo de texto sem senhas ou chaves.</small></div><div class="foot"><span class="fill" id="cost"></span><button id="launch" class="accent"></button></div>',
    true,
  );
  addPhotoButton(d, () => crew[d.main], $("pairWeb"));
  $("testWeb").checked = !!d.testWeb;
  $("testWeb").onchange = (e) => (d.testWeb = e.target.checked);
  netTools($("pairWeb"), d);
  $("brief").value = d.task;
  $("brief").oninput = (e) => (d.task = e.target.value);
  $("preset").value = d.preset;
  $("preset").onchange = (e) => {
    d.preset = e.target.value;
    [, d.help, d.main, d.judge, d.redo] = recipes[d.preset];
    d.extras = d.preset === "full" ? [0, 4, 3, 6, 7, ...hires().map((a) => a.i)] : [];
    draw();
  };
  $("again").onchange = (e) => {
    d.redo = e.target.checked;
    cost();
  };
  function cost() {
    let canRedo = d.judge >= 0 || d.extras.some((i) => i === 1 || i === 5);
    $("again").disabled = !canRedo;
    $("again").checked = d.redo && canRedo;
    let count =
      1 + d.extras.length + Number(d.help >= 0) + Number(d.judge >= 0) + Number(d.redo && canRedo);
    if ($("fast38")?.checked) count = 1;
    if ($("staged38")?.checked)
      count = $("plan38")
        .value.split("\n")
        .filter((x) => x.trim()).length;
    $("cost").textContent =
      count + " solicitaç" + (count === 1 ? "ão" : "ões") + " · somente modelos gratuitos";
    $("launch").textContent = token ? "Iniciar trabalho" : "Conectar IA";
  }
  function draw() {
    $("stages").innerHTML = "";
    for (let [key, label] of [
      ["help", "1. Dar apoio"],
      ["main", "2. Produzir"],
      ["judge", "3. Revisar"],
    ]) {
      let node = document.createElement("div");
      node.className = "step";
      let a = crew[d[key]];
      node.innerHTML =
        (a ? face(a) : "<span></span>") +
        "<b>" +
        label +
        '</b><select aria-label="' +
        label +
        '">' +
        (key !== "main" ? '<option value="-1">Sem esta etapa</option>' : "") +
        roster()
          .map((b) => '<option value="' + b.i + '">' + b.name + " · " + b.role + "</option>")
          .join("") +
        "</select>";
      let sel = node.querySelector("select");
      sel.value = d[key];
      sel.onchange = () => {
        d[key] = +sel.value;
        d.preset = "custom";
        $("preset").value = "custom";
        if (d.judge < 0) d.redo = false;
        draw();
        $("stages")
          .querySelector('[aria-label="' + label + '"]')
          .focus();
      };
      $("stages").appendChild(node);
    }
    $("again").checked = d.redo && d.judge >= 0;
    extrasUI(d, cost);
  }
  draw();
  stages38.attach(d, cost);
  if (d.origin) relayEditor(d);
  else {
    $("attach").innerHTML =
      '<label for="local">Anexar um arquivo de texto ou código, se quiser</label><input id="local" type="file"><div class="row"><small id="filename" class="fill"></small><button id="detach">Remover</button></div>';
    function fileLabel() {
      $("filename").textContent = d.filename;
      $("detach").hidden = !d.file;
    }
    fileLabel();
    $("detach").onclick = () => {
      d.file = d.filename = $("local").value = "";
      fileLabel();
    };
    let input = $("local"),
      error = $("err"),
      button = $("launch");
    input.onchange = async () => {
      let f = input.files[0];
      if (!f) return;
      button.disabled = input.disabled = true;
      d.file = d.filename = error.textContent = "";
      try {
        if (f.size > 200000) throw Error();
        let raw = await f.text();
        if (!raw.trim() || raw.includes("\0") || raw.length > 50000) throw Error();
        d.file = raw;
        d.filename = f.name;
      } catch {
        error.textContent = "Escolha um arquivo de texto com até 50 mil caracteres.";
        input.value = "";
      } finally {
        button.disabled = input.disabled = false;
        if (input.isConnected) fileLabel();
      }
    };
  }
  $("launch").onclick = () => {
    if ($("staged38").checked) {
      const steps = $("plan38")
        .value.split("\n")
        .map((x) => x.trim())
        .filter(Boolean);
      if (!steps.length || steps.length > 12)
        return ($("err").textContent = "Informe de 1 a 12 etapas.");
      if (!d.task.trim() && !d.file && !d.origin)
        return ($("err").textContent = "Informe o projeto.");
      if (d.origin && !d.packet?.trim())
        return ($("err").textContent = "Confira o material da reunião.");
      if (!token) {
        settings("pair");
        return;
      }
      if (d.searching || $("local")?.disabled) return;
      if (d.owner34) d.photos34 = copyProjectPhotos(d.owner34);
      modal.close();
      stages38.start({ ...d, task: d.task || d.origin?.g.task || d.filename }, steps);
      return;
    }
    if ($("fast38").checked) {
      d.fast38 = true;
      d.help = -1;
      d.judge = -1;
      d.extras = [];
      d.redo = false;
    }
    let selected = [d.help, d.main, d.judge, ...d.extras].filter((n) => n >= 0);
    let error = (t) => {
      $("err").textContent = t;
      $("err").scrollIntoView({ block: "nearest" });
    };
    if (d.searching) return error("Aguarde o fim da busca.");
    if ($("local")?.disabled) return error("Aguarde o arquivo carregar.");
    if (new Set(selected).size !== selected.length)
      return error("Escolha uma pessoa diferente para cada etapa.");
    if (d.origin && !d.packet?.trim())
      return error("Revise o material da etapa ou escolha Usar tudo.");
    if (!d.task.trim() && !d.file && !d.origin)
      return error("Escreva o pedido ou forneça o material.");
    if (!token) {
      settings("pair");
      return;
    }
    let busy = selected
      .map((n) => crew[n])
      .find(
        (a) =>
          a.abort ||
          a.reserved ||
          a.coordinating ||
          a.state === "ask" ||
          proposal?.list.includes(a),
      );
    if (busy || meeting)
      return error("Aguarde " + (busy?.name || "a equipe") + " concluir a tarefa atual.");
    if (d.owner34) d.owner34.photos34 = [];
    modal.close();
    startPair({ ...d }, selected);
  };
}
function extrasUI(d, cost) {
  let occupied = [d.help, d.main, d.judge];
  d.extras = (d.extras || []).filter((i) => !occupied.includes(i));
  let area = $("extraCrew");
  let remaining = roster().filter((a) => !occupied.includes(a.i));
  area.innerHTML =
    '<div class="row"><b class="fill">Mais participantes</b><button id="allExtra" type="button"></button></div><div class="extraGrid"></div>';
  let btn = $("allExtra"),
    grid = area.lastChild;
  function sync() {
    btn.textContent = d.extras.length === remaining.length ? "Desmarcar extras" : "Incluir todos";
    grid.querySelectorAll("input").forEach((el) => (el.checked = d.extras.includes(+el.value)));
    cost();
  }
  for (let a of remaining) {
    let el = document.createElement("label");
    el.innerHTML =
      '<input type="checkbox" value="' +
      a.i +
      '">' +
      face(a) +
      "<span>" +
      a.name +
      "<small>" +
      a.role +
      "</small></span>";
    el.firstChild.onchange = (e) => {
      if (e.target.checked) d.extras.push(a.i);
      else d.extras = d.extras.filter((n) => n !== a.i);
      sync();
    };
    grid.append(el);
  }
  btn.onclick = () => {
    d.extras = d.extras.length === remaining.length ? [] : remaining.map((a) => a.i);
    sync();
  };
  sync();
}
function startPair(d, selected) {
  const task = d.task.trim() || "Analise o material anexado.",
    g = withSources(group(task, "Trabalho conjunto"), d);
  const material = d.origin
    ? "\n\nReferência para esta tarefa\n" + (d.packet ?? sourceBrief(d.origin))
    : d.file
      ? "\n\nArquivo " + d.filename + "\n" + d.file
      : "";
  if (d.fast38) g.speed = "simple";
  const steps = [],
    people = new Set(selected),
    notes = [];
  const add = (i, label, instruction) => steps.push({ i, label, instruction });
  for (let i of [7, 2, ...hires().map((a) => a.i), 3, 6, 1, 4, 5, 0])
    if (d.help === i || (people.has(i) && d.extras.includes(i) && ![0, 1, 5].includes(i)))
      add(
        i,
        "Apoio",
        "Prepare insumos e requisitos para " +
          crew[d.main].name +
          " conforme sua profissão. Seja específico, até 220 palavras. Não escreva a entrega final.",
      );
  add(
    d.main,
    d.main === 5 ? "Revisão" : "Produção",
    d.main === 5
      ? "Revise o material fornecido e proponha correções com gravidade, impacto e testes."
      : "Produza a entrega solicitada usando o apoio recebido. Forneça código completo em blocos Markdown quando solicitado.",
  );
  const judges = [
    ...new Set([...[1, 5].filter((i) => d.extras.includes(i)), ...(d.judge >= 0 ? [d.judge] : [])]),
  ];
  for (let i of judges)
    add(
      i,
      "Revisão",
      "Revise a entrega do autor segundo a sua especialidade. Confira requisitos, erros e casos extremos. Indique trechos, impacto e como corrigir e testar. Seja objetivo.",
    );
  if (d.redo && judges.length)
    add(
      d.main,
      "Versão final",
      "Revise os pareceres, corrija os problemas e entregue a versão completa substituindo a anterior. Forneça código completo quando aplicável.",
    );
  if (d.extras.includes(0))
    add(
      0,
      "Resumo final",
      "Faça uma síntese curta dos resultados reais e indique ao usuário qual entrega usar. Não reescreva o código.",
    );
  let pos = 0,
    override = null,
    resumeData = null;
  async function run() {
    let flow = { title: "", g },
      key = token;
    if (
      selected.some((i) => {
        let a = crew[i];
        return (
          a.reserved || a.abort || a.coordinating || a.state === "ask" || proposal?.list.includes(a)
        );
      }) ||
      meeting
    ) {
      notify("Aguarde a equipe ficar livre antes de retomar.");
      return;
    }
    flows.add(flow);
    for (let i of selected) {
      let a = crew[i];
      a.reserved = true;
      a.paired = flow;
      go(a, -1);
    }
    let failed = null;
    try {
      for (; pos < steps.length; pos++) {
        let { i, label, instruction } = steps[pos],
          a = crew[i];
        flow.current = a;
        flow.title = "Etapa " + (pos + 1) + " de " + steps.length + " · " + a.name + " · " + label;
        if (token !== key || !token) {
          a.state = "error";
          a.begin = a.finish = performance.now();
          log(a, task, "A conexão mudou. Reconecte e retome a etapa.", "Erro", g, label);
          failed = a.last;
          break;
        }
        let context = relayContext(notes, label);
        const packet = override ?? task + material + context;
        override = null;
        let result,
          resuming = resumeData;
        resumeData = null;
        try {
          result = await request(a, packet, instruction, false, false, g, label, resuming);
        } catch {
          failed = a.last;
          break;
        }
        if (d.testWeb && ["Produção", "Versão final"].includes(label)) {
          let report = await checkSite(result, g.photos34);
          if (report) {
            result += "\n\nVerificação de carregamento (sem testar cliques) · " + report;
            a.last.text = result;
            a.result = result;
            refreshPC();
          }
        }
        notes.push({ name: a.name, label, result });
      }
    } finally {
      flows.delete(flow);
      for (let i of selected) {
        let a = crew[i];
        a.reserved = false;
        a.paired = null;
        if (!assembled && ["error", "idle"].includes(a.state)) rest(a);
      }
      if (failed) {
        failed.resume = (edited) => {
          if (
            selected.some(
              (i) =>
                crew[i].reserved ||
                crew[i].abort ||
                crew[i].coordinating ||
                crew[i].state === "ask" ||
                proposal?.list.includes(crew[i]),
            )
          ) {
            notify("Há participantes ocupados. Tente mais tarde.");
            return;
          }
          override = edited?.trim() || failed.task;
          resumeData = failed.retry;
          failed.resume = null;
          failed.obsolete = true;
          run();
        };
        if (current === failed && modal.open && $("letter")) readRecord();
      }
      refreshPC();
      notify(
        pos === steps.length
          ? "Trabalho em conjunto concluído"
          : "Pausa na etapa " +
              (pos + 1) +
              " · " +
              (failed?.text.split("\n")[0] || "Ver atividades"),
      );
    }
  }
  run();
}

async function plan(task, job = group(task, "Delegação"), resume30 = null) {
  let a = crew[0];
  try {
    let text = await request(
      a,
      task,
      "Escolha de 1 a 3 especialistas. " +
        roster()
          .slice(1)
          .map((b) => b.name + " = " + b.role)
          .join(", ") +
        '. Para visual inclua Duda primeiro e Rafa. Para desenvolvimento escolha Davi como autor principal, salvo indicação do usuário. Lucas pode implementar componentes complementares. Rafa revisa. Responda apenas um objeto JSON, sem markdown, neste formato {"Clara":"instrução específica","Rafa":"instrução específica"}.',
      false,
      true,
      job,
      "Plano",
      resume30,
    );
    let d = JSON.parse(text.slice(text.indexOf("{"), text.lastIndexOf("}") + 1));
    let list = roster()
      .slice(1)
      .filter((b) => typeof d[b.name] === "string" && d[b.name].trim())
      .slice(0, 3);
    if (!list.length) throw Error();
    for (let [i, j] of [
      [4, 5],
      [7, 5],
    ])
      if (list.includes(crew[i]) && !list.includes(crew[j])) {
        list.push(crew[j]);
        d[crew[j].name] = "Revise o material de " + crew[i].name;
      }
    proposal = { task, list, d, job };
    refreshPC();
    notify("Augusto precisa da sua aprovação. Clique para ver.");
  } catch {
    if (a.state === "ask") {
      a.state = "done";
      notify("Augusto respondeu sem um plano válido. Consulte Atividades.");
    }
  }
}
function approval() {
  if (!proposal) return;
  let { task, list, d } = proposal;
  show(
    "Aprovar divisão do trabalho",
    "<p>" +
      esc(task) +
      "</p>" +
      list.map((b) => "<h3>" + b.name + "</h3><p>" + esc(d[b.name]) + "</p>").join("") +
      "<small>O pedido e os textos produzidos serão compartilhados entre os participantes via OpenCode. Até " +
      (list.length + 1) +
      ' novas solicitações, incluindo o resumo de Augusto.</small><div class="actions row"><button class="accent" onclick="runTeam()">Aprovar</button><button onclick="proposal=null;crew[0].state=\'idle\';if(!assembled)rest(crew[0]);modal.close();notify(\'Proposta recusada.\')">Recusar</button></div>',
  );
}
async function runTeam() {
  if (!proposal) return;
  let { task, list, d, job } = proposal;
  if (!token) {
    settings();
    return;
  }
  if (list.some((a) => a.reserved || ["work", "wait"].includes(a.state))) {
    notify("Aguarde os agentes ocupados.");
    modal.close();
    return;
  }
  proposal = null;
  modal.close();
  let boss = crew[0];
  boss.state = "wait";
  boss.finish = 0;
  boss.coordinating = true;
  let context = "";
  for (let b of list) b.reserved = true;
  for (let group of [[7], [2], ...hires().map((a) => [a.i]), [3, 4], [1], [6], [5]]) {
    if (!token) break;
    let replies = await Promise.all(
      list
        .filter((b) => group.includes(b.i))
        .map(async (b) => {
          try {
            return (
              b.name +
              " — " +
              (await request(
                b,
                task + "\n\nSua parte: " + d[b.name] + context,
                "",
                true,
                false,
                job,
                b.role,
              ))
            );
          } catch {
            return b.name + " — falha na solicitação.";
          }
        }),
    );
    context += replies.length
      ? "\n\n" + replies.map((v) => (/\x60{3}/.test(v) ? v : compactBrief(v, 900))).join("\n")
      : "";
  }
  list.forEach((b) => (b.reserved = false));
  boss.coordinating = false;
  if (!token) {
    boss.state = "error";
    boss.finish = performance.now();
    notify("Reconecte a IA para solicitar o resumo.");
    return;
  }
  request(
    boss,
    task + context,
    "Consolide as contribuições em uma entrega única e indique eventuais falhas.",
    false,
    false,
    job,
    "Resumo final",
  ).catch(() => {});
}

// Gestão isolada. O envio ao OpenCode continua funcionando sem IndexedDB.
