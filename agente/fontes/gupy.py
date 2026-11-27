"""Gupy: API pública do portal de vagas (sem login, sem navegador)."""
import re

import requests
from bs4 import BeautifulSoup

from ..db import Vaga, normalizar

# A Gupy desligou portal.api.gupy.io e employability-portal.gupy.io em out/2026.
# O endereço atual é o que o próprio portal usa (interno, pode mudar de novo).
APIS = [
    "https://portal.gupy.io/api/job-search/jobs?jobName={termo}&offset={offset}&limit={limite}",
]
MAX_PAGINAS = 6
CABECALHO = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}


def html_para_texto(html):
    return BeautifulSoup(html or "", "html.parser").get_text("\n", strip=True)


def _pagina(termo, offset, limite):
    erros = []
    for api in APIS:
        try:
            r = requests.get(api.format(termo=requests.utils.quote(termo), offset=offset, limite=limite),
                             headers={**CABECALHO, "Accept": "application/json"}, timeout=20)
            r.raise_for_status()
            return r.json().get("data", [])
        except Exception as e:  # tenta o próximo endpoint
            erros.append(f"{api.split('?')[0]} -> {e.__class__.__name__}: {str(e)[:120]}")
    raise RuntimeError("Gupy indisponível (a API pode ter mudado de endereço):\n  " + "\n  ".join(erros))


def _empresa(j):
    if j.get("careerPageName") or j.get("companyName"):
        return j.get("careerPageName") or j.get("companyName")
    m = re.match(r"https?://([a-z0-9-]+)\.gupy\.io", j.get("jobUrl") or "")
    return m.group(1) if m else None


def _velha(publicada, max_dias):
    from datetime import date
    if not publicada or not max_dias:
        return False
    try:
        return (date.today() - date.fromisoformat(str(publicada)[:10])).days > max_dias
    except ValueError:
        return False


def _remoto(j):
    return bool(j.get("isRemoteWork")) or "remot" in str(j.get("workplaceType", "")).lower()


def _local_ok(j, estados, remoto_ok, so_remoto=False):
    remoto = _remoto(j)
    if remoto:
        return remoto_ok
    if so_remoto:
        return False
    if not estados:
        return True
    uf = normalizar(j.get("state"))
    return any(normalizar(e) == uf for e in estados)


def buscar(termo, fonte: dict, busca: dict) -> list[Vaga]:
    tipos = fonte.get("tipos") or []
    estados = fonte.get("estados") or []
    maximo = busca.get("max_por_termo", 30)
    vagas, offset = [], 0
    for _ in range(MAX_PAGINAS):
        if len(vagas) >= maximo:
            break
        dados = _pagina(termo, offset, 50)
        if not dados:
            break
        for j in dados:
            # tipo da Gupy (ex.: vacancy_type_internship); também aceita "estágio" no título por garantia
            tipo, nome = str(j.get("type", "")).lower(), normalizar(j.get("name"))
            if tipos and not any(t.lower() in tipo for t in tipos) and not (
                    "internship" in tipos and ("estagi" in nome or "intern" in nome)):
                continue
            if not _local_ok(j, estados, busca.get("remoto_ok", True), busca.get("so_remoto", False)):
                continue
            if _velha(j.get("publishedDate"), fonte.get("max_dias", 90)):
                continue  # banco de talentos antigo / vaga esquecida
            local = "Remoto" if _remoto(j) else ", ".join(x for x in (j.get("city"), j.get("state")) if x)
            vagas.append(Vaga(
                id=f"gupy:{j['id']}",
                fonte="gupy",
                titulo=j.get("name") or "",
                empresa=_empresa(j),
                local=local or None,
                url=j.get("jobUrl") or "",
                descricao=html_para_texto(j.get("description")),
                publicada=j.get("publishedDate"),
            ))
        offset += 50
        if len(dados) < 50:
            break
    return vagas[:maximo]
