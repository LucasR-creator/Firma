/* Offline checks of the actual frontend functions, with controlled dependencies. */
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const web = path.join(__dirname, "..", "web");
const read = (name) => fs.readFileSync(path.join(web, name), "utf8");
const section = (source, start, end) => {
  const a = source.indexOf(start), b = source.indexOf(end, a);
  assert(a >= 0 && b > a, "Source section must exist");
  return source.slice(a, b);
};

async function main() {
  const skills = read("skills-chat.js");
  const photo = read("meetings-photos.js");
  const ctx = vm.createContext({ records: [], console });
  vm.runInContext(section(skills, "function compactBrief(", "function useMinutes(")
    + section(skills, "function asksForMinutes(", "function meetingCard(")
    + section(skills, "function relayContext(", "function relayEditor(")
    + section(photo, "function copyProjectPhotos(", "function describeProjectPhotos("), ctx);
  ctx.records.push(
    {error:true, g:{type:"Reunião"}, step:"Ata final"},
    {error:false, g:{type:"Reunião", task:"Criar loja"}, step:"Ata final", name:"Augusto", text:"Usar azul e login"},
  );
  assert.match(ctx.sourceBrief(ctx.lastMinutes()), /Usar azul e login/);
  assert(ctx.asksForMinutes("Execute o que combinamos na reunião"));
  assert(!ctx.asksForMinutes("Crie um site"));
  const notes = [{label:"Apoio",name:"Duda",result:"Use azul"},
    {label:"Produção",name:"Davi",result:"Código completo"}];
  assert.match(ctx.relayContext(notes,"Produção"), /Use azul/);
  assert.match(ctx.relayContext(notes,"Revisão"), /Código completo/);
  const original = {photos34:[{key:"foto",caption:"Original"}]};
  const copy = ctx.copyProjectPhotos(original);
  copy[0].caption = "Changed";
  assert.equal(original.photos34[0].caption,"Original");
  assert.equal(ctx.mergeProjectPhotos(original,original).length,1);
  console.log("PASS: ata, contexto entre agentes e fotos");

  // A minimal test double for IndexedDB. The real persistence contract,
  // state transitions and checkpoint logic are executed without paid requests.
  const rows = new Map();
  const indexedDB = {open() {
    const req = {result: {transaction() {
      const tx = {objectStore() {return {
        put(p) { rows.set(p.id,structuredClone(p)); return {result:p.id}; },
        get(id) { return {result:structuredClone(rows.get(id))}; },
        getAll() { return {result:[...rows.values()].map(structuredClone)}; },
      };}};
      queueMicrotask(() => tx.oncomplete());
      return tx;
    }}};
    queueMicrotask(() => req.onsuccess());
    return req;
  }};
  let calls = 0;
  const stageCtx = vm.createContext({
    indexedDB, console, crew:[{},{}], token:"test",
    chatBusy:()=>false, notify:()=>{}, group:(task,type)=>({task,type}),
    modal:{open:false}, request:async (a,q) => {
      calls++;
      if (calls === 2) throw Error("falha simulada");
      return JSON.stringify({files:{"index.html":"<main>Base</main>"}});
    },
  });
  // Expose internal run only in this test; no production API change.
  const stages = read("project-stages.js");
  const instrumented = stages.replace("return { view, start, attach, defaults, parse };",
    "return { view, start, attach, defaults, parse, run };");
  assert.notEqual(stages,instrumented);
  vm.runInContext(instrumented.split("updateFloorButton();")[0],stageCtx);
  const api=stageCtx.stages38;
  assert.throws(()=>api.parse('{"files":{"../escape":"x"}}'));
  assert.throws(()=>api.parse('{"files":{"constructor":"x"}}'));
  assert.throws(()=>api.parse('{"files":[]}'));
  assert.equal(api.parse('{"files":{"index.html":"<main>Oi</main>"}}')["index.html"],"<main>Oi</main>");
  const project={id:"test",task:"Loja",worker:1,steps:["Base","Pedidos"],done:0,files:{},error:""};
  await api.run(project);
  assert.equal(rows.get("test").done,1);
  assert.match(rows.get("test").error,/falha simulada/);
  stageCtx.request=async(a,q)=>{
    assert.match(q,/Base<\/main>/);
    assert.match(q,/Etapa 2\/2/);
    return JSON.stringify({files:{"app.js":"console.log(2)"}});
  };
  await api.run(rows.get("test"));
  assert.equal(rows.get("test").done,2);
  assert.equal(rows.get("test").files["index.html"],"<main>Base</main>");
  assert.equal(rows.get("test").files["app.js"],"console.log(2)");
  assert.equal(rows.get("test").error,"");
  assert.equal(calls,2);
  console.log("PASS: validação, falha, checkpoint, retomada sem repetir a etapa concluída");
}

main().catch(e=>{console.error(e);process.exitCode=1;});
