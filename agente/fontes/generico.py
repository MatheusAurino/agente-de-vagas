"""Coletor genérico via navegador (Indeed, InfoJobs, CIEE, Nube...).

Abre a página de busca, junta todos os links e:
  - se a fonte tem `padrao_link` (regex), fica com os links que batem;
  - senão, pede pra IA apontar quais links são vagas.
Assim não depende de seletores CSS que quebram quando o site muda o layout.
"""
import hashlib
import re
from urllib.parse import quote_plus

from ..db import Vaga

JS_LINKS = """() => [...document.querySelectorAll('a[href]')].map(a => ({
    href: a.href,
    texto: (a.innerText || a.getAttribute('aria-label') || a.title || '').replace(/\\s+/g, ' ').trim().slice(0, 160)
}))"""

SISTEMA_LINKS = """Você recebe a lista numerada de links de uma página de busca de vagas.
Diga quais links levam a UMA vaga específica (página de detalhe da vaga). Ignore menus, filtros,
paginação, login, empresas, artigos e anúncios.
Responda só com JSON: {"vagas": [{"i": 0, "titulo": "...", "empresa": "... ou null"}]}"""


def _rolar(page, vezes=4):
    for _ in range(vezes):
        page.mouse.wheel(0, 2500)
        page.wait_for_timeout(700)


def buscar(nav, llm, fonte: dict, termo: str, busca: dict) -> list[Vaga]:
    url = fonte["url"].format(termo=quote_plus(termo), local=quote_plus(busca.get("local", "")))
    page = nav.abrir(url, espera_ms=3500)
    _rolar(page)
    vistos, links = set(), []
    for l in page.evaluate(JS_LINKS):
        if l["href"].startswith("http") and l["href"] not in vistos:
            vistos.add(l["href"])
            links.append(l)

    if fonte.get("padrao_link"):
        rx = re.compile(fonte["padrao_link"])
        escolhidos = [(l, l["texto"].split(" · ")[0], None) for l in links if rx.search(l["href"]) and l["texto"]]
    else:
        candidatos = [l for l in links if len(l["texto"]) > 3][:300]
        lista = "\n".join(f"{i}. [{l['texto']}] {l['href']}" for i, l in enumerate(candidatos))
        r = llm.json(llm.modelo_triagem, SISTEMA_LINKS, f"Página: {url}\n\n{lista}", max_tokens=3000)
        escolhidos = [(candidatos[x["i"]], x.get("titulo"), x.get("empresa"))
                      for x in r.get("vagas", []) if 0 <= int(x.get("i", -1)) < len(candidatos)]

    vagas, ids = [], set()
    for link, titulo, empresa in escolhidos:
        href = link["href"]
        m = re.search(fonte["id_regex"], href) if fonte.get("id_regex") else None
        ext = m.group(1) if m else hashlib.sha1(href.split("#")[0].encode()).hexdigest()[:14]
        if ext in ids:
            continue
        ids.add(ext)
        destino = fonte["url_vaga"].format(id=ext) if (m and fonte.get("url_vaga")) else href
        vagas.append(Vaga(id=f"{fonte['nome']}:{ext}", fonte=fonte["nome"],
                          titulo=titulo or link["texto"], empresa=empresa, url=destino))
    return vagas[: busca.get("max_por_termo", 30)]
