"""Painel web: abre no celular (mesmo Wi-Fi) e mostra as vagas por compatibilidade.

python -m agente painel   →  imprime o link com o código de acesso
"""
import html
import json
import secrets
import socket
import subprocess
import sys
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from . import empresas

ABAS = {
    "revisar": ("Pra revisar", ("triada",)),
    "aprovada": ("Aprovadas", ("aprovada",)),
    "enviada": ("Enviadas", ("enviada",)),
    "todas": ("Todas", ("triada", "aprovada", "enviada", "rejeitada")),
    "candidaturas": ("Candidaturas", ()),
}
ACOES = {"aprovar": "aprovada", "rejeitar": "rejeitada", "enviei": "enviada", "voltar": "triada"}


def ip_local():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


def cor(nota):
    if nota is None:
        return "#6b7280"
    return "#22c55e" if nota >= 80 else "#f59e0b" if nota >= 65 else "#ef4444" if nota < 50 else "#a3a3a3"


def quando(v):
    """'publicada 15/11 · há 4 dias' (ou a data em que o agente achou, se o site não informa)."""
    from datetime import date, datetime
    data, rotulo = None, "publicada"
    if v["publicada"]:
        try:
            data = date.fromisoformat(str(v["publicada"])[:10])
        except ValueError:
            pass
    if data is None and v["coletada_em"]:
        data, rotulo = datetime.fromtimestamp(v["coletada_em"]).date(), "achada"
    if data is None:
        return ""
    dias = (date.today() - data).days
    rel = "hoje" if dias <= 0 else "ontem" if dias == 1 else f"há {dias} dias"
    return f"{rotulo} {data:%d/%m/%Y} · {rel}"


NOMES_FIT = {"inovacao": "Inovação", "equipe": "Equipe", "resultado": "Resultado", "controle": "Controle"}


def bloco_empresa(d, vaga_id):
    e = html.escape
    if not d:
        return (f"<p class='dossie-vazio'>Sem dossiê da empresa ainda. "
                f"<button class='mini' data-a='pesquisar'>Pesquisar empresa</button></p>")
    ordem = " › ".join(NOMES_FIT.get(x, x) for x in d.get("ordem_fit_cultural", []))
    lista = lambda xs: "".join(f"<li>{e(x)}</li>" for x in xs)
    return f"""<details class="dossie"><summary>Sobre a empresa · fit cultural: <b>{e(ordem)}</b></summary>
    <p>{e(d.get('o_que_faz', ''))}</p>
    <p class="sub">{e(d.get('cultura', ''))}</p>
    <h4>Valores</h4><ul>{lista(d.get('valores', [])[:6])}</ul>
    <h4>O que procuram</h4><ul>{lista(d.get('perfil_buscado', [])[:6])}</ul>
    <h4>Ordem no teste de fit cultural</h4><p>{e(ordem)} — {e(d.get('justificativa_ordem', ''))}</p>
    <h4>Dicas pra entrevista</h4><ul>{lista(d.get('dicas_entrevista', [])[:4])}</ul>
    <p class="sub">fontes: {e(', '.join(d.get('fontes', [])))} · confiança {e(str(d.get('confianca', '?')))}
    <button class='mini' data-a='pesquisar'>Atualizar</button></p></details>"""


def card(v, dossie=None, cand=None):
    e = html.escape
    a = json.loads(v["analise"] or "{}")
    fortes = "".join(f"<li class='ok'>{e(p)}</li>" for p in a.get("pontos_fortes", [])[:4])
    alertas = "".join(f"<li class='al'>{e(p)}</li>" for p in a.get("alertas", [])[:4])
    meta = " · ".join(e(x) for x in (v["empresa"], v["local"], a.get("modalidade"), v["fonte"]) if x)
    data = quando(v)
    botoes = {
        "triada": "<button data-a='rejeitar' class='no'>Rejeitar</button><button data-a='aprovar' class='yes'>Aprovar</button>",
        "aprovada": "<button data-a='voltar'>Desfazer</button><button data-a='enviei' class='yes'>Já enviei</button>",
        "enviada": "",
        "rejeitada": "<button data-a='voltar'>Desfazer</button>",
    }.get(v["status"], "")
    nota = v["nota"] if v["nota"] is not None else "–"
    return f"""
<article data-id="{e(v['id'])}">
  <div class="top">
    <div class="nota" style="--c:{cor(v['nota'])}">{nota}</div>
    <div><h2>{e(v['titulo'] or '')}</h2><p class="meta">{meta}</p>{f'<p class="data">{e(data)}</p>' if data else ''}</div>
  </div>
  <p class="motivo">{e(a.get('motivo', ''))}</p>
  <ul>{fortes}{alertas}</ul>
  {(f"<p class='andamento'><span class='chip' style='--s:{COR_STATUS.get((cand['status'] or '').lower(), '#9aa1ad')};background:var(--s)'>{e(ROTULO_STATUS.get((cand['status'] or '').lower(), cand['status'] or ''))}</span> {e(cand['etapa'] or '')}"
    + (f" — <b>{e(cand['acao_pendente'])}</b>" if cand['acao_pendente'] else '') + "</p>") if cand else ''}
  {bloco_empresa(dossie, v['id']) if v['status'] in ('aprovada', 'enviada') or dossie else ''}
  <div class="acoes"><a href="{e(v['url'])}" target="_blank" rel="noopener">Abrir vaga ↗</a>{botoes}
  <span class="tag">{e(v['status'])}</span></div>
</article>"""


COR_STATUS = {"acao pendente": "#f59e0b", "em andamento": "#60a5fa", "aprovado": "#22c55e",
              "reprovado": "#ef4444", "encerrada": "#6b7280"}


ROTULO_STATUS = {"acao pendente": "ação pendente"}


def _data_curta(ts):
    from datetime import datetime
    return datetime.fromtimestamp(ts).strftime("%d/%m %H:%M") if ts else "?"


def card_candidatura(c, vaga=None):
    e = html.escape
    st = (c["status"] or "").lower()
    hist = json.loads(c["historico"] or "[]")
    linhas = "".join(f"<li>{e(h.get('em', ''))} · {e(str(h.get('etapa')))} ({e(str(h.get('status')))})</li>" for h in reversed(hist))
    nota = f"<span class='mininota'>nota {vaga['nota']}</span>" if vaga and vaga["nota"] is not None else ""
    pend = f"<p class='pend'>Você precisa: {e(c['acao_pendente'])}</p>" if c["acao_pendente"] else ""
    dica = ("<p class='sub'>Não seguiu? Escreva o resultado no assistente de tela (campo Resultado) "
            "pra ele aprender.</p>" if st in ("reprovado",) else "")
    link = f"<a href='{e(c['url'])}' target='_blank' rel='noopener'>Abrir candidatura ↗</a>" if c["url"] else ""
    return f"""
<article class="cand" style="--s:{COR_STATUS.get(st, '#9aa1ad')}">
  <div class="top"><div><h2>{e(c['titulo'] or '')}</h2>
    <p class="meta">{e(c['empresa'] or '')} · {e(c['fonte'])} {nota}</p></div></div>
  <p class="etapa"><span class="chip">{e(ROTULO_STATUS.get(st, c['status'] or '?'))}</span> <b>{e(c['etapa'] or '')}</b></p>
  {pend}
  <p class="sub">mudou {_data_curta(c['mudou_em'])} · conferido {_data_curta(c['verificada_em'])}
     {('· no site: ' + e(c['quando'])) if c['quando'] else ''}</p>
  {dica}
  <details class="hist"><summary>Histórico ({len(hist)})</summary><ul>{linhas}</ul></details>
  <div class="acoes">{link}</div>
</article>"""


PAGINA = """<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Vagas</title>
<style>
:root{--bg:#0f1115;--card:#181b22;--txt:#e7e9ee;--sub:#9aa1ad;--line:#262a33;--acc:#60a5fa}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);font:15px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{position:sticky;top:0;z-index:2;background:rgba(15,17,21,.92);backdrop-filter:blur(8px);border-bottom:1px solid var(--line);padding:12px 14px}
h1{font-size:18px;margin:0 0 8px;display:flex;justify-content:space-between;align-items:center}
nav{display:flex;gap:6px;overflow-x:auto}nav a{white-space:nowrap;padding:6px 12px;border-radius:999px;background:var(--card);color:var(--sub);text-decoration:none;font-size:14px}
nav a.on{background:var(--acc);color:#0b1220;font-weight:600}
.filtro{display:flex;gap:10px;align-items:center;margin-top:10px;color:var(--sub);font-size:13px}.filtro input{flex:1}
main{max-width:720px;margin:0 auto;padding:12px}
article{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px;margin-bottom:12px;transition:opacity .25s,transform .25s}
article.sai{opacity:0;transform:translateX(40px)}
.top{display:flex;gap:12px;align-items:flex-start}
.nota{flex:none;width:52px;height:52px;border-radius:50%;display:grid;place-items:center;font-weight:700;font-size:18px;
 border:3px solid var(--c);color:var(--c)}
h2{font-size:16px;margin:2px 0 2px}.meta{margin:0;color:var(--sub);font-size:13px}.data{margin:2px 0 0;color:#93c5fd;font-size:12.5px}
.motivo{margin:10px 0 6px}ul{margin:0;padding-left:18px;font-size:13.5px}li.ok::marker{content:"+  ";color:#22c55e}li.al::marker{content:"!  ";color:#f59e0b}
.acoes{display:flex;gap:8px;align-items:center;margin-top:12px;flex-wrap:wrap}
.acoes a,.acoes button,#buscar{padding:9px 14px;border-radius:10px;border:1px solid var(--line);background:#20242d;color:var(--txt);font-size:14px;text-decoration:none;cursor:pointer}
button.yes{background:#16a34a;border-color:#16a34a;color:#fff}button.no{background:transparent;color:#f87171;border-color:#3a2226}
.tag{margin-left:auto;color:var(--sub);font-size:12px}
#buscar{font-size:13px;padding:6px 10px}#buscar[disabled]{opacity:.6}
.dossie{margin-top:10px;border-top:1px solid var(--line);padding-top:8px;font-size:14px}
.dossie summary{cursor:pointer;color:#93c5fd}.dossie h4{margin:10px 0 2px;font-size:13px;color:var(--sub)}
.sub{color:var(--sub);font-size:13px}.dossie-vazio{color:var(--sub);font-size:13px;margin-top:8px}
button.mini{padding:3px 8px;font-size:12px;margin-left:6px;background:#20242d;color:var(--txt);border:1px solid var(--line);border-radius:8px;cursor:pointer}
article.cand{border-left:4px solid var(--s)}.chip{background:var(--s);color:#0b1220;border-radius:999px;padding:2px 9px;font-size:12px;font-weight:600;margin-right:6px}
.etapa{margin:10px 0 4px}.pend{background:#3a2a0a;border:1px solid #f59e0b;color:#fcd34d;border-radius:10px;padding:8px 10px;margin:8px 0}
.mininota{color:var(--sub);font-size:12px;margin-left:6px}.hist summary{cursor:pointer;color:var(--sub);font-size:13px}
.andamento{margin:8px 0 0;font-size:13.5px}body.semfiltro .filtro{display:none}
.vazio{color:var(--sub);text-align:center;padding:40px 10px}.stats{color:var(--sub);font-size:12px;font-weight:400}
</style></head><body class="__CLASSE__">
<header><h1><span>Vagas <span class="stats">__STATS__</span></span><button id="buscar" data-acao="__ACAO__">__BUSCA__</button></h1>
<nav>__ABAS__</nav>
<div class="filtro">nota ≥ <b id="nv">__MIN__</b><input id="min" type="range" min="0" max="100" step="5" value="__MIN__"></div></header>
<main>__CARDS__</main>
<script>
const post=(u,d)=>fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d||{})}).then(r=>r.json());
document.querySelectorAll('article button[data-a]').forEach(b=>b.onclick=async()=>{
  const art=b.closest('article');b.disabled=true;
  const r=await post('/acao',{id:art.dataset.id,acao:b.dataset.a});
  if(!r.ok){b.disabled=false;alert(r.erro||'erro');return}
  if(b.dataset.a==='pesquisar'){b.textContent='Pesquisando… (recarregue em ~30s)';return}
  art.classList.add('sai');setTimeout(()=>art.remove(),250)
});
const min=document.getElementById('min'),nv=document.getElementById('nv');
min.oninput=()=>nv.textContent=min.value;
min.onchange=()=>{const u=new URL(location);u.searchParams.set('min',min.value);location=u};
const bb=document.getElementById('buscar'),rotulo=bb.textContent;
async function status(){const r=await fetch('/status').then(r=>r.json());
  bb.disabled=r.rodando;bb.textContent=r.rodando?(r.tipo==='andamento'?'Atualizando… (abre o navegador)':'Buscando…'):rotulo;
  if(r.rodando)setTimeout(status,4000);else if(bb.dataset.esperando){location.reload()}}
bb.onclick=async()=>{await post('/'+bb.dataset.acao);bb.dataset.esperando=1;status()};
status();
</script></body></html>"""


def servir(cfg, banco, porta=8000):
    token = secrets.token_urlsafe(8)
    busca = {"proc": None, "tipo": None}
    nota_min_padrao = cfg.get("busca", {}).get("nota_minima", 65)
    config_path = str(cfg.raiz / "config.yaml")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def _autorizado(self, q):
            if q.get("t", [""])[0] == token:
                return "novo"
            c = SimpleCookie(self.headers.get("Cookie", ""))
            return "ok" if c.get("t") and c["t"].value == token else None

        def _resp(self, corpo, tipo="text/html; charset=utf-8", status=200, cookie=False):
            dados = corpo.encode()
            self.send_response(status)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(dados)))
            if cookie:
                self.send_header("Set-Cookie", f"t={token}; Path=/; Max-Age=2592000; SameSite=Strict")
            self.end_headers()
            self.wfile.write(dados)

        def _json(self, obj, status=200):
            self._resp(json.dumps(obj), "application/json", status)

        def do_GET(self):
            u = urlparse(self.path)
            q = parse_qs(u.query)
            auth = self._autorizado(q)
            if not auth:
                return self._resp("<h3>Acesso negado. Use o link que aparece no terminal do PC.</h3>", status=403)
            if u.path == "/status":
                p = busca["proc"]
                return self._json({"rodando": bool(p and p.poll() is None), "tipo": busca["tipo"]})
            aba = q.get("aba", ["revisar"])[0]
            aba = aba if aba in ABAS else "revisar"
            minimo = int(q.get("min", [nota_min_padrao if aba == "revisar" else 0])[0])
            cont = banco.contagem()
            cands = banco.candidaturas()
            pend = sum(1 for c in cands if c["acao_pendente"])
            rot = lambda k, n, s: (f"{n} ({len(cands)}{', ' + str(pend) + (' pendentes' if pend > 1 else ' pendente') if pend else ''})" if k == "candidaturas"
                                   else f"{n} ({cont.get(s[0], 0)})" if len(s) == 1 else n)
            abas = "".join(f"<a class='{'on' if k == aba else ''}' href='/?aba={k}'>{rot(k, n, s)}</a>"
                           for k, (n, s) in ABAS.items())
            if aba == "candidaturas":
                cards = "".join(card_candidatura(c, banco.get(c["vaga_id"]) if c["vaga_id"] else None) for c in cands) or (
                    "<p class='vazio'>Nenhuma candidatura lida ainda. Toque em <b>Atualizar andamento</b> "
                    "(precisa estar logado na Gupy e no LinkedIn).</p>")
                botao, acao, classe = "Atualizar andamento", "andamento", "semfiltro"
            else:
                vagas = banco.por_status(*ABAS[aba][1], nota_min=minimo)
                cards = "".join(card(v, banco.empresa(v["empresa"]) if v["empresa"] else None,
                                     banco.candidatura_da_vaga(v["id"]) if v["status"] == "enviada" else None)
                                for v in vagas) or "<p class='vazio'>Nenhuma vaga aqui. Toque em <b>Buscar agora</b> ou baixe a nota mínima.</p>"
                botao, acao, classe = "Buscar agora", "buscar", ""
            stats = f"{cont.get('triada', 0)} triadas · {cont.get('enviada', 0)} enviadas"
            pagina = (PAGINA.replace("__ABAS__", abas).replace("__CARDS__", cards).replace("__MIN__", str(minimo))
                      .replace("__STATS__", stats).replace("__BUSCA__", botao).replace("__ACAO__", acao)
                      .replace("__CLASSE__", classe))
            self._resp(pagina, cookie=(auth == "novo"))

        def do_POST(self):
            if not self._autorizado({}):
                return self._json({"ok": False, "erro": "não autorizado"}, 403)
            n = int(self.headers.get("Content-Length") or 0)
            dados = json.loads(self.rfile.read(n) or b"{}")
            path = urlparse(self.path).path
            if path == "/acao":
                acao, vid = dados.get("acao"), dados.get("id", "")
                if not banco.get(vid) or (acao not in ACOES and acao != "pesquisar"):
                    return self._json({"ok": False, "erro": "ação inválida"}, 400)
                if acao == "pesquisar":
                    empresas.em_segundo_plano(cfg, vid, forcar=True)
                    return self._json({"ok": True})
                banco.atualizar(vid, status=ACOES[acao])
                if acao == "aprovar":  # já deixa o dossiê da empresa pronto
                    empresas.em_segundo_plano(cfg, vid)
                return self._json({"ok": True})
            if path in ("/buscar", "/andamento"):
                p = busca["proc"]
                if not (p and p.poll() is None):
                    cmd = (["buscar", "--fonte", "gupy", "--fonte", "linkedin"] if path == "/buscar"
                           else ["andamento"])  # andamento abre o navegador logado
                    busca["tipo"] = path.strip("/")
                    busca["proc"] = subprocess.Popen(
                        [sys.executable, "-m", "agente", "--config", config_path, *cmd],
                        cwd=str(Path(__file__).resolve().parent.parent),
                    )
                return self._json({"ok": True})
            self._json({"ok": False}, 404)

    srv = HTTPServer(("0.0.0.0", porta), H)
    link_pc = f"http://localhost:{porta}/?t={token}"
    link = f"http://{ip_local()}:{porta}/?t={token}"
    print(f"\nPainel no ar (abrindo no navegador).\n\n  Neste PC:  {link_pc}\n  Celular (mesmo Wi-Fi):  {link}\n\n"
          "Deixe esta janela aberta. Ctrl+C para parar.")
    import webbrowser
    webbrowser.open(link_pc)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
