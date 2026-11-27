"""Candidatura assistida: o agente abre a vaga, clica em 'Candidatar' e preenche os campos com IA.
Quem revisa e clica no botão final de ENVIAR é sempre você."""
import json
import re
from pathlib import Path

from rich.console import Console
from rich.prompt import Prompt
from rich.table import Table

from .db import normalizar

console = Console()
JS_CAMPOS = (Path(__file__).parent / "campos.js").read_text(encoding="utf-8")
BOTAO_CANDIDATAR = re.compile(
    r"candidatura simplificada|easy apply|quero me candidatar|candidatar|candidate-se|inscreva-se|inscrever|aplicar|apply",
    re.I,
)

SISTEMA = """Você preenche formulários de candidatura a vagas em nome do candidato.
Regras:
- Use APENAS informações do PERFIL e das RESPOSTAS PADRÃO. Nunca invente dados (documentos, datas,
  notas, certificações, experiências). Se a informação não existir, devolva null.
- select/radio: devolva exatamente o texto de UMA das opções listadas.
- checkbox: true ou false (true para aceitar termos/LGPD/política de privacidade, ou quando o perfil confirmar).
- date: formato AAAA-MM-DD.
- file: devolva "CURRICULO" se o campo pede currículo/CV; senão null.
- Perguntas abertas (motivação, apresentação, "por que você..."): português, primeira pessoa, 3 a 5 frases,
  específicas para esta vaga e empresa, sem exagero nem clichê. Respeite o limite de caracteres ("max").
Responda SOMENTE com JSON: {"<idx>": valor, ...} incluindo todos os idx recebidos."""


def _casar(valor, opcoes):
    if valor is None:
        return None
    v = normalizar(str(valor))
    norm = [normalizar(o) for o in opcoes]
    for i, o in enumerate(norm):
        if o and o == v:
            return i
    for i, o in enumerate(norm):
        if o and (v in o or o in v):
            return i
    return None


def coletar_campos(page):
    campos, inicio = [], 0
    for fr in page.frames:
        try:
            lista = fr.evaluate(JS_CAMPOS, inicio)
        except Exception:
            continue  # frame de outro domínio/fechado
        for c in lista:
            c["_frame"] = fr
        campos += lista
        inicio += 1000
    return campos


def _aplicar(c, valor, curriculo):
    fr, t = c["_frame"], c["tipo"]
    alvo = fr.locator(f'[data-agente="{c["idx"]}"]')
    if t == "radio":
        j = _casar(valor, c["opcoes"])
        if j is None:
            return False
        fr.locator(f'[data-agente="{c["idx"]}-{j}"]').check(force=True, timeout=5000)
    elif t == "select":
        j = _casar(valor, c["opcoes"])
        if j is None:
            return False
        alvo.select_option(index=j, timeout=5000)
    elif t == "checkbox":
        if valor is True:
            alvo.check(force=True, timeout=5000)
        else:
            return False
    elif t == "file":
        if valor != "CURRICULO" or not curriculo:
            return False
        alvo.set_input_files(curriculo, timeout=5000)
    else:
        alvo.fill(str(valor), timeout=5000)
    return True


def preencher(page, llm, cfg, vaga) -> list[dict]:
    campos = [c for c in coletar_campos(page) if c.get("vazio")]
    if not campos:
        console.print("[yellow]Nenhum campo vazio nesta tela.[/] (se for um formulário customizado, preencha à mão)")
        return []
    pra_ia = [{k: v for k, v in c.items() if not k.startswith("_") and k != "vazio"} for c in campos]
    usuario = (
        f"<perfil>\n{cfg.perfil}\n</perfil>\n\n<respostas_padrao>\n{cfg.respostas}\n</respostas_padrao>\n\n"
        f"<vaga>\n{vaga['titulo']} — {vaga['empresa'] or ''}\n{(vaga['descricao'] or '')[:3000]}\n</vaga>\n\n"
        f"<campos>\n{json.dumps(pra_ia, ensure_ascii=False, indent=1)}\n</campos>"
    )
    respostas = llm.json(llm.modelo_respostas, SISTEMA, usuario, max_tokens=4000)

    tabela = Table("campo", "valor", "", show_lines=False)
    registro = []
    for c in campos:
        valor = respostas.get(str(c["idx"]))
        ok = False
        if valor is not None:
            try:
                ok = _aplicar(c, valor, cfg.curriculo)
            except Exception as e:
                console.print(f"[red]Falhou em '{c['rotulo'][:60]}': {e.__class__.__name__}[/]")
        marca = "[green]✓[/]" if ok else ("[red]PREENCHA[/]" if c.get("obrigatorio") else "[yellow]—[/]")
        tabela.add_row(c["rotulo"][:70], str(valor)[:90] if valor is not None else "", marca)
        registro.append({"campo": c["rotulo"][:120], "valor": valor, "ok": ok})
    console.print(tabela)
    return registro


def clicar_candidatar(nav):
    page = nav.ativa()
    antes = len(nav.ctx.pages)
    for papel in ("button", "link"):
        loc = page.get_by_role(papel, name=BOTAO_CANDIDATAR)
        for i in range(loc.count()):
            el = loc.nth(i)
            if el.is_visible():
                el.click()
                page.wait_for_timeout(3000)
                if len(nav.ctx.pages) > antes:
                    console.print("[cyan]A candidatura abriu em outra aba.[/]")
                return True
    console.print("[yellow]Não achei o botão de candidatura — clique você e depois use [p].[/]")
    return False


def rodar(nav, llm, cfg, banco, vagas):
    menu = "[p]reencher  [c]licar candidatar  [e]nviei  [s]pular  [r]ejeitar  [q]sair"
    for n, v in enumerate(vagas, 1):
        console.rule(f"[bold]{n}/{len(vagas)} · {v['titulo']} — {v['empresa'] or '?'}[/]")
        analise = json.loads(v["analise"] or "{}")
        console.print(f"Nota {v['nota']} · {v['fonte']} · {v['local'] or ''}\n{analise.get('motivo', '')}")
        try:
            from . import aprendizado, empresas
            d = empresas.garantir(banco, llm, v, licoes=aprendizado.para_prompt(cfg))
            if d:
                console.print(f"[cyan]Fit cultural de {v['empresa']}: {' > '.join(d.get('ordem_fit_cultural', []))}[/] "
                              "(use o assistente de tela no teste)")
        except Exception:
            pass
        nav.abrir(v["url"])
        if cfg.get("candidatura", {}).get("clicar_automatico", True):
            clicar_candidatar(nav)
        while True:
            op = nav.esperar_input(lambda: Prompt.ask(menu, choices=list("pcesrq"), default="p"))
            if op is None:  # navegador fechado
                return
            if op == "p":
                reg = preencher(nav.ativa(), llm, cfg, v)
                banco.registrar(v["id"], {"acao": "preencher", "campos": reg})
                console.print("Revise no navegador. Formulário em várias etapas? Avance e use [p] de novo.")
            elif op == "c":
                clicar_candidatar(nav)
            elif op == "e":
                banco.atualizar(v["id"], status="enviada")
                break
            elif op == "s":  # continua aprovada, aparece na próxima rodada
                break
            elif op == "r":
                banco.atualizar(v["id"], status="rejeitada")
                break
            else:
                return
