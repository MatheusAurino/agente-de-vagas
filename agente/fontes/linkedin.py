"""LinkedIn: endpoints públicos de visitante (busca sem login = sem risco pra sua conta)."""
import re
import time

import requests
from bs4 import BeautifulSoup

from ..db import Vaga, normalizar
from .gupy import CABECALHO

BUSCA = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
DETALHE = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/{id}"


def _get(url, params=None):
    for tentativa in range(3):
        r = requests.get(url, params=params, headers=CABECALHO, timeout=20)
        if r.status_code == 429:  # rate limit: espera e tenta de novo
            time.sleep(15 * (tentativa + 1))
            continue
        r.raise_for_status()
        return r.text
    raise RuntimeError("LinkedIn limitou as requisições (429). Tente mais tarde.")


CIDADES_BR = ("brasil", "brazil", "sao paulo", "rio de janeiro", "curitiba", "belo horizonte", "porto alegre",
              "florianopolis", "brasilia", "recife", "salvador", "fortaleza", "campinas", "goiania", "manaus")


def no_brasil(local: str | None) -> bool:
    """LinkedIn às vezes ignora o filtro de país e devolve vagas dos EUA: descarta antes de gastar IA."""
    if not local:
        return True
    t = f" {normalizar(local)} "
    return any(f" {c} " in t for c in CIDADES_BR)


def parse_cards(html) -> list[Vaga]:
    vagas = []
    for card in BeautifulSoup(html, "html.parser").select("div.base-search-card, div.base-card"):
        link = card.select_one("a.base-card__full-link") or card.select_one("a[href*='/jobs/view/']")
        urn = card.get("data-entity-urn") or ""
        id_ = urn.rsplit(":", 1)[-1] if urn else None
        if not id_ and link:
            m = re.search(r"(\d{8,})", link.get("href", ""))
            id_ = m.group(1) if m else None
        if not id_:
            continue
        txt = lambda sel: (card.select_one(sel).get_text(" ", strip=True) if card.select_one(sel) else None)
        quando = card.select_one("time")
        vagas.append(Vaga(
            id=f"linkedin:{id_}",
            fonte="linkedin",
            titulo=txt(".base-search-card__title") or "",
            empresa=txt(".base-search-card__subtitle"),
            local=txt(".job-search-card__location"),
            url=f"https://www.linkedin.com/jobs/view/{id_}/",
            publicada=quando.get("datetime") if quando else None,
        ))
    return vagas


def buscar(termo, fonte: dict, busca: dict, pausa) -> list[Vaga]:
    params = {
        "keywords": termo,
        "location": fonte.get("local") or "Brazil",
        "f_TPR": f"r{int(busca.get('dias', 7)) * 86400}",
    }
    if fonte.get("nivel"):        # 1=estágio, 2=assistente/júnior  (ex.: "1,2")
        params["f_E"] = fonte["nivel"]
    if fonte.get("modalidade"):   # 1=presencial, 2=remoto, 3=híbrido (ex.: "2,3")
        params["f_WT"] = fonte["modalidade"]
    if fonte.get("geo_id"):       # id de região do LinkedIn (opcional)
        params["geoId"] = fonte["geo_id"]
    so_brasil = fonte.get("so_brasil", True)
    maximo = busca.get("max_por_termo", 30)
    vagas = []
    for inicio in range(0, maximo, 25):
        params["start"] = inicio
        lote = parse_cards(_get(BUSCA, params))
        vagas += [v for v in lote if not so_brasil or no_brasil(v.local)]
        if len(lote) < 10:
            break
        pausa()
    return vagas[:maximo]


def parse_detalhe(html) -> str:
    soup = BeautifulSoup(html, "html.parser")
    desc = soup.select_one(".show-more-less-html__markup") or soup.select_one(".description__text")
    criterios = [li.get_text(" ", strip=True) for li in soup.select(".description__job-criteria-item")]
    return "\n".join(filter(None, [desc.get_text("\n", strip=True) if desc else "", *criterios]))


def detalhe(vaga_id: str) -> str:
    return parse_detalhe(_get(DETALHE.format(id=vaga_id.split(":", 1)[1])))
