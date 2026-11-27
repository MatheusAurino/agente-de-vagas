"""Aprender com os erros: cada resultado (nota de teste, reprovação, entrevista...) vira uma lição curta
em aprendizados.yaml. As lições entram no assistente de tela, no dossiê das empresas e na triagem.

O arquivo é seu: dá pra ler, editar e apagar lições à mão.
"""
import time

import yaml

SISTEMA = """Você ajuda um candidato a estágio a aprender com o resultado de uma etapa de seleção.
Recebe: o resultado que ele relatou, a empresa, o dossiê da empresa (se houver) e o que foi sugerido/feito.
Extraia UMA lição prática e acionável para as próximas candidaturas. Seja honesto: se o resultado foi bom,
a lição é o que repetir; se foi ruim, o que mudar. Não invente fatos.
Responda SOMENTE com JSON:
{"etapa": "ex.: fit cultural, triagem de currículo, entrevista, teste técnico",
 "licao": "1-2 frases, regra concreta (ex.: 'Em consultorias com cultura de barra alta, colocar Resultado em 2º no fit cultural')",
 "vale_para": "esta empresa | empresas parecidas (diga o tipo) | todas"}"""


def _caminho(cfg):
    return cfg.caminho("aprendizados", "aprendizados.yaml")


def carregar(cfg) -> list[dict]:
    p = _caminho(cfg)
    if not p.exists():
        return []
    return yaml.safe_load(p.read_text(encoding="utf-8")) or []


def salvar(cfg, itens):
    cab = ("# Lições que o agente aprendeu com seus resultados. Pode editar ou apagar à vontade.\n"
           "# Elas entram no assistente de tela, no dossiê das empresas e na nota das vagas.\n")
    _caminho(cfg).write_text(cab + yaml.safe_dump(itens, allow_unicode=True, sort_keys=False, width=110),
                             encoding="utf-8")


def registrar(cfg, llm, resultado: str, empresa: str = "", dossie: dict | None = None, contexto: str = "") -> dict:
    usuario = (f"Empresa: {empresa or '(não informada)'}\nResultado relatado: {resultado}\n\n"
               f"Dossiê: {dossie or '(sem dossiê)'}\n\nO que foi sugerido/feito: {contexto or '(não informado)'}")
    r = llm.json(llm.modelo_triagem, SISTEMA, usuario, max_tokens=500)
    item = {"data": time.strftime("%Y-%m-%d"), "empresa": empresa or None, "etapa": r.get("etapa"),
            "resultado": resultado, "licao": r.get("licao"), "vale_para": r.get("vale_para")}
    itens = carregar(cfg)
    itens.append(item)
    salvar(cfg, itens)
    return item


def para_prompt(cfg, limite=15) -> str:
    """As lições mais recentes, em texto curto, pra colar nos prompts."""
    itens = [i for i in carregar(cfg) if i.get("licao")][-limite:]
    if not itens:
        return ""
    linhas = [f"- [{i.get('empresa') or 'geral'} · {i.get('etapa') or '?'} · vale para: {i.get('vale_para') or '?'}] "
              f"{i['licao']} (resultado: {i.get('resultado')})" for i in itens]
    return "<aprendizados_anteriores>\n" + "\n".join(linhas) + "\n</aprendizados_anteriores>"
