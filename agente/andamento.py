"""Andamento das candidaturas: entra (logado) nas páginas de "minhas candidaturas" da Gupy e do LinkedIn,
a IA lê a página e extrai etapa/status de cada processo. Guarda histórico e avisa o que mudou.

Não depende de seletores CSS (que quebram quando o site muda): lê o texto da página.
Para depurar, o texto lido fica em dados/andamento_<site>.txt.
"""
import json
import re
import time

from .db import chave_de, normalizar

SITES = {
    "gupy": {
        "urls": ["https://portal.gupy.io/candidates/applications",
                 "https://login.gupy.io/candidates/applications"],
        "inicio": "https://portal.gupy.io/",
        "links": r"minhas candidaturas|minhas vagas|candidaturas",
    },
    "linkedin": {
        "urls": ["https://www.linkedin.com/my-items/saved-jobs/?cardType=APPLIED",
                 "https://www.linkedin.com/jobs-tracker/?stage=applied"],
        "inicio": "https://www.linkedin.com/jobs/",
        "links": r"minhas vagas|my jobs|job tracker|acompanhamento de vagas",
        "aba": r"^(candidatou-se|candidaturas|applied|candidatado)",
    },
}

SISTEMA = """Você lê a página de "minhas candidaturas" de um site de vagas (texto + links) e extrai os processos seletivos.
Responda SOMENTE com JSON:
{
  "pagina_ok": true,
  "motivo": "se pagina_ok=false: 'precisa login', 'página errada', etc.",
  "candidaturas": [
    {"empresa": "...", "titulo": "título da vaga",
     "etapa": "etapa atual como o site escreve (ex.: 'Teste de Perfil', 'Entrevista', 'Candidatura enviada', 'Currículo visualizado')",
     "status": "em andamento | acao pendente | aprovado | reprovado | encerrada",
     "acao_pendente": "o que o CANDIDATO precisa fazer agora (ex.: 'fazer o Teste de Perfil até 25/11'), ou null",
     "quando": "data/tempo da última atualização como aparece (ex.: 'há 2 dias'), ou null",
     "url": "link da candidatura/vaga se estiver na lista de links, ou null"}
  ]
}
- pagina_ok=false se for tela de login, erro, ou não for uma lista de candidaturas.
- 'reprovado' quando o site diz que não seguiu, não selecionado, encerrado para você, etc.
- Não invente candidaturas: só o que estiver na página."""

JS_LINKS = """() => [...document.querySelectorAll('a[href]')].map(a => ({
    href: a.href, texto: (a.innerText || a.getAttribute('aria-label') || '').replace(/\\s+/g, ' ').trim().slice(0, 120)
})).filter(l => l.texto)"""


def _rolar(page, vezes=5):
    for _ in range(vezes):
        page.mouse.wheel(0, 3000)
        page.wait_for_timeout(600)


def _texto(page):
    return page.inner_text("body")


def _parece_lista(texto):
    t = normalizar(texto)
    return len(t) > 300 and any(k in t for k in ("candidat", "applied", "etapa", "processo", "application"))


def abrir_pagina(nav, site: dict):
    """Tenta os endereços conhecidos; se não der, clica no menu da própria página."""
    page = nav.page
    for url in site["urls"]:
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.wait_for_timeout(4000)
            if _parece_lista(_texto(page)) and "login" not in page.url:
                return page
        except Exception:
            pass
    try:  # plano B: navegar pelo menu
        page.goto(site["inicio"], wait_until="domcontentloaded", timeout=45000)
        page.wait_for_timeout(3000)
        rx = re.compile(site["links"], re.I)
        for papel in ("link", "button"):
            alvo = page.get_by_role(papel, name=rx)
            if alvo.count():
                alvo.first.click()
                page.wait_for_timeout(4000)
                break
        if site.get("aba"):
            aba = page.get_by_role("button", name=re.compile(site["aba"], re.I))
            if aba.count():
                aba.first.click()
                page.wait_for_timeout(3000)
    except Exception:
        pass
    return nav.ativa()


def ler_site(nav, llm, nome, site, pasta_debug):
    page = abrir_pagina(nav, site)
    _rolar(page)
    texto = _texto(page)[:20000]
    links = [l for l in page.evaluate(JS_LINKS) if l["href"].startswith("http")][:200]
    (pasta_debug / f"andamento_{nome}.txt").write_text(f"URL: {page.url}\n\n{texto}\n\nLINKS:\n" +
                                                       "\n".join(f"{l['texto']} -> {l['href']}" for l in links),
                                                       encoding="utf-8")
    lista = "\n".join(f"- {l['texto']} -> {l['href']}" for l in links)
    r = llm.json(llm.modelo_triagem, SISTEMA,
                 f"Site: {nome}\nURL: {page.url}\n\n<texto>\n{texto}\n</texto>\n\n<links>\n{lista}\n</links>",
                 max_tokens=4000)
    return r, page.url


def _subdominio(url):
    m = re.match(r"https?://([a-z0-9-]+)\.gupy\.io", url or "")
    return m.group(1) if m else None


def _casar_vaga(banco, fonte, empresa, titulo, url=None):
    """Acha a vaga do banco que corresponde à candidatura: mesmo título+empresa; mesmo título na mesma fonte;
    mesma empresa na Gupy (subdomínio, ex.: vdev.gupy.io); ou empresa igual + título parecido."""
    chave = chave_de(titulo, empresa)
    if chave:
        v = banco.con.execute("SELECT id FROM vagas WHERE chave=?", (chave,)).fetchone()
        if v:
            return v["id"]
    tit = normalizar(titulo)
    sub = _subdominio(url)
    for v in banco.con.execute("SELECT id, titulo, url FROM vagas WHERE fonte=?", (fonte,)):
        if tit and normalizar(v["titulo"]) == tit and (len(tit) > 25 or not sub or _subdominio(v["url"]) == sub):
            return v["id"]
    emp = normalizar(empresa)
    pal = set(normalizar(titulo).split()) - {"de", "da", "do", "em", "e", "a", "o", "estagio", "estagiario"}
    melhor, nota = None, 0.0
    for v in banco.con.execute("SELECT id, titulo, empresa FROM vagas WHERE empresa IS NOT NULL"):
        e2 = normalizar(v["empresa"])
        if not emp or not e2 or (emp not in e2 and e2 not in emp):
            continue
        p2 = set(normalizar(v["titulo"]).split())
        sim = len(pal & p2) / max(1, len(pal)) if pal else 0.5
        if sim > nota:
            melhor, nota = v["id"], sim
    return melhor if nota >= 0.5 else None


def salvar(banco, fonte, c: dict):
    """Grava/atualiza uma candidatura. Devolve (nova?, mudou?, anterior)."""
    empresa, titulo = c.get("empresa") or "?", c.get("titulo") or "?"
    chave = f"{fonte}|{normalizar(titulo)}|{normalizar(empresa)}"
    atual = banco.con.execute("SELECT * FROM candidaturas WHERE chave=?", (chave,)).fetchone()
    agora = time.time()
    vaga_id = (atual["vaga_id"] if atual and atual["vaga_id"] else None) or _casar_vaga(banco, fonte, empresa, titulo,
                                                                                            c.get("url"))
    estado = {"etapa": c.get("etapa"), "status": c.get("status"), "acao_pendente": c.get("acao_pendente")}
    if atual:
        hist = json.loads(atual["historico"] or "[]")
        mudou = (atual["etapa"], atual["status"]) != (estado["etapa"], estado["status"])
        if mudou:
            hist.append({"em": time.strftime("%Y-%m-%d %H:%M"), "etapa": estado["etapa"], "status": estado["status"]})
        banco.con.execute(
            "UPDATE candidaturas SET etapa=?, status=?, acao_pendente=?, quando=?, url=COALESCE(?, url), vaga_id=?,"
            " historico=?, verificada_em=?, mudou_em=CASE WHEN ? THEN ? ELSE mudou_em END WHERE chave=?",
            (estado["etapa"], estado["status"], estado["acao_pendente"], c.get("quando"), c.get("url"), vaga_id,
             json.dumps(hist, ensure_ascii=False), agora, mudou, agora, chave))
        anterior = {"etapa": atual["etapa"], "status": atual["status"]}
        nova = False
    else:
        hist = [{"em": time.strftime("%Y-%m-%d %H:%M"), "etapa": estado["etapa"], "status": estado["status"]}]
        banco.con.execute(
            "INSERT INTO candidaturas (chave, fonte, empresa, titulo, etapa, status, acao_pendente, quando, url, vaga_id,"
            " historico, verificada_em, mudou_em) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (chave, fonte, empresa, titulo, estado["etapa"], estado["status"], estado["acao_pendente"], c.get("quando"),
             c.get("url"), vaga_id, json.dumps(hist, ensure_ascii=False), agora, agora))
        mudou, anterior, nova = True, None, True
    if vaga_id:  # a vaga do painel passa a constar como enviada
        banco.con.execute("UPDATE vagas SET status='enviada', atualizada_em=? WHERE id=? AND status IN ('triada','aprovada','nova')",
                          (agora, vaga_id))
    banco.con.commit()
    return nova, mudou, anterior


def sincronizar(cfg, banco, llm, nav, sites=("gupy", "linkedin"), avisar=print):
    pasta = cfg.caminho("banco", "dados/vagas.db").parent
    resumo = {}
    for nome in sites:
        site = {**SITES[nome], **(cfg.get("andamento", {}).get(nome, {}))}
        try:
            r, url = ler_site(nav, llm, nome, site, pasta)
        except Exception as e:
            avisar(f"{nome}: erro ao ler ({e.__class__.__name__}: {str(e)[:150]})")
            resumo[nome] = {"erro": str(e)[:200]}
            continue
        if not r.get("pagina_ok", True):
            avisar(f"{nome}: não consegui ler as candidaturas ({r.get('motivo')}). "
                   f"Se for login, rode 0-login-nos-sites.bat. Página: {url}")
            resumo[nome] = {"erro": r.get("motivo")}
            continue
        novas = mudaram = 0
        for c in r.get("candidaturas", []):
            nova, mudou, ant = salvar(banco, nome, c)
            novas += nova
            if mudou and not nova:
                mudaram += 1
                avisar(f"  MUDOU · {c.get('empresa')} — {c.get('titulo')}: "
                       f"{ant['etapa']} ({ant['status']}) → {c.get('etapa')} ({c.get('status')})")
            if c.get("acao_pendente"):
                avisar(f"  FAZER · {c.get('empresa')}: {c['acao_pendente']}")
        total = len(r.get("candidaturas", []))
        avisar(f"{nome}: {total} candidaturas lidas, {novas} novas, {mudaram} mudaram de etapa")
        resumo[nome] = {"total": total, "novas": novas, "mudaram": mudaram}
    (pasta / "andamento_ultima.json").write_text(
        json.dumps({"em": time.strftime("%Y-%m-%d %H:%M"), **resumo}, ensure_ascii=False), encoding="utf-8")
    return resumo
