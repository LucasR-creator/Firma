globalThis.stages38 = (() => {
  const db = new Promise((ok, fail) => {
    const r = indexedDB.open("firma.etapas", 1);
    r.onupgradeneeded = () => r.result.createObjectStore("projetos", { keyPath: "id" });
    r.onsuccess = () => ok(r.result);
    r.onerror = () => fail(r.error);
  });
  db.catch(() => {});
  async function store(mode, fn) {
    const d = await db;
    return new Promise((ok, fail) => {
      const t = d.transaction("projetos", mode),
        r = fn(t.objectStore("projetos"));
      t.oncomplete = () => ok(r?.result);
      t.onabort = () => fail(t.error || Error("Falha ao salvar etapas."));
    });
  }
  const save = (p) => store("readwrite", (s) => s.put(p));
  const get = (id) => store("readonly", (s) => s.get(id));
  const list = () => store("readonly", (s) => s.getAll());
  function defaults(task) {
    const t = task.toLowerCase();
    if (/hamburg|burger|card[aá]pio/.test(t))
      return [
        "Base visual e login de demonstração",
        "Cardápio e personalização",
        "Carrinho e pedidos",
        "Estoque e relatórios",
        "Integração e ajustes finais",
      ];
    return [
      "Estrutura e interface inicial",
      "Funcionalidade principal",
      "Funcionalidades complementares",
      "Integração e ajustes finais",
    ];
  }
  function parse(raw) {
    let text = raw
      .trim()
      .replace(/^```(?:json)?\s*/i, "")
      .replace(/\s*```$/, "");
    const obj = JSON.parse(text);
    if (!obj || !obj.files || typeof obj.files !== "object" || Array.isArray(obj.files))
      throw Error("Resposta sem objeto files válido.");
    const entries = Object.entries(obj.files);
    if (!entries.length || entries.length > 40) throw Error("Quantidade de arquivos inválida.");
    for (const [name, body] of entries)
      if (
        !/^[a-zA-Z0-9_][a-zA-Z0-9_.-]{0,90}$/.test(name) ||
        ["__proto__", "constructor", "prototype"].includes(name) ||
        typeof body !== "string" ||
        !body.trim() ||
        body.length > 180000
      )
        throw Error("Nome ou conteúdo de arquivo inválido.");
    return Object.fromEntries(entries);
  }
  function view(id) {
    pc(
      "Firma · Projetos por etapas",
      '<div class="bar"><button id="list38">Projetos salvos</button><button id="new38">Nova tarefa</button></div><section class="inset" id="stageView38" style="overflow:auto;padding:16px;flex:1"></section>',
    );
    $("list38").onclick = () => view();
    $("new38").onclick = () => collab();
    const root = $("stageView38");
    const btn = (label, fn) => {
      const b = document.createElement("button");
      b.textContent = label;
      b.onclick = () => Promise.resolve(fn()).catch((e) => notify(e.message));
      root.append(b);
      return b;
    };
    const para = (t) => {
      const p = document.createElement("p");
      p.textContent = t;
      root.append(p);
    };
    (async () => {
      if (!id) {
        const projects = await list();
        if (!projects.length) para("Nenhum projeto por etapas salvo.");
        for (const p of projects)
          btn(p.task.slice(0, 65) + " · " + p.done + "/" + p.steps.length, () => view(p.id));
        return;
      }
      const p = await get(id);
      if (!p) throw Error("Projeto não encontrado.");
      para(p.task);
      p.steps.forEach((s, i) =>
        para((i < p.done ? "Concluída" : i === p.done ? "Próxima" : "Pendente") + " · " + s),
      );
      if (p.error) para("Última falha · " + p.error);
      para(Object.keys(p.files).join(" · ") || "Nenhum arquivo salvo ainda.");
      btn("Baixar arquivos salvos (.zip)", () => {
        if (!Object.keys(p.files).length) return notify("Sem arquivos salvos.");
        return download(p);
      });
      if (p.done < p.steps.length) btn("Retomar próxima etapa", () => run(p));
      if (p.done === p.steps.length) para("Etapas geradas. Confira os testes no Laboratório.");
    })().catch((e) => para("Falha ao abrir: " + e.message));
  }
  async function download(p) {
    const blob = createProjectZip({ files: p.files });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "Firma-etapas.zip";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 30000);
  }
  const active = new Set();
  async function run(p) {
    const a = crew[p.worker];
    if (!a || chatBusy(a) || active.has(p.id) || !token)
      return notify("Aguarde o funcionário ficar disponível e conectar a IA.");
    active.add(p.id);
    try {
      for (; p.done < p.steps.length; ) {
        const step = p.steps[p.done],
          idx = p.done;
        const names = Object.keys(p.files);
        // Arquivos pequenos seguem completos. Em projetos maiores, o usuário pode inspecionar cada versão salva.
        const context = names.map((n) => ({ name: n, content: p.files[n] }));
        const serialized = JSON.stringify(context);
        if (serialized.length > 100000)
          throw Error(
            "Projeto grande demais para enviar com segurança. Baixe os arquivos e continue no Laboratório.",
          );
        p.error = "";
        await save(p);
        const q =
          "Projeto: " +
          p.task +
          "\nEtapa " +
          (idx + 1) +
          "/" +
          p.steps.length +
          ": " +
          step +
          "\nEtapas: " +
          p.steps.join(" | ") +
          "\nArquivos atuais: " +
          serialized;
        const out = await request(
          a,
          q,
          'Implemente somente a etapa atual. Retorne um objeto JSON válido com a propriedade "files", um mapa de nomes de arquivos para conteúdo completo. Inclua apenas arquivos novos ou alterados. Preserve o comportamento anterior. Sem explicações ou Markdown.',
          false,
          false,
          group(p.task, "Etapas"),
          "Etapa " + (idx + 1),
        );
        const changes = parse(out);
        const next = {
          ...p,
          files: { ...p.files, ...changes },
          done: idx + 1,
          error: "",
          times: [...(p.times || []), Date.now()],
        };
        await save(next);
        p = next;
        notify("Etapa " + p.done + " salva · " + step);
      }
    } catch (e) {
      p.error = String(e.message || e).slice(0, 400);
      try {
        await save(p);
      } catch {}
      notify("Etapas pausadas · " + p.error);
    } finally {
      active.delete(p.id);
      if (modal.open && $("stageView38")) view(p.id);
    }
  }
  async function start(d, steps) {
    const a = crew[d.main];
    if (!a || chatBusy(a) || !token) return notify("Funcionário ocupado ou sem conexão.");
    const p = {
      id: crypto.randomUUID(),
      task: d.task + (d.packet ? "\n" + d.packet : d.file ? "\n" + d.file : ""),
      worker: d.main,
      steps,
      files: {},
      done: 0,
      error: "",
    };
    try {
      await save(p);
    } catch (e) {
      notify("Não foi possível salvar as etapas.");
      return;
    }
    try {
      view(p.id);
      await run(p);
    } catch (e) {
      notify("Projeto salvo. Abra Projetos por etapas para retomar. " + e.message);
    }
  }
  function attach(d, cost) {
    const el = document.createElement("div");
    el.className = "inset";
    el.style.padding = "10px";
    el.innerHTML =
      '<label class="tick"><input id="fast38" type="checkbox"> Entrega direta · somente o autor</label><small>Uma solicitação, sem apoio ou revisão automática. Para tarefas pequenas.</small><label class="tick"><input id="staged38" type="checkbox"> Desenvolver por etapas com salvamento</label><small>Uma solicitação por etapa. A revisão de equipe fica desativada neste modo.</small><div hidden id="planBox38"><label>Uma etapa por linha<textarea id="plan38" rows="5"></textarea></label></div>';
    $("launch").parentElement.before(el);
    const box = $("staged38"),
      plan = $("plan38");
    const fast = $("fast38");
    box.onchange = () => {
      if (box.checked) fast.checked = false;
      $("planBox38").hidden = !box.checked;
      if (box.checked && !plan.value) plan.value = defaults(d.task).join("\n");
      cost();
    };
    fast.onchange = () => {
      if (fast.checked) box.checked = false;
      $("planBox38").hidden = !box.checked;
      cost();
    };
    $("brief").addEventListener("input", () => {
      if (!plan.dataset.edited) plan.value = defaults(d.task).join("\n");
    });
    plan.oninput = () => {
      plan.dataset.edited = "1";
      cost();
    };
  }
  return { view, start, attach, defaults, parse };
})();

updateFloorButton();
requestAnimationFrame(frame);
