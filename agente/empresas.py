"""Dossiê da empresa: o que ela faz, valores, cultura e como responder o fit cultural.

Só roda para vagas que você APROVOU (não para todas as coletadas) e fica salvo no banco,
então custa ~1 chamada de IA por empresa.
"""
import re
import threading
import time
from urllib.parse import quote_plus

import requests
from bs4 import BeautifulSoup

from .fontes.gupy import CABECALHO

VALIDADE_DIAS = 30

SISTEMA = """Você monta um dossiê curto sobre uma empresa para um candidato a estágio.
Use os TEXTOS fornecidos (página da vaga, página de carreiras, trechos de busca na web).
Pode completar com conhecimento geral, mas marque esses itens com "(conhecimento geral)". Não invente.

O fit cultural (ex.: teste da Gupy) costuma ter 4 polos:
- inovacao: mudança, flexibilidade, autonomia, criatividade, risco
- equipe: colaboração, união, pessoas, harmonia, confiança
- resultado: metas, lucro, clientes, competição, desempenho, "barra alta", accountability
- controle: processos, padronização, planejamento, estabilidade, regras
Ordene os 4 do que a empresa MAIS valoriza para o que menos valoriza, com base nas evidências.

Responda SOMENTE com JSON:
{
  "empresa": "nome",
  "o_que_faz": "1-2 frases",
  "valores": ["valores/cultura declarados pela empresa"],
  "cultura": "2-3 frases sobre o jeito de trabalhar",
  "perfil_buscado": ["traços que valorizam em candidatos"],
  "ordem_fit_cultural": ["inovacao", "equipe", "resultado", "controle"],
  "justificativa_ordem": "1 frase citando a evidência",
  "dicas_entrevista": ["2-4 dicas específicas para esta empresa"],
  "confianca": "alta | media | baixa"
}"""


def _texto_url(url, limite=6000):
    try:
        r = requests.get(url, headers=CABECALHO, timeout=20)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        for tag in soup(["script", "style", "noscript", "svg"]):
            tag.decompose()
        return re.sub(r"\n{2,}", "\n", soup.get_text("\n", strip=True))[:limite]
    except Exception:
        return ""


def _pagina_carreiras(url_vaga):
    """Vagas da Gupy ficam em empresa.gupy.io/...: a raiz é a página de carreiras ('Sobre nós', cultura)."""
    m = re.match(r"(https?://[a-z0-9-]+\.gupy\.io)/", url_vaga or "")
    return _texto_url(m.group(1) + "/") if m else ""


def _busca_web(empresa, limite=8):
    """Trechos de resultados de busca (DuckDuckGo HTML, sem chave). Melhor esforço: falhou, segue sem."""
    try:
        q = quote_plus(f"{empresa} cultura valores empresa trabalhar")
        r = requests.get(f"https://html.duckduckgo.com/html/?q={q}", headers=CABECALHO, timeout=20)
        soup = BeautifulSoup(r.text, "html.parser")
        itens = []
        for res in soup.select(".result")[:limite]:
            titulo = res.select_one(".result__title")
            trecho = res.select_one(".result__snippet")
            if trecho:
                itens.append(f"- {titulo.get_text(' ', strip=True) if titulo else ''}: {trecho.get_text(' ', strip=True)}")
        return "\n".join(itens)
    except Exception:
        return ""


def pesquisar(llm, vaga, licoes: str = "") -> dict:
    empresa = vaga["empresa"] or "?"
    partes = [f"<vaga>\n{vaga['titulo']} — {empresa}\n{(vaga['descricao'] or '')[:4000]}\n</vaga>"]
    carreiras = _pagina_carreiras(vaga["url"])
    if carreiras:
        partes.append(f"<pagina_carreiras>\n{carreiras}\n</pagina_carreiras>")
    busca = _busca_web(empresa)
    if busca:
        partes.append(f"<busca_web>\n{busca}\n</busca_web>")
    if licoes:
        partes.append(f"{licoes}\nSe alguma lição vale para esta empresa ou empresas parecidas, aplique na ordem do fit cultural.")
    dossie = llm.json(llm.modelo_triagem, SISTEMA, f"Empresa: {empresa}\n\n" + "\n\n".join(partes), max_tokens=1500)
    dossie["fontes"] = ["vaga"] + (["carreiras"] if carreiras else []) + (["busca"] if busca else [])
    return dossie


def garantir(banco, llm, vaga, forcar=False, licoes=""):
    """Pesquisa a empresa da vaga se ainda não tem dossiê (ou se está velho). Devolve o dossiê."""
    nome = vaga["empresa"]
    if not nome:
        return None
    atual = banco.empresa(nome)
    if atual and not forcar and time.time() - atual.get("_atualizada_em", 0) < VALIDADE_DIAS * 86400:
        return atual
    dossie = pesquisar(llm, vaga, licoes)
    banco.salvar_empresa(nome, dossie)
    return dossie


def em_segundo_plano(cfg, vaga_id, forcar=False):
    """Usado pelo painel: pesquisa sem travar a página (conexão própria com o banco)."""
    def tarefa():
        from .db import Banco
        from .llm import LLM
        try:
            banco = Banco(cfg.caminho("banco", "dados/vagas.db"))
            v = banco.get(vaga_id)
            if v:
                from .aprendizado import para_prompt
                garantir(banco, LLM(cfg.get("llm", {})), v, forcar, para_prompt(cfg))
        except BaseException as e:  # SystemExit (sem chave) inclusive: não derruba o painel
            print(f"  (não consegui pesquisar a empresa: {e})")
    threading.Thread(target=tarefa, daemon=True).start()


def resumo_curto(d: dict) -> str:
    """Texto compacto do dossiê pra mandar junto com o print no assistente de tela."""
    if not d:
        return ""
    return (f"{d.get('empresa')}: {d.get('o_que_faz', '')}\n"
            f"Valores: {', '.join(d.get('valores', [])[:6])}\n"
            f"Cultura: {d.get('cultura', '')}\n"
            f"Perfil buscado: {', '.join(d.get('perfil_buscado', [])[:6])}\n"
            f"Ordem fit cultural: {' > '.join(d.get('ordem_fit_cultural', []))} ({d.get('justificativa_ordem', '')})")
