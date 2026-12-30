#!/usr/bin/env python3
"""Firma local. Execute com python3 firma.py no Ubuntu com OpenCode instalado."""
import os,subprocess,tempfile,shutil,json,re,secrets,base64,zlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
exe=shutil.which('opencode')

import signal
from pathlib import Path
pluginFolder=tempfile.TemporaryDirectory(prefix='firma-monitor-')
plugin=Path(pluginFolder.name)
(plugin/'package.json').write_text('{"name":"firma-local","type":"module","main":"index.js"}')
(plugin/'index.js').write_text(r'''import {appendFileSync,writeFileSync} from "node:fs";
export const FirmaMonitor=async()=>{
 const guarded=process.env.FIRMA_GUARD;
 const trace=process.env.FIRMA_LIVE;
 const mark=value=>{
  if(trace)try{appendFileSync(trace,JSON.stringify(value)+"\n")}catch{}
 };
 const block=()=>{
  mark({blocked:true});
  throw new Error("Firma: somente texto. Responda sem chamar ferramentas.");
 };
 const hooks={
  "chat.params":async({model})=>{
   const cost=model?.cost;
   const zero=v=>v===undefined||v===0||(v&&typeof v==="object"&&Object.values(v).every(zero));
   const endpoint=model?.api?.url,expectedHost=model?.providerID==="opencode"?"opencode.ai":"openrouter.ai";
   const wrongAPI=(model?.api?.id&&model.api.id!==model.id)||(endpoint&&endpoint!=="https://"+expectedHost&&!endpoint.startsWith("https://"+expectedHost+"/"));
   if(!model||wrongAPI||model.providerID+"/"+model.id!==process.env.FIRMA_EXPECTED||cost?.input!==0||cost?.output!==0||!zero(cost)){
    mark({priceBlocked:true});
    throw new Error("Firma: modelo ou custo não autorizado.");
   }
  },
  "tool.execute.before":async()=>block(),
  "permission.ask":async(_,out)=>{out.status="deny";mark({blocked:true})}
 };
 // Mesmo em "Saída final", acompanhe o progresso sem armazenar conteúdo de raciocínio.
 const visible=process.env.FIRMA_PREVIEW==="1";
 const assistants=new Set(),parts=new Map();
 let tick=0,first=true,activeSession;
 function pulse(kind){
  const now=Date.now();
  if(now-tick>=1500){tick=now;mark({activity:kind})}
 }
 const reason=e=>{
  const d=e?.data||e||{};
  const hint=String(d.message||"").match(/free usage limit reached|rate.?limit|too many requests|quota exceeded|usage limit reached|daily limit|requests per minute|overload|capacity|temporarily|unavailable|unauthorized|forbidden|timeout|socket|model not found|invalid api key|payment required|context.length|\b[45][0-9]{2}\b/i);
  return {status:Number(d.statusCode)||0,hint:hint?.[0]||""};
 };
 hooks.event=async({event:{type,properties:p={}}})=>{
  if(first){first=false;mark({listening:true})}
  const sid=p.sessionID||p.info?.sessionID||p.part?.sessionID;
  if(activeSession&&sid&&sid!==activeSession)return;
  if(type==="message.updated"&&p.info?.role==="assistant"){
   activeSession??=sid;
   assistants.add(p.info.id);
   if(p.info.error)mark({failure:true,...reason(p.info.error)});
   return;
  }
  if(type==="session.error"&&p.error){mark({failure:true,...reason(p.error)});return}
  if(type==="session.status"&&p.status?.type==="retry"){mark({retry:true,...reason(p.status)});return}
  if(type==="message.part.updated"){
   const v=p.part;
   if(!v||!v.id||v.synthetic||v.ignored||!["text","reasoning"].includes(v.type))return;
   if(!assistants.has(v.messageID))return;
   const part=parts.get(v.id)||{type:v.type,length:0};
   parts.set(v.id,part);
   if(typeof v.text==="string"&&v.text.length>part.length){
    if(visible&&part.type==="text")mark(v.text.slice(part.length));
    else pulse(part.type);
    part.length=v.text.length;
   }
   return;
  }
  if(type==="message.part.delta"&&p.field==="text"&&typeof p.delta==="string"&&p.delta.length){
   const part=parts.get(p.partID);
   if(!part){pulse("delta");return}
   part.length+=p.delta.length;
   if(visible&&part.type==="text")mark(p.delta);
   else pulse(part.type);
  }
 };
 writeFileSync(guarded,"ready",{mode:0o600});
 return hooks;
};
''',encoding='utf-8')
import time,queue
TASK_IDLE_SECONDS=15*60
# Só vale após erro do provedor, nunca durante geração normal ou espera na fila.
PROVIDER_RECOVERY_SECONDS=30
class ProviderFailure(Exception):
 def __init__(self,code,status=None):
  self.status=str(status) if re.fullmatch(r'[45][0-9]{2}',str(status)) else ''
  self.code=code
  super().__init__(issues.get(code,issues['provider']))
issues={
 'paid':'Modo grátis. Preço zero não confirmado ou catálogo vencido. Abra Modelos e atualize a lista.',
 'free_limit':'O OpenCode recusou esta chamada por limite gratuito (Free usage limit reached). A Firma interrompeu a tentativa. Aguarde ou escolha outro modelo em Modelos.',
 'guard':'O bloqueio de ferramentas não iniciou. A tarefa foi interrompida por segurança. Confira os plugins do OpenCode v1 e a configuração local.',
 'blocked':'A Firma bloqueou uma ferramenta. Peça uma resposta em texto e forneça os dados necessários na mensagem.',
 'eligibility':'O serviço recusou o acesso gratuito nesta conexão. Verifique o acesso ao modelo no OpenCode.',
 'retry_limit':'O OpenCode registrou um aviso de limite, mas não concluiu a resposta. O saldo não foi confirmado. Compare em Modelos → Diagnosticar.',
 'retry_rate':'O OpenCode indicou excesso de solicitações e não completou a nova tentativa. Aguarde um pouco e tente novamente.',
 'local_engine':'O Ollama local não respondeu. Verifique se está rodando no Ubuntu e se há memória suficiente para o modelo.',
 'local_model':'Esse modelo não está disponível para conversa local. Atualize a lista e escolha um modelo instalado no Ollama.',
 'local_timeout':'O modelo local demorou para responder. Tente um modelo menor.',
 'dns':'Não foi possível localizar o servidor do provedor. Verifique o DNS e a internet no Ubuntu.',
 'tls':'Falha na verificação do certificado HTTPS. Confira a data e os certificados do Ubuntu.',
 'provider_timeout':'A conexão com o provedor expirou. Tente novamente ou selecione outro serviço.',
 'stream':'O OpenCode informou uma falha no fluxo de resposta sem detalhar o motivo. Teste a conexão em Modelos.',
 'api':'O serviço recusou a chamada do OpenCode sem informar o motivo reconhecível. Teste a conexão em Modelos.',
 'auth':'Acesso negado pelo provedor. Confira a conexão da conta no OpenCode ou selecione outro modelo.',
 'credit':'O provedor exige saldo. Escolha uma opção gratuita em Modelos.',
 'rate':'O serviço limitou esta chamada. Aguarde antes de tentar novamente.',
 'missing':'Modelo indisponível. Atualize a lista e escolha outro modelo.',
 'context':'O pedido ultrapassa o limite do modelo. Reduza o texto ou os anexos.',
 'request':'O provedor recusou os parâmetros do pedido. Teste outro modelo.',
 'network':'Falha de conexão entre o OpenCode e o provedor. Confira a internet no Ubuntu.',
 'busy':'Provedor temporariamente indisponível. Tente outro modelo ou aguarde.',
 'provider':'O provedor falhou sem informar um código específico. Teste outro modelo em Modelos.',
 'probe':'O teste do OpenCode não recebeu resposta em 90 segundos.',
 'empty':'OpenCode terminou sem entregar texto. Tente outro modelo.',
 'length':'O modelo atingiu o limite de saída desta resposta.',
 'task_idle':'O modelo ficou 15 minutos sem atividade. Retome para continuar a etapa.',
 'filtered':'O provedor interrompeu a resposta com um filtro de conteúdo.',
 'step_error':'O OpenCode informou uma falha ao finalizar a etapa.',
 'cli_exit':'O processo do OpenCode foi encerrado antes de confirmar a entrega.',
 'incomplete':'A resposta foi interrompida antes da conclusão.',
 'setup':'O OpenCode não iniciou corretamente. Confira o comando opencode no Ubuntu.'
}
def classify(text,status=None):
 if re.search(r'free usage limit reached',text,re.I):return 'free_limit'
 if re.search(r'only (?:be used |available )?from within opencode|can only be used in opencode|not eligible for free',text,re.I):return 'eligibility'
 if str(status) in ('401','403'):return 'auth'
 if str(status) in ('402',):return 'credit'
 if re.search(r'ENOTFOUND|EAI_AGAIN|getaddrinfo',text,re.I):return 'dns'
 if re.search(r'certificate|ERR_TLS|SSL_ERROR',text,re.I):return 'tls'
 if re.search(r'ETIMEDOUT|timed out|timeout|deadline exceeded',text,re.I):return 'provider_timeout'
 if not status:
  code_match=re.search(r'(?:HTTP(?:/\d(?:\.\d)?)?|status(?:code)?)["\s:=]+([45]\d\d)\b',text,re.I)
  if code_match:status=code_match[1]
 if str(status).isdigit():status=int(status)
 else:status=None
 if status in (None,0,400,422) and re.search(r'context.length|context.window|too many tokens|prompt too long|maximum context',text,re.I):return 'context'
 if status in (None,0,400,422) and re.search(r'modelnotfound|model not found|no endpoints|model.*(?:does not exist|not available|not supported|deprecated)',text,re.I):return 'missing'
 if status and 500<=status<600:return 'busy'
 code={400:'request',401:'auth',403:'auth',402:'credit',404:'missing',413:'context',422:'request',429:'rate',408:'network',500:'busy',502:'busy',503:'busy',504:'busy'}.get(status)
 if code:return code
 for pattern,key in [
  (r'rate.?limit(?:ed| exceeded| reached)|too many requests|quota exceeded|usage limit reached|daily limit reached|\b429\b','rate'),
  (r'unauthorized|forbidden|invalid api key|authentication|not authenticated|\b40[13]\b','auth'),
  (r'insufficient.credit|payment required|\b402\b','credit'),
  (r'context.length|context.window|too many tokens|prompt too long','context'),
  (r'modelnotfound|model not found|not found.*model|no endpoints|model.*not available','missing'),
  (r'ECONN|ENOTFOUND|cannot connect|fetch failed|ETIMEDOUT|timed out|timeout|certificate|socket|EAI_AGAIN','network'),
  (r'\b50[0234]\b|overload|capacity|temporarily|internal server error|unavailable','busy')]:
  if re.search(pattern,text,re.I):return key
 return 'provider'


# A integração local usa somente o endereço de loopback, sem proxy nem redirecionamento.
import http.client,threading
LOCAL='ollama-local/'
def ollama_json(path,body=None):
 con=http.client.HTTPConnection('127.0.0.1',11434,timeout=2)
 try:
  con.request('GET' if body is None else 'POST','/api/'+path,None if body is None else json.dumps(body),{'Content-Type':'application/json'})
  result=con.getresponse()
  if result.status!=200:raise ValueError()
  return json.loads(result.read(2000000))
 finally:con.close()
def local_models():
 try:
  items=ollama_json('tags')['models']
  return [LOCAL+m['name'] for m in items if m.get('size',0)>1000000 and re.fullmatch(r'[a-zA-Z0-9_./:-]+',m.get('name','')) and 'cloud' not in m['name'].lower() and not (m.get('remote_host') or m.get('remote_model'))]
 except Exception:return []

def local_chat(model,messages,handler,probe):
 name=model[len(LOCAL):]
 def send(mark,value):
  handler.wfile.write((mark+value+'\n').encode());handler.wfile.flush()
 events=queue.Queue(maxsize=512)
 closed=threading.Event()
 con=http.client.HTTPConnection('127.0.0.1',11434,timeout=45 if probe else None)
 def post(kind,data):
  while not closed.is_set():
   try:events.put((kind,data),timeout=.25);return
   except queue.Full:pass
 def read():
  try:
   info=ollama_json('show',{'model':name})
   if info.get('remote_model') or info.get('remote_host') or 'completion' not in info.get('capabilities',['completion']):
    post('error','local_model');return
   payload={'model':name,'messages':[{'role':m['role'],'content':m['content']} for m in messages],'stream':True}
   con.request('POST','/api/chat',json.dumps(payload),{'Content-Type':'application/json'})
   res=con.getresponse()
   if res.status!=200:
    post('error','local_model' if res.status in (400,404) else 'local_engine');return
   for line in res:
    if closed.is_set():return
    if not line.strip():continue
    obj=json.loads(line)
    if obj.get('error'):post('error','local_engine');return
    if obj.get('message',{}).get('thinking'):post('activity',None)
    t=obj.get('message',{}).get('content')
    if t:post('text',t)
    if obj.get('done'):
     post('error','length') if obj.get('done_reason')=='length' else post('done',None)
     return
   post('error','incomplete')
  except Exception:post('error','local_engine')
  finally:con.close()
 start=beat=last=time.monotonic()
 output=[]
 send('~','Carregando modelo no Ollama local')
 threading.Thread(target=read,daemon=True).start()
 try:
  while True:
   try:kind,data=events.get(timeout=.25)
   except queue.Empty:kind=data=None
   now=time.monotonic()
   if kind=='error':raise ProviderFailure(data)
   if kind=='done':
    ans=''.join(output)
    if not ans.strip():raise ProviderFailure('empty')
    return ans
   if kind=='text':
    output.append(data);last=beat=now;send('+',json.dumps(data))
   if kind=='activity':last=now
   if not probe and now-last>=TASK_IDLE_SECONDS:raise ProviderFailure('task_idle')
   if probe and now-start>=45:raise ProviderFailure('local_timeout')
   if now-beat>=3:
    send('~','Ollama local · aguardando texto há '+str(int(now-last))+' s');beat=now
 finally:
  closed.set()
  try:
   if con.sock:con.sock.shutdown(2)
  except (OSError,AttributeError):pass
  con.close()

# Modo opcional --local. Arquivos oficiais com versões e conteúdo fixados.
import sys,atexit
terminal_input29=None
if '--catalogo-terminal' in sys.argv[1:]:
 if sys.stdin.isatty():raise SystemExit('Use opencode models --verbose | python3 Firma-OpenCode.py --catalogo-terminal')
 print('Firma 38 · recebendo a lista do terminal…',flush=True)
 terminal_input29=sys.stdin.buffer.read(64*1024*1024+1)
 if len(terminal_input29)>64*1024*1024:raise SystemExit('A lista excedeu 64 MB.')
offline='--local' in sys.argv[1:]
qwen_id='firma-local/qwen-coder'
def start_qwen():
 import hashlib,platform,socket,tarfile,urllib.request

 if sys.platform!='linux' or platform.machine().lower() not in ('x86_64','amd64') or not hasattr(tarfile,'data_filter'):
  raise SystemExit('O modo --local requer Ubuntu x86-64 e Python atualizado com suporte a tarfile.data_filter.')
 cache=Path.home()/'.cache'/'firma-qwen'
 cache.mkdir(parents=True,exist_ok=True,mode=0o700)
 def obtain(name,url,expected,size):
  f=cache/name
  def verified(path):
   if not path.is_file() or path.stat().st_size!=size:return False
   h=hashlib.sha256()
   with path.open('rb') as src:
    for part in iter(lambda:src.read(1024*1024),b''):h.update(part)
   return h.hexdigest()==expected
  if verified(f):return f
  if not offline:raise ValueError('Cache incompleto. Use --local para reparar.')
  with tempfile.TemporaryDirectory(dir=cache) as tmp:
   t=Path(tmp)/name
   for n in range(3):
    try:
     print('Baixando',name,'·',round(size/1000000),'MB',flush=True)
     with urllib.request.urlopen(url,timeout=100) as src,t.open('wb') as dst:
      progress=0
      while True:
       buf=src.read(1024*1024)
       if not buf:break
       dst.write(buf)
       if dst.tell()>size:raise ValueError('Tamanho divergente')
       if dst.tell()*10//size>progress:
        progress=dst.tell()*10//size;print(progress*10,'%',flush=True)
     if not verified(t):raise ValueError('Arquivo não confere com a versão verificada')
     t.replace(f)
     return f
    except (ValueError,OSError) as e:
     if n==2:raise SystemExit('Não foi possível baixar e validar '+name+' · '+str(e))
     time.sleep(2)
 print('Verificando os arquivos locais do Qwen Coder…',flush=True)
 bundle=obtain('llama-b13655.tar.gz','https://github.com/ggml-org/llama.cpp/releases/download/b13655/llama-b13655-bin-ubuntu-x64.tar.gz','29b56bf2489e23db3fdde84b515c1ecf737da305f20a08772d51d42206e5990a',24813270)
 model=obtain('qwen-coder-0.5b.gguf','https://huggingface.co/Qwen/Qwen2.5-Coder-0.5B-Instruct-GGUF/resolve/main/qwen2.5-coder-0.5b-instruct-q4_k_m.gguf','1d9614638d18024d0fbb36575a15f1302a3adf044df10345688ec4f6e1c4ff32',491400064)
 tmp=tempfile.TemporaryDirectory(dir=cache,prefix='engine-')
 atexit.register(tmp.cleanup)
 with tarfile.open(bundle,'r:gz') as contents:contents.extractall(tmp.name,filter='data')
 import ctypes
 engine=Path(tmp.name)/'llama-b13655'
 env={'PATH':os.defpath,'HOME':tmp.name,'LD_LIBRARY_PATH':str(engine)}
 try:ctypes.CDLL('libgomp.so.1')
 except OSError:
  print('Biblioteca libgomp ausente. Preparando cópia privada do Debian (116 kB)…')
  dep=obtain('libgomp1.deb','https://deb.debian.org/debian/pool/main/g/gcc-12/libgomp1_12.2.0-14+deb12u1_amd64.deb','48fec46bda7f5b1638b9e959889bfbc20491247d402d120bb152687eb48143d7',115772)
  if not shutil.which('dpkg-deb'):raise SystemExit('Falta dpkg-deb. Instale libgomp1 no Ubuntu.')
  subprocess.run(['dpkg-deb','-x',str(dep),tmp.name],check=True)
  env['LD_LIBRARY_PATH']+=':'+str(Path(tmp.name)/'usr/lib/x86_64-linux-gnu')
 cmd=[str(engine/'llama-completion'),'-m',str(model),'-c','4096','-t',str(min(os.cpu_count() or 2,4)),'-cnv','-st','--simple-io','--no-display-prompt','--no-warmup','--temp','0','--seed','42','-n','1536']
 return cmd,env,tmp.name
cache_dir=Path.home()/'.cache'/'firma-qwen'
local_config=None
if offline or '--diagnostico-lab' not in sys.argv and all((cache_dir/name).is_file() for name in ['llama-b13655.tar.gz','qwen-coder-0.5b.gguf']):
 try:local_config=start_qwen()
 except (Exception,SystemExit) as exc:print('Qwen indisponível:',exc,flush=True)

def run_qwen(prompt,handler=None,probe=False):
 cmd,env,folder=local_config
 def send(mark,s):
  if handler:
   handler.wfile.write((mark+s+'\n').encode());handler.wfile.flush()
 with tempfile.TemporaryDirectory(dir=folder) as job:
  src=Path(job)/'prompt.txt'
  src.write_text(prompt,encoding='utf8')
  if len(prompt.encode())>16000:raise ProviderFailure('context')
  with tempfile.TemporaryFile() as diag:
   try:
    proc=subprocess.Popen(cmd+['-f',str(src)],stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=diag,cwd=folder,env=env)
   except OSError as e:raise RuntimeError('Falha ao executar llama-completion · '+str(e))
   try:
    send('~','Qwen local · processando na CPU')
    started=last=time.monotonic();previous=0
    while True:
     try:out=proc.communicate(timeout=3)[0];break
     except subprocess.TimeoutExpired as exc:
      now=time.monotonic();elapsed=int(now-started)
      received=len(exc.output or b'')
      if received>previous:previous=received;last=now
      if handler and not probe and now-last>=TASK_IDLE_SECONDS:
       if exc.output:send('+',json.dumps(exc.output.decode('utf8','ignore')))
       raise ProviderFailure('task_idle')
      if (probe or not handler) and elapsed>90:raise ProviderFailure('local_timeout')
      send('~','Qwen local · '+str(elapsed)+' s')
    answer=out.decode('utf8','replace').strip().removesuffix('[end of text]').strip()
    if proc.returncode or not answer:
     diag.seek(0)
     logs=diag.read().decode(errors='replace').splitlines()
     bad=[s for s in logs if re.search('error|failed|cannot|missing|not found|unable|too long|invalid',s,re.I)]
     hint={-4:'Instrução de CPU incompatível',-9:'Processo encerrado pelo sistema. Confira a memória do WSL',-11:'Falha de acesso à memória'}.get(proc.returncode,'')
     reason=' · '.join(s[:350] for s in (bad or logs)[-4:])
     if 'too long' in reason.lower():raise ProviderFailure('context')
     raise RuntimeError('Motor local · saída '+str(proc.returncode)+' '+hint+' '+reason)
    send('+',json.dumps(answer))
    return answer
   finally:
    if proc.poll() is None:proc.kill();proc.wait()
    proc.stdout.close()

if local_config:
 print('Firma 38 · testando Qwen na CPU sem llama-server…',flush=True)
 try:
  result=run_qwen('Responda apenas OK')
  print('Resposta do Qwen:',result[:90],flush=True)
 except Exception as e:print('Qwen indisponível:',e,flush=True);local_config=None
# Fila única para poupar a memória do WSL. Só encerramos grupos iniciados aqui.
from contextlib import contextmanager
import select
stopping=threading.Event()
gate=threading.Condition()
tickets=[]
active_lock=threading.Lock()
active=set()

def check_client(handler):
 if stopping.is_set():raise BrokenPipeError()
 if handler is not None:
  poll=select.poll()
  poll.register(handler.connection,select.POLLHUP|select.POLLERR|getattr(select,'POLLRDHUP',0))
  if poll.poll(0):raise BrokenPipeError()

@contextmanager
def turn(handler=None):
 token=object()
 with gate:tickets.append(token)
 try:
  next_notice=0
  while True:
   check_client(handler)
   with gate:
    pos=tickets.index(token)
    if not pos:break
   if handler and time.monotonic()>=next_notice:
    handler.wfile.write(f'~Na fila · {pos} antes desta chamada\n'.encode())
    handler.wfile.flush()
    next_notice=time.monotonic()+2
   with gate:
    if tickets[0] is not token:gate.wait(.4)
  yield
 finally:
  with gate:
   tickets.remove(token)
   gate.notify_all()

def spawn(argv,**opts):
 with active_lock:
  if stopping.is_set():raise BrokenPipeError()
  p=subprocess.Popen(argv,start_new_session=True,**opts)
  active.add(p)
  return p

def terminate_group(p):
 # Mesmo que o processo principal já tenha saído, pode haver filhos com os pipes abertos.
 with active_lock:
  if p not in active:return
  try:
   os.killpg(p.pid,signal.SIGTERM)
   deadline=time.monotonic()+.8
   while time.monotonic()<deadline:
    p.poll()
    os.killpg(p.pid,0)
    time.sleep(.04)
   os.killpg(p.pid,signal.SIGKILL)
  except ProcessLookupError:pass
  try:p.wait(timeout=2)
  except subprocess.TimeoutExpired:return
  active.discard(p)

def shutdown_cli():
 stopping.set()
 with active_lock:running=list(active)
 for p in running:terminate_group(p)

def cli_info(args,seconds):
 # Wait for the CLI itself. Inherited stderr descriptors must not hold up the catalog.
 with tempfile.TemporaryFile() as out,tempfile.TemporaryFile() as err:
  p=spawn([exe,*args],cwd=str(Path.home()),env=dict(os.environ,PWD=str(Path.home())),
          stdin=subprocess.DEVNULL,stdout=out,stderr=err)
  try:
   p.wait(timeout=seconds)
  except subprocess.TimeoutExpired as e:
   e.output=os.pread(out.fileno(),out.tell(),0)
   raise
  finally:terminate_group(p)
  out.seek(0);err.seek(0)
  return subprocess.CompletedProcess(p.args,p.returncode,out.read(),err.read())

def command(args,data,handler,probe=False,direct=False):
 if not exe:raise ProviderFailure('setup')
 with turn(handler):
  check_client(handler)
  if args[2] in models and not remote_allowed(args[2]):
   handler.wfile.write('~Revalidando o catálogo antes da próxima etapa…\n'.encode());handler.wfile.flush()
   renew_catalog(True)
   check_client(handler)
  if not remote_allowed(args[2]):raise ProviderFailure('paid')
  return run_once(args,data,handler,probe,direct,time.monotonic())

def pending_failure(cause):
 return {'free_limit':'retry_limit','rate':'retry_rate'}.get(cause,cause or 'provider')

def run_once(args,data,handler,probe,direct,origin):
 import threading
 started=last=beat=time.monotonic()
 recovered=False;fault=None;fault_status=None;failure_count=0;fault_at=None;complete=False;parts=[];seen=set()
 frames=queue.Queue()
 def read(pipe,kind):
  try:
   for raw in pipe:
    line=raw.decode('utf-8','replace')
    if kind=='log' and ('small=true' in line or not re.search('free usage limit reached|ERROR |AI_RetryError|fetch failed|ETIMEDOUT|ENOTFOUND|ECONN|EAI_AGAIN|certificate|statusCode|message=loading path=|message=process session|message=stream providerID|stream error|AI_APICallError|modelnotfound|retrying|providerapi|configuration is invalid|failed to load plugin',line,re.I)):continue
    frames.put((kind,line))
  finally:frames.put(('end',kind))
 def push(mark,msg):
  handler.wfile.write((mark+msg+'\n').encode());handler.wfile.flush()
 with tempfile.TemporaryDirectory(prefix='firma-job-') as folder:
  path=Path(folder)/'monitor.jsonl';path.touch(mode=0o600)
  guard=Path(folder)/'guard'
  cwd=Path(folder)/'work';cwd.mkdir(mode=0o700)
  model=args[2]
  reference=probe and getattr(handler,'reference',False)
  env=os.environ.copy()
  env['PWD']=str(cwd)
  args=['run','-m',model,'--format','json','--title','Firma','--print-logs']
  handler.variant32=lightweight_model_variant(model) if not probe and getattr(handler,'light32',False) else ''
  if handler.variant32:args.extend(['--variant',handler.variant32])
  route='referência' if reference else 'firma' if direct else 'monitor'
  # Não altere OPENCODE_PERMISSION do usuário nem grave configurações no Ubuntu.
  # A extensão v1 recusa a execução de ferramentas. A CLI não interativa também
  # precisa de aprovação se chegar a solicitar uma ação. Nunca ativar --auto.
  try:cfg=json.loads(env.get('OPENCODE_CONFIG_CONTENT','{}'))
  except ValueError:raise ProviderFailure('guard')
  if not isinstance(cfg,dict) or not isinstance(cfg.get('plugin',[]),list):raise ProviderFailure('guard')
  cfg['model']=cfg['small_model']=model
  cfg['enabled_providers']=[model.split('/',1)[0]]
  cfg['plugin']=[*cfg.get('plugin',[]),(plugin/'index.js').as_uri()]
  existing=cfg.get('permission',{})
  if isinstance(existing,str):existing={'*':existing}
  if not isinstance(existing,dict):raise ProviderFailure('guard')
  cfg['permission']={k:'deny' if existing.get(k)=='deny' or existing.get('*')=='deny' else 'ask'
                     for k in dict.fromkeys(['*',*existing,*'read edit write patch glob grep list bash task external_directory todowrite question webfetch websearch codesearch lsp skill'.split()])}
  env.update(FIRMA_EXPECTED=model,FIRMA_LIVE=str(path),FIRMA_GUARD=str(guard),FIRMA_PREVIEW='0' if direct or reference else '1',
             OPENCODE_CONFIG_CONTENT=json.dumps(cfg))
  if reference:
   args.append('Responda apenas OK')
  payload=(('Responda apenas OK' if probe else data)+'\n').encode()
  def feed(pipe):
   try:
    with pipe:pipe.write(payload)
   except (BrokenPipeError,OSError,ValueError):pass
  proc=spawn([exe,*args],cwd=str(cwd),env=env,stdin=subprocess.DEVNULL if reference else subprocess.PIPE,
             stdout=subprocess.PIPE,stderr=subprocess.PIPE)
  handler.route=route
  handler.stage='envio ainda não detectado'
  handler.listening=False;handler.signals=0;handler.started=False
  handler.finishReason='';handler.exitCode=None;limited=False
  handler.chars=len(payload.decode());handler.received=0
  handler.outTokens=None;handler.reasonTokens=None
  handler.warning=''
  handler.requests=0
  trace=secrets.token_hex(3)
  handler.trace=trace
  handler.recovered=False
  print('Firma',trace,args[2],'teste' if probe else 'tarefa',route,flush=True)
  try:
   if proc.stdin is not None:threading.Thread(target=feed,args=(proc.stdin,),daemon=True).start()
   for pipe,k in [(proc.stdout,'event'),(proc.stderr,'log')]:
    threading.Thread(target=read,args=(pipe,k),daemon=True).start()
   ended=0;sending=False;progress=False;offset=0;stop_at=None
   with path.open('rb') as stream:
    while True:
     check_client(handler)
     batch=[]
     try:batch.append(frames.get(timeout=.15))
     except queue.Empty:pass
     while not frames.empty() and len(batch)<500:batch.append(frames.get_nowait())
     now=time.monotonic()
     for k,line in batch:
      if k=='end':ended+=1;continue
      if complete or limited:continue
      if k=='log':
       if 'agent=title' in line or 'agent=summary' in line:continue
       provider=re.search(r'\bproviderID=([^ ]+)',line)
       model=re.search(r'\bmodelID=([^ ]+)',line)
       if provider and model and provider[1]+'/'+model[1].strip()!=args[2]:continue
       if 'free usage limit reached' in line.lower():raise ProviderFailure('free_limit')
       if 'failed to load plugin' in line.lower():raise ProviderFailure('guard')
       if 'message=loading path=' in line:continue
       if 'message=process session' in line:
        if not guard.is_file():raise ProviderFailure('guard')
        handler.stage='processamento da sessão iniciado'
        sending=True
        continue
       if 'message=stream providerID' in line:
        if not guard.is_file():raise ProviderFailure('guard')
        handler.requests+=1
        handler.stage='chamada ao provedor iniciada'
        sending=True
        if fault and not recovered:
         recovered=True
         if probe:fault_at=now
         push('~','OpenCode repetiu a chamada · aguardando resposta')
        elif not fault:push('~','OpenCode iniciou a chamada ao provedor')
        continue
       if 'configuration is invalid' in line.lower():raise ProviderFailure('setup')
       # Registros de diagnóstico não são o resultado final.
       if not re.search(r'stream error|modelnotfound|AI_APICallError|AI_RetryError|retrying|providerapi|ERROR |fetch failed|ETIMEDOUT|ENOTFOUND|ECONN|EAI_AGAIN|certificate|statusCode',line,re.I):continue
       detail=line.split('error.error=',1)[-1]
       cause=classify(detail)
       if cause=='provider' and not re.search('stream error|AI_APICallError|modelnotfound',line,re.I):continue
       if cause=='provider' and 'modelnotfound' in line.lower():cause='missing'
       if cause in ('free_limit','auth','credit','missing','context','request'):raise ProviderFailure(cause)
       if cause=='rate':
        handler.warning=cause
        handler.recovered=True
        print('Firma',trace,args[2],'aviso provisório',cause,flush=True)
       if cause=='provider' and not fault:
        if 'AI_APICallError' in line:cause='api'
        elif 'stream error' in line:cause='stream'
       if fault is None or cause!='provider':
        fault=cause
        status_match=re.search(r'(?:HTTP(?:/\d(?:\.\d)?)?|status(?:code)?)["\s:=]+([45]\d\d)\b',detail,re.I)
        if status_match:fault_status=status_match[1]
       if fault_at is None:
        fault_at=now
        push('~','Provedor retornou erro · verificando nova tentativa')
       if 'stream error' in line:
        failure_count+=1
        if failure_count==2:push('~','OpenCode ainda sem resposta final')
        if probe and failure_count==3:fault_at=now
       continue
      try:e=json.loads(line)
      except ValueError:continue
      if not isinstance(e,dict):continue
      sending=True;kind=e.get('type');part=e.get('part') or {}
      if kind!='error' and not guard.is_file():raise ProviderFailure('guard')
      if kind in ('step_start','reasoning','tool_use','text'):
       last=now
       handler.started=True
       handler.stage={'step_start':'etapa iniciada','reasoning':'processamento do modelo','tool_use':'pedido de ferramenta','text':'texto do modelo'}[kind]
       if kind=='reasoning' and part.get('text'):
        fault_at=fault=fault_status=None;failure_count=0
       if kind=='step_start' and fault_at is None:push('~','Etapa iniciada · aguardando texto')
      if kind=='error':
       error=e.get('error') or {}
       info=error.get('data') if isinstance(error,dict) else {}
       if not isinstance(info,dict):info={}
       msg=str(info.get('message',''))+' '+str(error.get('name','') if isinstance(error,dict) else error)
       body=info.get('responseBody')
       if isinstance(body,str):
        try:body=json.loads(body)
        except ValueError:body=None
       if isinstance(body,dict) and isinstance(body.get('error'),dict):
        msg+=' '+str(body['error'].get('message',''))[:500]
       if isinstance(error,dict):msg+=' '+str(error.get('message',''))
       status=info.get('statusCode') or info.get('status') or (error.get('statusCode') if isinstance(error,dict) else None)
       reason=classify(msg,status)
       print('Erro do OpenCode',args[2],reason,status if isinstance(status,int) else '',flush=True)
       raise ProviderFailure(reason if reason!='provider' else pending_failure(fault),status)
      if kind=='text' and part.get('text') and not part.get('synthetic'):
       if part.get('id') and part['id'] in seen:continue
       if part.get('id'):seen.add(part['id'])
       handler.received+=len(part['text'])
       parts.append(part['text']);last=now;fault_at=fault=fault_status=None;failure_count=0
       if not progress:push('+',json.dumps(part['text']))
      if kind=='step_finish':
       why=part.get('reason')
       handler.finishReason=why if why in ('stop','error','length','content-filter','content_filter','tool-calls') else 'outro'
       stats=part.get('tokens') or {}
       if isinstance(stats,dict):
        if type(stats.get('output')) is int:handler.outTokens=stats['output']
        if type(stats.get('reasoning')) is int:handler.reasonTokens=stats['reasoning']
       if why=='error':raise ProviderFailure(pending_failure(fault or 'step_error'))
       if why=='length':limited=True
       if why in ('content-filter','content_filter'):raise ProviderFailure('filtered')
       if part.get('reason')=='stop' and parts:complete=True;stop_at=now
     stream.seek(offset)
     chunks=[]
     for raw in stream:
      if not raw.endswith(b'\n'):break
      offset+=len(raw)
      try:value=json.loads(raw)
      except ValueError:continue
      if isinstance(value,dict) and value.get('listening'):handler.listening=True
      if isinstance(value,dict) and value.get('failure') and not complete:
       raise ProviderFailure(classify(str(value.get('hint','')),value.get('status')),value.get('status'))
      if isinstance(value,dict) and value.get('priceBlocked'):raise ProviderFailure('paid')
      if isinstance(value,dict) and value.get('blocked'):raise ProviderFailure('blocked')
      if isinstance(value,str) and value:chunks.append(value)
      elif isinstance(value,dict) and value.get('retry'):
       if complete or limited:continue
       if fault_at is None:
        fault_at=now
        push('~','OpenCode tentando recuperar a conexão')
       cause=classify(str(value.get('hint','')),value.get('status'))
       if cause in ('free_limit','auth','credit','missing','context','request'):raise ProviderFailure(cause)
       if cause=='rate':
        handler.warning=cause
        handler.recovered=True
        print('Firma',trace,args[2],'aviso provisório',cause,flush=True)
       if not fault or cause!='provider':
        fault=cause
        if value.get('status'):fault_status=value['status']
      elif isinstance(value,dict) and value.get('activity'):
       handler.signals+=1;handler.started=True
       handler.stage={'text':'texto em geração','reasoning':'processamento do modelo'}.get(value['activity'],'atividade de geração')
       last=now;fault_at=fault=fault_status=None;failure_count=0
     if chunks:
      handler.signals+=1;handler.started=True
      handler.stage='trecho recebido'
      last=now;fault_at=fault=fault_status=None;failure_count=0
      if not parts or progress:push('+',json.dumps(''.join(chunks)))
      progress=True
     if complete:
      if ended==2 or now-stop_at>1:break
      continue
     if limited:
      if parts:handler.partial30='\n'.join(parts)
      raise ProviderFailure('length')
     if ended==2 and proc.poll() is not None:break
     # Eventos de retry e step_start não comprovam recuperação. Geração real
     # cancela a contagem acima. Sair pelo finally encerra o CLI e libera a fila.
     if not probe and fault_at is not None and now-fault_at>=PROVIDER_RECOVERY_SECONDS:
      handler.stage='recuperação sem progresso por '+str(PROVIDER_RECOVERY_SECONDS)+' s'
      handler.warning=fault or 'provider'
      if parts:handler.partial30='\n'.join(parts)
      print('Firma',trace,handler.stage,handler.warning,fault_status or '',flush=True)
      raise ProviderFailure(pending_failure(fault),fault_status)
     if not probe and now-last>=TASK_IDLE_SECONDS:raise ProviderFailure('task_idle')
     if probe and fault_at is not None:
      # Preserve a tentativa interna do CLI. Novos avisos não reiniciam o relógio indefinidamente.
      grace=10 if failure_count>=3 else 30 if recovered else 18
      if fault in ('auth','credit','missing','context','request'):grace=2
      if now-fault_at>=grace:raise ProviderFailure(pending_failure(fault))

     if probe and now-origin>=90:raise ProviderFailure(pending_failure(fault or 'probe'))
     if now-beat>=3:
      beat=now
      if not probe and fault_at is not None:
       left=max(1,PROVIDER_RECOVERY_SECONDS-int(now-fault_at))
       cause_label=('HTTP '+str(fault_status)) if fault_status else {
        'busy':'Provedor ocupado','rate':'Limite temporário','network':'Falha de rede',
        'provider_timeout':'Conexão expirada','stream':'Fluxo interrompido','api':'Erro de API'
       }.get(fault,'Erro do provedor')
       notice=cause_label+' · recuperação por mais '+str(left)+' s'
      elif fault:notice='Verificando recuperação do provedor…'
      elif handler.started:
       wait=int(now-last)
       notice=handler.stage.capitalize()+(' · sem progresso há '+str(wait)+' s' if wait>=4 else ' · em andamento')
      else:notice=('Aguardando o provedor há ' if sending else 'Iniciando o OpenCode há ')+str(int(now-last))+' s'
      push('~',notice)
   if not complete:
    if fault:raise ProviderFailure(pending_failure(fault),fault_status)
    handler.exitCode=proc.poll()
    if handler.exitCode:raise ProviderFailure('cli_exit')
   if not guard.is_file():raise ProviderFailure('guard')
   answer='\n'.join(parts)
   if not answer.strip():raise ProviderFailure(pending_failure(fault or 'empty'))
   print('Firma',trace,args[2],'resposta recebida',flush=True)
   return answer
  finally:
   if handler.exitCode is None:handler.exitCode=proc.poll()
   terminate_group(proc)
   proc.stdout.close();proc.stderr.close()
   print('Firma',trace,'· último sinal',handler.stage,'· monitor',handler.listening,'· sinais',handler.signals,flush=True)
   print('Processo encerrado',args[2],round(time.monotonic()-started,1),'s',flush=True)
print('Consultando seus modelos locais…',flush=True)
import threading
models=[qwen_id] if local_config else []
ready=threading.Event()
confirmed=threading.Event()
lock=threading.Lock()
# Lista permitida por nome E preço declarado no catálogo efetivo do OpenCode.
def free_id(name):
 return isinstance(name,str) and bool(re.fullmatch(r'opencode/[a-zA-Z0-9_.-]+-free|openrouter/[a-zA-Z0-9_.~-]+/[a-zA-Z0-9_.~-]+:free|openrouter/openrouter/free',name))
def zero_cost(v):
 if isinstance(v,dict):return all(zero_cost(x) for x in v.values())
 if isinstance(v,list):return all(zero_cost(x) for x in v)
 return type(v) in (int,float) and v==0

def free_catalog(raw):
 if isinstance(raw,bytes):raw=raw.decode(errors='replace')
 text=re.sub(r'\x1b\[[0-9;?]*[a-zA-Z]','',raw or '')
 result=[];decoder=json.JSONDecoder()
 for m in re.finditer(r'(?m)^([\w.~-]+/[\w.:+~@/-]+)[ \t]*\r?\n\s*(?=\{)',text):
  name=m[1]
  if not free_id(name):continue
  try:info,_=decoder.raw_decode(text,m.end())
  except ValueError:continue
  provider,ident=name.split('/',1)
  if not isinstance(info,dict) or info.get('id')!=ident or info.get('providerID',provider)!=provider:continue
  api=info.get('api') or {}
  if not isinstance(api,dict) or api.get('id',ident)!=ident:continue
  if api.get('url') and not re.fullmatch(r'https://'+(r'opencode\.ai' if provider=='opencode' else r'openrouter\.ai')+r'(?:/[^\s]*)?',str(api['url'])):continue
  cost=info.get('cost')
  if not isinstance(cost,dict) or not {'input','output'}<=cost.keys() or not zero_cost(cost):continue
  output=(info.get('modalities') or {}).get('output') or {}
  if isinstance(output,dict) and (output.get('image') or output.get('text') is False):continue
  result.append(name)
 return sorted(set(result))
catalog_checked=0
def remote_allowed(name):
 return free_id(name) and name in models and catalog_checked and time.monotonic()-catalog_checked<1800
def read_models(refresh=False):
 global catalog_checked
 with turn():return renew_catalog(refresh)
catalog_view=({},'Consultando o OpenCode…')
variants32={}
flag32=None
def lightweight_model_variant(model):
 global flag32
 mode=variants32.get(model)
 if not mode:return ''
 if flag32 is None:
  try:
   result=cli_info(['run','--help'],6)
   flag32=result.returncode==0 and bool(re.search(rb'(?<![a-zA-Z-])--variant(?:[ =,\r\n]|$)',result.stdout+result.stderr))
  except (OSError,subprocess.TimeoutExpired):flag32=False
 return mode if flag32 else ''

def inspect_catalog(raw):
 if isinstance(raw,bytes):raw=raw.decode(errors='replace')
 text=re.sub(r'\x1b\[[0-9;?]*[ -/]*[@-~]','',raw or '').replace('\r','\n')
 decoder=json.JSONDecoder()
 rows={};valid=[];available32={}
 for m in re.finditer(r'(?m)^[ \t]*([a-zA-Z0-9_.~-]+/[a-zA-Z0-9_.:+~@/-]+)[ \t]*(?=\n|\{|$)',text):
  name=m[1]
  if name.startswith(('ollama-local/','firma-local/')):continue
  rows.setdefault(name,'unknown')
  pos=m.end()
  while pos<len(text) and text[pos].isspace():pos+=1
  if text[pos:pos+1]!='{':continue
  try:info,_=decoder.raw_decode(text,pos)
  except ValueError:continue
  if not isinstance(info,dict):continue
  cost=info.get('cost')
  if not isinstance(cost,dict):continue
  def positive(x):
   if isinstance(x,dict):return any(map(positive,x.values()))
   if isinstance(x,list):return any(map(positive,x))
   return type(x) in (int,float) and x>0
  if positive(cost):rows[name]='paid'
  if not isinstance(info.get('modalities',{}),dict):continue
  variants=info.get('variants') or {}
  if isinstance(variants,list):
   variants={v.get('id'):v for v in variants if isinstance(v,dict) and isinstance(v.get('id'),str)}
  if isinstance(variants,dict):
   for key in ('low','minimal'):
    if isinstance(variants.get(key),dict) and not variants[key].get('disabled'):
     available32[name]=key;break
  valid.append(name+'\n'+json.dumps(info))
 for name in free_catalog('\n'.join(valid)):
  if rows[name]!='paid':rows[name]='free'
 variants32.clear()
 variants32.update({k:v for k,v in available32.items() if rows.get(k)=='free'})
 return rows
catalog_busy=threading.Event()
catalog_refresh_lock = threading.Lock()
# A lista salva contém só identificadores. Preços nunca são autorizados pelo cache.
cache29=Path.home()/'.cache'/'firma'/'modelos.txt'
def parse_model_names(raw):
 if isinstance(raw,bytes):raw=raw.decode('utf-8-sig','replace')
 result={}
 for line in raw.splitlines():
  v=re.sub(r'\x1b\[[0-9;?]*[ -/]*[@-~]','',line).strip()
  if re.fullmatch(r'[a-zA-Z0-9_.~-]+/[-a-zA-Z0-9_.:+~@/()[\],=%$!]+',v) and not v.startswith(('ollama-local/','firma-local/')):
   result[v]='unknown'
 return result

def read_cached_model_names():
 try:return parse_model_names(cache29.read_bytes())
 except OSError:return {}

def save_model_names_cache(rows):
 if not rows:return
 name=None
 try:
  cache29.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
  with tempfile.NamedTemporaryFile(mode='w',dir=cache29.parent,delete=False) as f:
   name=f.name
   f.write('\n'.join(rows)+'\n')
  os.replace(name,cache29)
 except OSError:
  if name:
   try:os.unlink(name)
   except OSError:pass

def read_catalog_command(args,seconds):
 # Mesmo stdin e stderr do terminal, stdout em pipe como em "opencode models | wc -l".
 # O término do processo principal basta, mesmo se um filho herdar o pipe.
 proc=spawn([exe,*args],cwd=str(Path.home()),env=dict(os.environ,PWD=str(Path.home())),
            stdin=None if sys.stdin.isatty() else subprocess.DEVNULL,
            stdout=subprocess.PIPE,stderr=None,bufsize=0)
 data=bytearray()
 try:
  fd=proc.stdout.fileno();os.set_blocking(fd,False)
  poll=select.poll();poll.register(fd,select.POLLIN)
  until=time.monotonic()+seconds
  while True:
   if stopping.is_set():raise BrokenPipeError()
   if time.monotonic()>until:raise subprocess.TimeoutExpired(args,seconds,output=bytes(data))
   if len(data)>64*1024*1024:raise ValueError('Lista muito grande')
   chunk=proc.stdout.read(65536)
   if chunk:
    data.extend(chunk)
    continue
   if proc.poll() is not None:
    chunk=proc.stdout.read(65536)
    if not chunk:break
    data.extend(chunk)
   elif chunk==b'':time.sleep(.04)
   else:poll.poll(100)
  return subprocess.CompletedProcess(proc.args,proc.returncode,bytes(data),b'')
 finally:
  terminate_group(proc)
  proc.stdout.close()

def publish_model_catalog(rows,note):
 global catalog_checked,catalog_view
 rows=dict(rows)
 if rows:save_model_names_cache(rows)
 else:
  rows=read_cached_model_names()
  if rows:note+=' Mostrando nomes salvos, sem autorização para uso externo.'
 active_models=sorted(k for k,v in rows.items() if v=='free')
 items=active_models+local_models()+([qwen_id] if local_config else [])
 for k in items:
  if k not in rows:rows[k]='local'
 if not active_models and not note:note='Sem gratuidade externa confirmada. Verifique o OpenCode.'
 models[:]=items
 catalog_checked=time.monotonic() if active_models else 0
 catalog_view=(rows,note)
 print('Firma 38 ·',len(rows)-sum(v=='local' for v in rows.values()),'modelos externos ·',len(active_models),'FREE ·',sum(v=='paid' for v in rows.values()),'pagos ·',sum(v=='local' for v in rows.values()),'locais.',note,flush=True)
 confirmed.set()
 return items

def query_cli_catalog(verbose):
 args=['models']+(['--verbose'] if verbose else [])
 start=time.monotonic();raw=b'';problem=''
 try:
  result=read_catalog_command(args,100 if verbose else 80)
  raw=result.stdout
  if result.returncode:problem='Código '+str(result.returncode)
 except subprocess.TimeoutExpired as exc:
  raw=exc.output or b''
  problem='Tempo esgotado'
 except (OSError,ValueError) as exc:problem=type(exc).__name__
 rows=parse_model_names(raw)
 if verbose and not problem:
  try:rows.update(inspect_catalog(raw))
  except (ValueError,AttributeError,TypeError,RecursionError):problem='Formato de preço não reconhecido'
 if not rows and not problem:problem='Nenhum nome reconhecido'
 print('Firma 38 ·',' '.join(args),'·',len(rows),'modelos ·',round(time.monotonic()-start,1),'s ·',problem or 'OK',flush=True)
 return rows,problem

def renew_catalog(refresh=False):
 global catalog_view
 with lock:
  catalog_busy.set()
  try:
   if not exe:return publish_model_catalog({},'OpenCode não encontrado no PATH do Ubuntu.')
   rows,notice=query_cli_catalog(False)
   previous=catalog_view[0]
   preview=rows or {k:'unknown' for k in previous if previous[k]!='local'} or read_cached_model_names()
   catalog_view=({**preview,**{k:'local' for k in models if k==qwen_id or k.startswith(LOCAL)}},'Conferindo preços no OpenCode…')
   details,error=query_cli_catalog(True)
   rows.update(details)
   if not rows and not read_cached_model_names():error=' · '.join(filter(None,[notice,error]))
   if error:error='Consulta de preços incompleta. '+error+'.'
   return publish_model_catalog(rows,error)
  finally:
   ready.set();catalog_busy.clear()

def import_terminal_catalog(raw):
 rows=parse_model_names(raw)
 try:rows.update(inspect_catalog(raw))
 except (ValueError,AttributeError,TypeError,RecursionError):pass
 total=len(rows)
 if not total:
  print('Firma 38 · a entrada do terminal não trouxe identificadores. Iniciando busca automática.',flush=True)
  return False
 print('Firma 38 ·',total,'modelos únicos recebidos diretamente do Ubuntu.',flush=True)
 note='Catálogo do terminal · '+str(total)+' modelos externos.'
 if not any(v=='free' for v in rows.values()):note+=' Nenhum preço zero confirmado. Atualize a lista.'
 publish_model_catalog(rows,note)
 ready.set()
 return True

secret=secrets.token_hex(32)
initial=b'__LOCAL_LIST__'
def load_page():
    """Assemble the editable UI as a single page, preserving classic script scope."""
    folder = Path(__file__).resolve().parent / "web"
    template = (folder / "index.html").read_bytes()
    css = (folder / "office.css").read_bytes()
    scripts = b"".join(
        (folder / name).read_bytes()
        for name in ("office.js", "skills-chat.js", "meetings-photos.js", "models-execution.js",
        "delivery-workspace.js", "management.js", "project-stages.js")
    )
    return template.replace(b"__FIRMA_CSS__\n", css, 1).replace(b"__FIRMA_JS__\n", scripts, 1)


page = load_page()
cli_version=''
def detect_version():
 global cli_version
 if not exe:return
 try:
  with turn():value=cli_info(['--version'],8).stdout.decode(errors='replace')
  hit=re.search(r'\b\d+\.\d+\.\d+\b',value)
  if hit:cli_version=hit[0]
 except Exception:pass
def startup():
 try:
  if not confirmed.is_set():read_models()
  detect_version()
 except BrokenPipeError:pass
 finally:ready.set()


def network_check():
 import socket,ssl
 server='opencode.ai'
 step='DNS'
 try:
  addresses=socket.getaddrinfo(server,443,type=socket.SOCK_STREAM)
  step='TCP 443'
  with socket.create_connection((server,443),timeout=5) as raw:
   family='IPv6' if raw.family==socket.AF_INET6 else 'IPv4'
   step='TLS'
   with ssl.create_default_context().wrap_socket(raw,server_hostname=server) as conn:
    step='HTTP'
    conn.sendall(b'HEAD /inference/openai/v1/chat/completions HTTP/1.1\r\nHost: opencode.ai\r\nConnection: close\r\n\r\n')
    resp=http.client.HTTPResponse(conn)
    resp.begin()
    return f'opencode.ai · DNS, TCP e TLS OK ({family}) · HEAD HTTP {resp.status} · rede direta respondeu, acesso ao modelo não testado'
 except (OSError,http.client.HTTPException) as e:
  return f'opencode.ai · falha em {step} na conexão direta · {type(e).__name__}'
def network_report():
 result=[]
 t=threading.Thread(target=lambda:result.append(network_check()),daemon=True)
 t.start();t.join(12)
 return result[0] if result else 'Rede direta · sem conclusão em 12 s'

# Ações locais iniciadas pela pessoa que usa a interface. Os agentes não recebem essas ferramentas.
import io,zipfile,urllib.parse as url
class SkillError(Exception):pass

def public_api(domain,path,verb='GET',data=None,headers=None,limit=3500000):
 if domain not in ('api.github.com','raw.githubusercontent.com','codeload.github.com','registry.npmjs.org'):raise SkillError('Destino bloqueado.')
 con=http.client.HTTPSConnection(domain,timeout=17)
 try:
  con.request(verb,path,body=data,headers={'User-Agent':'Firma-Local/35',**(headers or {})})
  resp=con.getresponse()
  if not 200<=resp.status<300:
   why={401:'Confira a autorização.',403:'Confira as permissões ou o limite de acesso.',404:'Recurso não encontrado.',429:'Limite temporário. Aguarde para tentar de novo.'}.get(resp.status,'Operação recusada.')
   raise SkillError(f'{domain} · HTTP {resp.status}. {why}')
  raw=resp.read(limit+1)
  if len(raw)>limit:raise SkillError('O conteúdo excede o limite de leitura.')
  return raw
 finally:con.close()

def decode_lesson(raw):
 if len(raw)>180000 or b'\0' in raw:raise SkillError('Use um texto UTF-8 com até 180 KB.')
 try:t=raw.decode('utf-8-sig')
 except UnicodeError:raise SkillError('O arquivo precisa estar em UTF-8.')
 if not t.strip():raise SkillError('O arquivo está vazio.')
 return t

def inspect_lessons(name,raw,match=None,origin=None):
 if name.lower().endswith(('.txt','.md')):return [{'path':name,'text':decode_lesson(raw)}]
 if not name.lower().endswith('.zip'):raise SkillError('Use .md, .txt ou .zip.')
 with zipfile.ZipFile(io.BytesIO(raw)) as z:
  rows=[];size=0
  if len(z.infolist())>12000:raise SkillError('ZIP com muitos itens.')
  for f in z.infolist():
   if f.is_dir() or f.filename.split('/')[-1].lower()!='skill.md':continue
   if '..' in f.filename.split('/') or f.filename.startswith('/') or f.flag_bits&1 or (f.external_attr>>16)&0o170000==0o120000:continue
   path=f.filename.partition('/')[2] if match else f.filename
   if match and not match(path):continue
   size+=f.file_size
   if size>4000000 or f.file_size>180000:raise SkillError('Escolha um ZIP menor ou importe um SKILL.md isolado.')
   with z.open(f) as src:rows.append({'path':path,'origin':origin or name,'text':decode_lesson(src.read(180001))})
  if not rows:raise SkillError('Nenhum SKILL.md legível no ZIP.')
  return rows

# Fontes de aula. Ler apenas documentação, sem executar npm, Git ou scripts externos.
def skill_spec(raw):
 import shlex
 s=str(raw).replace('\xa0',' ').strip()
 if not s or len(s)>1200:raise SkillError('Digite um nome, link ou comando com uma única origem.')
 if any(ord(c)<32 for c in s) or any(x in s for x in (';','|','&','\x60','$(', '>', '<')):
  raise SkillError('Use uma única origem, sem comandos encadeados ou redirecionamentos.')
 spec=s;slug='';branch='';npm=False
 if re.match(r'^(npm|npx|pnpm|yarn|bun|git|skills)\s',s):
  try:args=shlex.split(s)
  except ValueError:raise SkillError('Confira as aspas do comando.')
  if args[0] in ('npm','yarn','bun','pnpm') and args[1:2] in (['install'],['i'],['add']):
   npm=True;args=[x for x in args[2:] if x not in ('-g','--global','--save','-D','--save-dev','-S','--save-exact')]
  elif args[:2]==['git','clone']:
   args=args[2:]
   if args[:1] in (['-b'],['--branch']) and len(args)>=3:branch=args[1];args=args[2:]
  else:
   if args[0]=='npx':args=args[1:]
   if len(args)<3 or args[0] not in ('skills','skills@latest') or args[1]!='add':
    raise SkillError('Use npm install, git clone ou npx skills add com uma única origem.')
   args=[x for x in args[2:] if x not in ('-y','-g','--yes','--global')]
   if len(args)==3 and args[1] in ('--skill','-s'):slug=args[2];args=args[:1]
   if len(args)==1 and re.fullmatch(r'[\w.-]+/[\w.-]+@[\w.-]+',args[0]):
    args[0],slug=args[0].rsplit('@',1)
  if len(args)!=1:raise SkillError('Cole um pacote por vez. Para selecionar uma skill use --skill nome.')
  spec=args[0]
 if spec.startswith('npm:'):npm=True;spec=spec[4:]
 spec=re.sub(r'^(?:@[\w.-]+/)?[\w.-]+@(?=(?:git\+)?https://|github:)','',spec)
 if spec.startswith('git+https://'):spec=spec[4:]
 if spec.startswith('github:'):spec=spec[7:]
 if spec.startswith('git@github.com:'):spec='https://github.com/'+spec[15:]
 if re.match(r'^(?:www\.)?(?:github\.com|skills\.sh|raw\.githubusercontent\.com)/',spec,re.I):spec='https://'+spec
 if re.fullmatch(r'[\w.-]+/[\w.-]+(?:#[\w./-]+)?',spec,re.ASCII):spec='https://github.com/'+spec
 if not spec.startswith('https://'):
  if npm or spec.startswith('@') or re.fullmatch(r'[a-z0-9][a-z0-9_.-]*@[\w.-]+',spec):
   m=re.fullmatch(r'((?:@[a-z0-9_.-]+/)?[a-z0-9][a-z0-9_.-]*)(?:@([\w.-]+))?',spec,re.ASCII)
   if not m or '..' in spec:raise SkillError('Use um nome npm, uma versão exata ou um link do GitHub.')
   return dict(pkg=m[1],version=m[2] or 'latest')
  if '://' in spec or '#' in spec or '/' in spec or spec!=s or len(spec)>120:
   raise SkillError('Confira o endereço. Use um repositório público do GitHub, skills.sh ou um pacote npm.')
  return dict(search=spec)
 u=url.urlsplit(spec)
 if u.netloc.lower() not in ('github.com','www.github.com','raw.githubusercontent.com','skills.sh','www.skills.sh'):raise SkillError('Use um link do GitHub ou skills.sh.')
 path=[url.unquote(x) for x in u.path.strip('/').split('/')]
 if len(path)<2 or any(not x or x in ('.','..') or '\\' in x or any(ord(c)<32 for c in x) for x in path):raise SkillError('Confira o caminho do repositório.')
 repo='/'.join(path[:2]).removesuffix('.git')
 if not re.fullmatch(r'[\w.-]+/[\w.-]+',repo,re.ASCII) or '..' in repo:raise SkillError('Repositório inválido.')
 ref=branch or url.unquote(u.fragment) or 'HEAD';folder='';file=''
 if u.netloc.lower().endswith('skills.sh'):slug=path[2] if len(path)>2 else slug
 elif u.netloc.lower()=='raw.githubusercontent.com' and len(path)>=4:ref=path[2];file='/'.join(path[3:])
 elif len(path)>2:
  if path[2] in ('tree','blob','raw') and len(path)>=4:
   ref=path[3]
   if path[2]=='tree':folder='/'.join(path[4:])
   else:file='/'.join(path[4:])
  elif path[2:4]==['releases','tag'] and len(path)>=5:ref='/'.join(path[4:])
  elif path[2]=='archive' and path[-1].endswith('.zip'):ref='/'.join(path[3:])[:-4]
  else:raise SkillError('Use o link do repositório, da pasta ou do arquivo SKILL.md.')
 if not re.fullmatch(r'[\w.-][\w./-]{0,180}',ref) or '..' in ref or '//' in ref:raise SkillError('Tag ou ramo inválido. Exemplo: #v6.4.1')
 if any(x in ('.','..') for x in (folder+'/'+file).split('/')):raise SkillError('Caminho inválido.')
 return dict(repo=repo,ref=ref,folder=folder,file=file,slug=slug)

def npm_lessons(pkg,version):
 import gzip,tarfile,hashlib
 domain='registry.npmjs.org'
 meta=json.loads(public_api(domain,'/'+url.quote(pkg,safe='@')+'/'+url.quote(version,safe=''),limit=2000000))
 dist=meta.get('dist',{});u=url.urlsplit(dist.get('tarball',''))
 if meta.get('name')!=pkg or u.scheme!='https' or u.netloc!=domain or not u.path.startswith('/') or '..' in u.path or not u.path.endswith('.tgz'):
  raise SkillError('O npm não retornou um pacote público válido.')
 blob=public_api(domain,u.path,limit=12000000)
 if dist.get('integrity'):
  valid=False
  for token in dist['integrity'].split():
   alg,_,digest=token.partition('-')
   if alg in ('sha256','sha384','sha512') and base64.b64encode(hashlib.new(alg,blob).digest()).decode()==digest:valid=True
  if not valid:raise SkillError('O pacote recebido não corresponde ao publicado no npm.')
 rows=[];total=0
 try:
  with gzip.GzipFile(fileobj=io.BytesIO(blob)) as compressed:raw=compressed.read(32000001)
  if len(raw)>32000000:raise SkillError('Pacote muito grande. Use o link direto do SKILL.md.')
  with tarfile.open(fileobj=io.BytesIO(raw),mode='r:') as archive:
   for index,m in enumerate(archive):
    if index>=10000:raise SkillError('Muitos arquivos no pacote. Use o link da pasta.')
    if not m.isfile() or m.name.startswith('/') or '..' in m.name.split('/') or m.name.split('/')[-1].lower()!='skill.md':continue
    if m.size>180000:continue
    total+=m.size
    if total>4000000:raise SkillError('Pacote grande demais. Abra uma pasta do GitHub.')
    rows.append(dict(path=m.name,text=decode_lesson(archive.extractfile(m).read(180001)),origin='npm · '+pkg+'@'+meta['version']))
 except (tarfile.TarError,EOFError,gzip.BadGzipFile):raise SkillError('O arquivo npm não pôde ser lido.')
 if not rows:raise SkillError('Esse pacote npm não contém SKILL.md. Cole o endereço do repositório ou importe o texto.')
 return rows

class CatalogError(SkillError):
 def __init__(self,message,archive):
  super().__init__(message)
  self.archive=archive

def github(d):
 def api(path):
  return json.loads(public_api('api.github.com',path,limit=10000000))
 spec=skill_spec(d.get('input') or d.get('link') or d.get('repo') or d.get('q') or '')
 if 'pkg' in spec:return npm_lessons(**spec)
 if 'search' in spec:
  term=spec['search']
  def search(q):
   return api('/search/repositories?per_page=24&q='+url.quote(q,safe='')).get('items',[])
  items=search(term+' skills in:name,description,readme archived:false')
  if not items:items=search(term+' in:name,description archived:false')
  items.sort(key=lambda x:(x['name'].casefold()!=term.casefold(),term.casefold() not in x['name'].casefold()))
  return [dict(repo=x['full_name'],stars=x.get('stargazers_count',0),desc=(x.get('description') or '')[:200]) for x in items]
 repo,ref,folder,file,slug=(spec[k] for k in ('repo','ref','folder','file','slug'))
 origin=repo+('#'+ref if ref!='HEAD' else '')
 if file:
  if not file.lower().endswith(('.md','.txt')):raise SkillError('Selecione um arquivo Markdown ou TXT.')
  path='/'+repo+'/'+url.quote(ref)+'/'+url.quote(file)
  return [dict(path=file,text=decode_lesson(public_api('raw.githubusercontent.com',path,limit=180000)),origin=origin)]
 def match(path):
  return (path.split('/')[-1].lower()=='skill.md' and (not folder or path.startswith(folder+'/'))
    and (not slug or path.lower().split('/')[-2:-1]==[slug.lower()]) and '..' not in path.split('/'))
 try:
  result=api('/repos/'+repo+'/git/trees/'+url.quote(ref,safe='')+'?recursive=1')
 except (SkillError,OSError,http.client.HTTPException) as err:
  # Mesmo repositório e mesma versão caso a API pública esteja limitada.
  try:
   raw=public_api('codeload.github.com','/'+repo+'/zip/'+url.quote(ref),limit=12000000)
   return inspect_lessons('download.zip',raw,match,origin)
  except (OSError,SkillError,zipfile.BadZipFile,http.client.HTTPException):
   if '404' in str(err):raise SkillError('Confira o repositório público e a versão de '+origin+'. Não trocamos a versão solicitada.')
   why=str(err) if isinstance(err,SkillError) else 'Não consegui acessar '+origin+' pelo Ubuntu.'
   raise CatalogError(why+' Baixe o ZIP e use Importar arquivos. Selecione as skills desejadas na lista.', 'https://codeload.github.com/'+repo+'/zip/'+url.quote(ref))
 rows=[]
 for item in result.get('tree',[]):
  path=item.get('path','')
  if item.get('type')!='blob' or item.get('mode')=='120000' or not match(path):continue
  rows.append(dict(path=path,origin=origin,link='https://github.com/'+repo+'/blob/'+url.quote(ref,safe='')+'/'+url.quote(path)))
 if result.get('truncated'):raise SkillError('A lista do GitHub veio incompleta. Importe um ZIP ou cole o endereço do arquivo.')
 if not rows:raise SkillError('Nenhum SKILL.md em '+origin+'. Confira a pasta ou escolha outro repositório.')
 return rows

# Laboratório. Nenhum comando vem da interface. Arquivos só existem na execução.
import sqlite3
lab_lock=threading.Lock()
import shlex
lab_tools={
 'py':('Python','python3','python3'),'node':('Node.js','node','nodejs'),
 'ts':('TypeScript','tsc node','node-typescript nodejs'),
 'java':('Java','javac java','default-jdk-headless'),
 'c':('C','gcc','build-essential'),'cpp':('C++','g++','build-essential'),
 'cs':('C#','mcs mono','mono-mcs mono-runtime'),
 'php':('PHP','php','php-cli')
}
lab_path='/usr/bin:/bin:/usr/local/bin'
lab_java='-Xmx160m -Xss512k -XX:+UseSerialGC -XX:ActiveProcessorCount=2 -XX:CompressedClassSpaceSize=64m -XX:ReservedCodeCacheSize=48m'
lab_image='firma-lab:24'
lab_packages=sorted({p for _,_,pkgs in lab_tools.values() for p in pkgs.split()})
def lab_argv(lang,name):
 stem=name.rsplit('.',1)[0]
 if lang in ('c','cpp'):
  return [[lab_tools[lang][1],'-x','c++' if lang=='cpp' else 'c',name,'-o','/tmp/app']+({'cpp':['-std=c++17'],'c':['-lm']}[lang]),['/tmp/app']]
 if lang=='ts':return [['tsc','--skipLibCheck','--target','ES2020','--module','commonjs','--outDir','/tmp',name],['node','/tmp/'+stem+'.js']]
 if lang=='cs':return [['mcs','-out:/tmp/app.exe',name],['mono','/tmp/app.exe']]
 if lang=='java':return [['javac',*['-J'+v for v in lab_java.split()],'-encoding','UTF-8','-d','/tmp',name],['java',*lab_java.split(),'-cp','/tmp',stem]]
 return [[lab_tools[lang][1],name]]
def lab_box(folder):
 cmd=['/usr/bin/bwrap','--unshare-user','--unshare-net','--unshare-pid','--unshare-ipc','--unshare-uts','--die-with-parent','--new-session','--cap-drop','ALL','--clearenv','--setenv','PATH',lab_path,'--setenv','HOME','/tmp','--setenv','LANG','C.UTF-8','--setenv','PYTHONPATH','/project']
 for p in ('/usr','/lib','/lib64','/bin','/etc/alternatives','/etc/ld.so.cache','/etc/mono'):
  if os.path.exists(p):cmd+=['--ro-bind',p,p]
 for p in Path('/etc').glob('java-*-openjdk'):cmd+=['--ro-bind',str(p),str(p)]
 return cmd+['--proc','/proc','--dev','/dev','--size','134217728','--tmpfs','/tmp','--ro-bind',folder,'/project','--chdir','/project','--','/usr/bin/prlimit','--as=2147483648','--cpu=30','--nproc=256','--nofile=256','--fsize=16777216','--core=0','--']
def docker_cli():
 exe=shutil.which('docker',path=lab_path)
 return [exe,'--host','unix:///var/run/docker.sock'] if exe and os.path.exists('/var/run/docker.sock') else []
def docker_has_image():
 cli=docker_cli()
 if not cli:return False
 try:return subprocess.run(cli+['image','inspect',lab_image],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=5).returncode==0
 except (OSError,subprocess.TimeoutExpired):return False
def lab_container(folder,label):
 return docker_cli()+['run','--rm','-i','--pull=never','--name',label,'--network=none','--read-only','--user','65534:65534','--cap-drop=ALL','--security-opt=no-new-privileges','--memory=512m','--cpus=1','--pids-limit=80','--tmpfs','/tmp:rw,exec,nosuid,nodev,size=128m,mode=1777','--mount','type=bind,src='+folder+',dst=/project,readonly','--workdir','/project','-e','HOME=/tmp','-e','LANG=C.UTF-8','--entrypoint','/bin/sh',lab_image,'-c']
def lab_clean(label):
 if label and docker_cli():
  try:subprocess.run(docker_cli()+['rm','-f',label],timeout=5,capture_output=True)
  except (OSError,subprocess.TimeoutExpired):pass
def lab_script(cmds):
 return ' && '.join(shlex.join(x)+(' </dev/null' if i<len(cmds)-1 else '') for i,x in enumerate(cmds))
def lab_probe(engine):
 with tempfile.TemporaryDirectory() as folder:
  label=''
  try:
   # Observe os executáveis dentro do mesmo ambiente em que o programa roda.
   test='set -e; test -r /project/test.txt; echo ok; '+('; '.join('if '+(' && '.join('command -v '+x+' >/dev/null' for x in tools.split()))+'; then echo '+k+'; fi' for k,(_,tools,_) in lab_tools.items()))
   Path(folder,'test.txt').write_text('ok')
   if engine=='docker':
    os.chmod(folder,0o755);os.chmod(Path(folder,'test.txt'),0o644)
    label='firma-check-'+secrets.token_hex(8)
    cmd=lab_container(folder,label)+[test]
   else:cmd=lab_box(folder)+['/bin/sh','-c',test]
   t=subprocess.run(cmd,capture_output=True,timeout=10)
   result=t.stdout.decode(errors='replace').splitlines()
   if t.returncode or 'ok' not in result:return set(),t.stderr.decode(errors='replace').strip()[:220] or 'O ambiente não conseguiu abrir a pasta de testes.'
   return set(result)&set(lab_tools),''
  except subprocess.TimeoutExpired:
   lab_clean(label);return set(),'O ambiente não respondeu ao diagnóstico.'
  except OSError as e:return set(),str(e)[:150]
def lab_catalog():
 missing=not all(os.path.isfile(p) for p in ('/usr/bin/prlimit','/usr/bin/bwrap'))
 native,err=(set(),'Falta Bubblewrap ou util-linux.') if missing else lab_probe('ubuntu')
 other=set()
 if len(native)<len(lab_tools) and docker_has_image():
  other,dockererr=lab_probe('docker')
  if dockererr:err=(err+' Docker: '+dockererr).strip()
 rows={}
 for k,(title,tools,pkgs) in lab_tools.items():
  engine='ubuntu' if k in native else 'docker' if k in other else ''
  msg='' if engine else (err or 'Falta '+title+' no ambiente isolado.')
  rows[k]=dict(title=title,engine=engine,why=msg,packages=pkgs)
 return rows
def prepare_lab():
 print('Firma · Verificando as linguagens do laboratório…',flush=True)
 if sys.platform!='linux':return print('Abra a Firma pelo Ubuntu no WSL.')
 docker=docker_cli()
 if not all(v['engine'] for v in lab_catalog().values()):
  def install(pkgs):
   if not pkgs:return True
   if not shutil.which('apt-get'):return False
   base=[] if os.geteuid()==0 else ['sudo']
   if base and not shutil.which('sudo'):return False
   print('Pacotes do Ubuntu:',*pkgs,flush=True)
   return subprocess.call(base+['apt-get','update'])==0 and subprocess.call(base+['apt-get','install','--no-install-recommends',*pkgs])==0
  if not os.path.isfile('/usr/bin/bwrap') or not os.path.isfile('/usr/bin/prlimit'):install(['bubblewrap','util-linux'])
  native,err=lab_probe('ubuntu')
  if not err:
   needed=sorted({pkg for k,(_,_,packages) in lab_tools.items() if k not in native for pkg in packages.split()})
   if needed and not install(needed):
    for pk in dict.fromkeys(lab_tools[k][2] for k in lab_tools if k not in native):
     if all(subprocess.run(['apt-cache','show',p],capture_output=True).returncode==0 for p in pk.split()) and input('Tentar instalar '+pk+'? [s/N] ').strip().lower()=='s':install(pk.split())
  else:print('Isolamento do Ubuntu:',err)
  if not all(v['engine'] for v in lab_catalog().values()):
   if docker and input('Criar a imagem local firma-lab:24 no Docker? Requer internet e espaço em disco. [s/N] ').strip().lower()=='s':
    recipe='FROM ubuntu:24.04\nRUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends '+' '.join(lab_packages)+' && rm -rf /var/lib/apt/lists/*\n'
    subprocess.run(docker+['build','-t',lab_image,'-'],input=recipe.encode())
   elif err:print('Se o Bubblewrap estiver bloqueado, ative a integração Docker com este Ubuntu e repita --preparar-lab.')
 print('HTML, CSS, JavaScript e SQLite vêm com a Firma.')
 samples={
  'py':('main.py','print(42)'),'node':('main.js','console.log(42);'),
  'ts':('main.ts','const valor: number = 42; console.log(valor);'),
  'c':('main.c','#include <stdio.h>\nint main(void){puts("42");return 0;}'),
  'cpp':('main.cpp','#include <iostream>\nint main(){std::cout<<42;}'),
  'java':('Main.java','public class Main{public static void main(String[] args){System.out.println(42);}}'),
  'cs':('Main.cs','class MainClass{static void Main(){System.Console.WriteLine(42);}}'),
  'php':('main.php','<?php echo 42;')}
 for k,x in lab_catalog().items():
  if x['why']:
   print(x['title'],'·',x['why']);continue
  name,source=samples[k]
  try:
   print('Testando',x['title'],'·',x['engine'],flush=True)
   result=lab_execute(None,dict(files={name:source},entry=name,lang=k))
   print('  OK' if result['ok'] and result['out'].strip().endswith('42') else '  Falha · '+result['out'][:400])
  except Exception as e:print('  Falha ·',str(e)[:320])

def lab_files(d):
 files=d.get('files')
 if not isinstance(files,dict) or not 1<=len(files)<=60:raise ValueError('Use entre 1 e 60 arquivos.')
 for name,text in files.items():
  if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,90}',name) or not isinstance(text,str):raise ValueError('Nome de arquivo inválido. Use letras sem acentos, números, ponto, hífen e sublinhado.')
 return files
def lab_sql(source,h):
 db=sqlite3.connect(':memory:',cached_statements=0)
 try:
  db.execute('pragma temp_store=memory')
  db.execute('pragma max_page_count=4096')
  if hasattr(db,'setlimit'):
   for key,n in [('LENGTH',1000000),('COLUMN',200),('EXPR_DEPTH',60),('ATTACHED',0),('VARIABLE_NUMBER',500)]:
    db.setlimit(getattr(sqlite3,'SQLITE_LIMIT_'+key),n)
  db.set_authorizer(lambda op,*args:sqlite3.SQLITE_DENY if op in (sqlite3.SQLITE_ATTACH,sqlite3.SQLITE_DETACH,sqlite3.SQLITE_PRAGMA,sqlite3.SQLITE_CREATE_VTABLE) else sqlite3.SQLITE_OK)
  start=time.monotonic()
  def stop():
   check_client(h)
   return int(time.monotonic()-start>10)
  db.set_progress_handler(stop,5000)
  out=[];total=0;buf=''
  for chunk in re.findall(r'[^;]*;|[^;]+$',source+'\n;'):
   buf+=chunk
   if not sqlite3.complete_statement(buf):continue
   cur=db.execute(buf);buf=''
   if cur.description:
    header=' | '.join(x[0] for x in cur.description)
    total+=len(header)
    if total>60000:return {'ok':True,'out':'\n'.join(out)+'\n[saída limitada]'}
    out.append(header)
    for row in cur:
     val=' | '.join('NULL' if x is None else str(x) for x in row)
     total+=len(val)
     if total>60000 or len(out)>500:return {'ok':True,'out':'\n'.join(out)+'\n[saída limitada]'}
     out.append(val)
   if stop():raise ValueError('Consulta interrompida pelo limite de processamento.')
  if buf.strip():raise ValueError('SQL incompleto. Confira aspas e parênteses.')
  return {'ok':True,'out':'\n'.join(out)[:64000] or 'Consulta concluída.'}
 finally:db.close()
import codecs,errno
live_inputs={}
def lab_send(d):
 channel=live_inputs.get(d.get('id'))
 if channel is None:raise ValueError('A execução já terminou.')
 if d.get('eof') is True:data=b'\x04'
 else:
  line=d.get('line')
  if not isinstance(line,str) or len(line.encode())>4000 or any(ord(c)<32 and c!='\t' or ord(c)==127 for c in line):raise ValueError('Envie uma linha de até 4.000 bytes.')
  data=(line+'\n').encode()
 try:channel.put_nowait(data)
 except queue.Full:raise ValueError('Aguarde o programa ler as respostas anteriores.')
 return {'ok':True}
def lab_interact(h,argv,label,initial):
 import pty
 master,slave=pty.openpty()
 session=secrets.token_hex(20);channel=queue.Queue(maxsize=48)
 p=None
 def emit(**event):
  h.wfile.write((json.dumps(event)+'\n').encode());h.wfile.flush()
 try:
  os.set_blocking(master,False)
  if label:argv.insert(argv.index('-i')+1,'-t')
  try:p=spawn(argv,stdin=slave,stdout=slave,stderr=slave,env={'PATH':lab_path})
  finally:os.close(slave)
  h.send_response(200)
  h.send_header('Content-Type','application/x-ndjson')
  h.send_header('Cache-Control','no-store')
  h.send_header('Connection','close')
  h.end_headers();h.streaming=True;h.close_connection=True
  live_inputs[session]=channel
  emit(id=session)
  pending=initial+(b'\n' if initial and not initial.endswith(b'\n') else b'')
  size=0;beat=last=time.monotonic()
  decoder=codecs.getincrementaldecoder('utf-8')('replace')
  while True:
   check_client(h)
   now=time.monotonic()
   if now-last>900:raise ValueError('Sessão encerrada após 15 minutos sem interação.')
   if now-beat>=4:emit(alive=True);beat=now
   if not pending:
    try:pending=channel.get_nowait()
    except queue.Empty:pass
   rd,wr,_=select.select([master],[master] if pending else [],[],.12)
   if rd:
    try:buf=os.read(master,8192)
    except OSError as e:
     if e.errno==errno.EIO:break
     raise
    if not buf:break
    last=now;size+=len(buf)
    if size>262144:raise ValueError('Teste encerrado ao atingir 256 KB de saída.')
    emit(text=decoder.decode(buf))
   if wr:
    try:n=os.write(master,pending[:1024])
    except BlockingIOError:continue
    pending=pending[n:];last=now
   if not rd and p.poll() is not None:break
  tail=decoder.decode(b'',final=True)
  if tail:emit(text=tail)
  try:code=p.wait(timeout=2)
  except subprocess.TimeoutExpired:raise ValueError('O programa fechou o terminal sem encerrar o processo.')
  return {'ok':code==0,'exit':code}
 finally:
  live_inputs.pop(session,None)
  os.close(master)
  if p:
   running=p.poll() is None
   terminate_group(p)
   if running:lab_clean(label)

def lab_execute(h,d):
 files=lab_files(d)
 if d.get('op')=='zip':
  out=io.BytesIO()
  with zipfile.ZipFile(out,'w',compression=8) as z:
   for name,text in files.items():z.writestr(name,text.encode())
  return {'zip':base64.b64encode(out.getvalue()).decode()}
 name=d.get('entry');lang=d.get('lang')
 if name not in files or not files[name].strip():raise ValueError('Escolha um arquivo com código.')
 if not lab_lock.acquire(False):raise ValueError('O laboratório já está executando outro programa.')
 try:
  if lang=='sql':
   try:return lab_sql(files[name],h)
   except sqlite3.Error as e:return {'ok':False,'out':'SQLite · '+str(e)[:600],'exit':1}
  if lang not in lab_tools:raise ValueError('Selecione uma linguagem disponível.')
  target=lab_catalog()[lang]
  why=target['why']
  if why:raise ValueError(why)
  if lang=='java':
   cls=re.search(r'\bpublic\s+(?:final\s+)?class\s+([a-zA-Z_]\w*)',files[name])
   if cls and name!=cls[1]+'.java':
    new_name=cls[1]+'.java'
    if new_name in files:raise ValueError('Escolha '+new_name+' para executar.')
    files={**files};files[new_name]=files.pop(name);name=new_name
  inp=d.get('input','').encode()[:65536]
  with tempfile.TemporaryDirectory() as folder:
   for filename,content in files.items():(Path(folder)/filename).write_text(content,encoding='utf8')
   cmds=lab_argv(lang,name)
   if lang=='node' and d.get('op')=='live':
    init=Path(folder,'.firma-prompt.cjs')
    init.write_text('''const fs=require('node:fs');
globalThis.prompt=(question='')=>{
 fs.writeSync(1,String(question));
 const bytes=[],b=Buffer.alloc(1);
 while(bytes.length<4096){
  if(!fs.readSync(0,b,0,1,null))return bytes.length?Buffer.from(bytes).toString():null;
  if(b[0]===10)break;
  if(b[0]!==13)bytes.push(b[0]);
 }
 return Buffer.from(bytes).toString();
};''',encoding='utf8')
    cmds=[['node','--require','/tmp/work/.firma-prompt.cjs',name]]
   script='mkdir /tmp/work && cp -R /project/. /tmp/work/ && cd /tmp/work && '+lab_script(cmds)
   label=''
   if target['engine']=='docker':
    label='firma-job-'+secrets.token_hex(10)
    os.chmod(folder,0o755)
    for path in Path(folder).iterdir():os.chmod(path,0o644)
    argv=lab_container(folder,label)+[script]
   else:argv=lab_box(folder)+['/bin/sh','-c',script]
   if d.get('op')=='live':
    if len(inp)>4000 or any(b<32 and b not in (9,10) or b==127 for b in inp):raise ValueError('Envie até 4.000 bytes de entrada inicial em texto.')
    return lab_interact(h,argv,label,inp)
   start=time.monotonic();log=''
   check_client(h)
   with tempfile.TemporaryFile() as src:
     src.write(inp);src.seek(0)
     p=spawn(argv,stdin=src,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env={'PATH':lab_path})
     data=bytearray()
     try:
      while True:
       check_client(h)
       if time.monotonic()-start>45:raise ValueError('Programa interrompido após 45 s no laboratório. Confira possíveis loops.')
       if select.select([p.stdout],[],[],.2)[0]:
        b=os.read(p.stdout.fileno(),8192)
        if not b:break
        data.extend(b)
        if len(data)>65536:raise ValueError('Execução interrompida por excesso de saída (64 KB).')
      while p.poll() is None:
       check_client(h)
       if time.monotonic()-start>45:raise ValueError('Tempo de teste esgotado.')
       time.sleep(.1)
     finally:
      pending=p.poll() is None
      terminate_group(p);p.stdout.close()
      if pending:lab_clean(label)
     log+=data.decode(errors='replace')
     if p.returncode:return {'ok':False,'out':log or 'Processo encerrado.','exit':p.returncode}
   return {'ok':True,'out':log or 'Programa concluído sem saída.','exit':0}
 finally:lab_lock.release()

def validate_model_request(data):
    """Validate the shape only; free-model authorization still happens separately."""
    model = data.get("model")
    messages = data.get("messages")
    if not isinstance(model, str) or not model.strip():
        raise ValueError("Selecione um modelo válido.")
    if not isinstance(messages, list) or not messages:
        raise ValueError("Envie uma lista de mensagens.")
    for message in messages:
        if (not isinstance(message, dict)
                or message.get("role") not in ("system", "user", "assistant")
                or not isinstance(message.get("content"), str)):
            raise ValueError("Cada mensagem precisa de papel e conteúdo de texto.")
    return model


def render_page():
    """Inject the current session token and catalog into the original UI."""
    pending = not ready.is_set() or catalog_busy.is_set()
    def script_json(value):
        return json.dumps(value).replace("<", r"\u003c").encode()
    return (page.replace(b"__SECRET__", secret.encode())
            .replace(b"__VIEW27__", script_json(catalog_view))
            .replace(b"__LOCAL_FIRST__", b"true" if offline else b"false")
            .replace(b"__LOADING__", b"true" if pending else b"false")
            .replace(initial, script_json(models), 1))


class App(BaseHTTPRequestHandler):
 def diagnostic(self,status=''):
  return dict(variant=getattr(self,'variant32',''),finish=getattr(self,'finishReason',''),exitCode=getattr(self,'exitCode',None),chars=getattr(self,'chars',None),received=getattr(self,'received',None),outTokens=getattr(self,'outTokens',None),reasonTokens=getattr(self,'reasonTokens',None),signals=getattr(self,'signals',0),listening=getattr(self,'listening',False),route=getattr(self,'route','local'),stage=getattr(self,'stage',''),version=cli_version,status=status,warning=getattr(self,'warning',''),requests=getattr(self,'requests',0),trace=getattr(self,'trace',''))
 def reply(self,code,data):
  if getattr(self,'streaming',False):
   self.wfile.write(json.dumps(data).encode())
   return
  html=isinstance(data,bytes)
  payload=data if html else json.dumps(data).encode()
  self.send_response(code)
  self.send_header("Content-Length",str(len(payload)))
  self.send_header('Content-Type','text/html; charset=utf-8' if html else 'application/json')
  self.send_header('Cache-Control','no-store')
  self.send_header('Referrer-Policy','no-referrer')
  self.send_header('X-Frame-Options','DENY')
  self.end_headers()
  self.wfile.write(payload)
 def do_GET(self):
  if self.headers.get("Host") != host:
   return self.send_error(404)
  if self.path == "/catalogo29" and self.headers.get("X-Firma") == secret:
   pending = not ready.is_set() or catalog_busy.is_set()
   rows, note = catalog_view
   return self.reply(200, dict(rows=rows, note=note, pending=pending))
  if self.path != "/":
   return self.send_error(404)
  return self.reply(200, render_page())

 def read_json_object(self, limit):
  """Read a bounded JSON object before any model or laboratory starts."""
  size = int(self.headers.get("Content-Length", "0"))
  if not 0 < size <= limit:
   raise ValueError("Tamanho da solicitação inválido.")
  data = self.rfile.read(size)
  if len(data) != size:
   raise ValueError("Solicitação incompleta.")
  obj = json.loads(data)
  if not isinstance(obj, dict):
   raise ValueError("Envie um objeto JSON.")
  return obj

 def do_POST(self):
  if self.headers.get('Host')!=host or self.path not in ('/run','/models','/network','/skills','/lab') or self.headers.get('Origin')!='http://'+host or self.headers.get('X-Firma')!=secret:return self.send_error(403)
  try:
   if self.path=='/lab':
    try:
     d = self.read_json_object(1500000)
     if d.get('op')=='input':return self.reply(200,lab_send(d))
     if d.get('op')=='catalog':return self.reply(200,lab_catalog())
     return self.reply(200,lab_execute(self,d))
    except (ValueError,sqlite3.Error) as e:return self.reply(400,{'error':str(e)[:600]})
    except (BrokenPipeError,ConnectionResetError):return
    except Exception:return self.reply(400,{'error':'Falha no laboratório. Confira a linguagem e o isolamento do Ubuntu.'})
   if self.path=='/skills':
    try:
     n=int(self.headers.get('Content-Length','0'))
     if not 0<n<=12000000:raise SkillError('Use arquivos de até 12 MB.')
     data=self.rfile.read(n)
     if self.path=='/skills' and self.headers.get('Content-Type')=='application/octet-stream':
      obj=inspect_lessons(url.unquote(self.headers['X-File'] or ''),data)
     else:
      d=json.loads(data)
      obj=github(d)
     return self.reply(200,obj)
    except CatalogError as e:return self.reply(502,{'error':str(e),'archive':e.archive})
    except SkillError as e:return self.reply(400,{'error':str(e)})
    except zipfile.BadZipFile:return self.reply(400,{'error':'O ZIP está corrompido ou incompleto.'})
    except (OSError,http.client.HTTPException):return self.reply(502,{'error':'A Firma não conseguiu acessar o catálogo externo. Confira a internet no Ubuntu ou importe um arquivo.'})
    except Exception:return self.reply(400,{'error':'Arquivo, dados ou resposta não reconhecidos. Confira o formato e as permissões.'})
   if self.path=='/network':return self.reply(200,{'result':network_report()})
   if self.path=='/models':
    if self.headers.get('X-Catalog') in ('28','29'):
     if self.headers.get("X-Initial") == "0":
      with catalog_refresh_lock:
       if ready.is_set() and not catalog_busy.is_set():
        catalog_busy.set()
        def refresh_catalog():
         try:
          read_models(True)
         finally:
          catalog_busy.clear()
        threading.Thread(target=refresh_catalog, daemon=True).start()
     pending=not ready.is_set() or catalog_busy.is_set()
     rows,note=catalog_view
     return self.reply(200,dict(rows=rows,note=note,pending=pending))
    if self.headers.get('X-Initial')=='1' or not ready.is_set():
     ready.wait(125)
     items=models.copy() if confirmed.is_set() else []
    else:items=read_models(True)
    if self.headers.get('X-Catalog')=='27':
     rows,note=catalog_view
     return self.reply(200,dict(rows=rows,note=note))
    if not items:items=[]
    return self.reply(200,items)
   try:
    d = self.read_json_object(1500000)
    model = validate_model_request(d)
   except (ValueError, UnicodeError) as exc:
    return self.reply(400, {"error": str(exc), "code": "request"})
   self.light32=d.get('light') is True
   self.reference=d.get('reference') is True and d.get('probe') is True
   if model!=qwen_id and not model.startswith(LOCAL) and not free_id(model):return self.reply(403,{'error':issues['paid'],'code':'paid'})
   if model.startswith(LOCAL):
    if model not in local_models():return self.reply(400,{'error':issues['local_model'],'code':'local_model'})
    detail=ollama_json('show',{'model':model[len(LOCAL):]})
    if not detail or detail.get('remote_model') or detail.get('remote_host'):return self.reply(400,{'error':issues['paid'],'code':'paid'})
   if model not in models:
    if model in catalog_view[0]:return self.reply(403,{'error':issues['paid'],'code':'paid'})
    return self.reply(404,{'error':issues['missing'],'code':'missing'})
   prompt='Responda apenas em texto, sem usar ferramentas, arquivos ou comandos.\n'+'\n\n'.join(m['content'] for m in d['messages'])
   if model==qwen_id:prompt=chr(10).join(x['content'] for x in d['messages'] if x['content'])
   self.streaming=True
   self.send_response(200)
   self.send_header('Content-Type','application/x-firma')
   self.send_header('X-Firma-Progress','1')
   self.send_header('Cache-Control','no-store')
   self.send_header('Connection','close')
   self.end_headers()
   self.close_connection=True
   if model==qwen_id:
    try:answer=run_qwen('Responda apenas OK' if d.get('probe') else prompt,self,d.get('probe') is True)
    except RuntimeError as e:
     print(e,flush=True);return self.reply(502,{'error':'Falha no Qwen local. Confira o código e a mensagem no Ubuntu.','code':'local_engine'})
   elif model.startswith(LOCAL):answer=local_chat(model,d['messages'],self,d.get('probe') is True)
   else:answer=command(['run','-m',model],prompt,self,d.get('probe') is True,d.get('direct') is True)
   self.reply(200,{'diagnostic':self.diagnostic(),'recovered':getattr(self,'recovered',False),'compat':getattr(self,'compat',False),'model':model,'choices':[{'message':{'content':answer if d.get('continuing') else answer.strip()},'finish_reason':'stop'}]})
  except (BrokenPipeError,ConnectionResetError):return
  except Exception as exc:
   code=exc.code if isinstance(exc,ProviderFailure) else 'setup'
   print('Firma',getattr(self,'trace','local'),'fim',code,type(exc).__name__,flush=True)
   http_status=getattr(exc,'status','')
   label=('HTTP '+http_status+' · ' if http_status else '')+issues[code]
   if getattr(self,'stage','').startswith('recuperação sem progresso'):
    label='Sem progresso por '+str(PROVIDER_RECOVERY_SECONDS)+' s após erro. '+label
   if code=='cli_exit':label+=' Código '+str(self.exitCode)+'.'
   if code=='free_limit':print('OpenCode · Free usage limit reached',flush=True)
   if code=='probe':
    label+=' Último sinal · '+getattr(self,'stage','sem registro')+' · modo '+getattr(self,'route','CLI')
    if hasattr(self,'signals'):
     label+=' · '+str(self.signals)+' sinais de geração' if self.listening else ' · sem eventos do monitor'
    print(label,flush=True)
   try:self.reply(502,{'diagnostic':self.diagnostic(http_status),'error':label,'code':code,'partial':getattr(self,'partial30',None),'trace':getattr(self,'trace','')})
   except (BrokenPipeError,ConnectionResetError):pass
host = '127.0.0.1:8765'

def main():
    global terminal_input29, catalog_view
    if "--preparar-lab" in sys.argv[1:]:
        try:
            prepare_lab()
        except (EOFError, KeyboardInterrupt):
            raise SystemExit("Preparação interrompida.")
    if "--diagnostico-lab" in sys.argv[1:]:
        print(json.dumps(lab_catalog(), ensure_ascii=False, indent=2))
        return

    with ThreadingHTTPServer(("127.0.0.1", 8765), App) as server:
        def on_stop(*_):
            raise KeyboardInterrupt

        signal.signal(signal.SIGTERM, on_stop)
        if terminal_input29 is not None:
            import_terminal_catalog(terminal_input29)
            terminal_input29 = None
        if not confirmed.is_set():
            saved = read_cached_model_names()
            catalog_view = (
                {**saved, **{k: "local" for k in models}},
                "Atualizando modelos do OpenCode…",
            )
        threading.Thread(target=startup, daemon=True).start()
        print("Firma 38 · OpenCode + modelos locais · fila ativa", flush=True)
        print("Abra http://" + host + "/ no navegador. Ctrl+C encerra a Firma.", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            shutdown_cli()


if __name__ == "__main__":
    main()
