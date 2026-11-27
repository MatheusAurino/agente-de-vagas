import argparse
import json
import webbrowser

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

from . import aprendizado, candidatura, empresas, triagem
from .config import Config
from .db import STATUS, Banco
from .fontes import generico, gupy, linkedin
from .llm import LLM, CotaEsgotada
from .navegador import Navegador

console = Console()


class NavPreguicoso:
    """Só abre o Chrome se alguma etapa realmente precisar."""

    def __init__(self, cfg):
        self.cfg, self.nav = cfg, None

    def __call__(self):
        if self.nav is None:
            self.nav = Navegador(self.cfg).__enter__()
        return self.nav

    def fechar(self):
        if self.nav:
            self.nav.__exit__(None, None, None)


# ---------------------------------------------------------------- buscar
def cmd_buscar(cfg, banco, llm, args):
    busca, fontes = cfg.get("busca", {}), cfg.get("fontes", {})
    so = set(args.fonte or [])
    quer = lambda nome: not so or nome in so
    nav = NavPreguicoso(cfg)
    novas = 0
    try:
        for n_termo, termo in enumerate(busca.get("termos", [])):
            coletores = []
            if fontes.get("gupy", {}).get("ativo") and quer("gupy"):
                coletores.append(("gupy", lambda t=termo: gupy.buscar(t, fontes["gupy"], busca)))
            if fontes.get("linkedin", {}).get("ativo") and quer("linkedin"):
                coletores.append(("linkedin", lambda t=termo: linkedin.buscar(t, fontes["linkedin"], busca, cfg.pausa)))
            for f in fontes.get("genericas", []):
                # por_termo: false = URL fixa (sem {termo}); roda só uma vez por busca
                if f.get("ativo", True) and quer(f["nome"]) and (f.get("por_termo", True) or n_termo == 0):
                    coletores.append((f["nome"], lambda t=termo, f=f: generico.buscar(nav(), llm, f, t, busca)))
            for nome, coletar in coletores:
                try:
                    achadas = coletar()
                except Exception as e:
                    console.print(f"[red]{nome} · '{termo}': {e}[/]")
                    continue
                n = sum(banco.inserir(v) for v in achadas)
                novas += n
                console.print(f"{nome:>10} · {termo}: {len(achadas)} achadas, [bold]{n} novas[/]")
                cfg.pausa()

        if not args.sem_triagem:
            triar(cfg, banco, llm, nav)
    finally:
        nav.fechar()
    console.print(f"\n[bold green]{novas} vagas novas.[/] Rode [bold]python -m agente revisar[/].")


def limpar(cfg, banco):
    """Tira da lista o que não interessa: título fora da área e nota abaixo de `nota_descarte`."""
    busca = cfg.get("busca", {})
    area = busca.get("titulo_precisa_ter", [])
    estagio = busca.get("titulo_de_estagio", []) if busca.get("so_estagio") else []
    descarte = busca.get("nota_descarte", 40)
    n = 0
    for v in banco.por_status("nova", "triada"):
        if not triagem.titulo_da_area(v["titulo"] or "", area):
            banco.atualizar(v["id"], status="descartada", analise={"motivo": "título fora da área"})
            n += 1
        elif v["status"] == "nova" and not triagem.titulo_da_area(v["titulo"] or "", estagio):
            banco.atualizar(v["id"], status="descartada", analise={"motivo": "não é estágio"})
            n += 1
        elif v["status"] == "triada" and v["nota"] is not None and v["nota"] < descarte:
            banco.atualizar(v["id"], status="descartada")
            n += 1
    if n:
        console.print(f"[dim]{n} vagas descartadas (fora da área, não é estágio ou nota < {descarte}).[/]")


def triar(cfg, banco, llm, nav):
    busca = cfg.get("busca", {})
    limpar(cfg, banco)
    pendentes = banco.por_status("nova")
    if not pendentes:
        return
    perfil = cfg.perfil
    licoes = aprendizado.para_prompt(cfg)
    console.print(f"\nTriando {len(pendentes)} vagas com IA...")
    erros_seguidos = 0
    for v in pendentes:
        if erros_seguidos >= 3:
            console.print("[red]3 erros seguidos na IA — parei a triagem. As vagas ficam salvas e são triadas na próxima busca.[/]")
            break
        if triagem.excluida_por_titulo(v["titulo"], busca.get("excluir_titulo", [])):
            banco.atualizar(v["id"], status="descartada", analise={"motivo": "título na lista de exclusão"})
            continue
        try:
            if not v["descricao"]:
                desc = linkedin.detalhe(v["id"]) if v["fonte"] == "linkedin" else nav().texto(v["url"])
                banco.atualizar(v["id"], descricao=desc)
                v = banco.get(v["id"])
                cfg.pausa()
            r = triagem.avaliar(llm, perfil, v, licoes)
        except CotaEsgotada as e:
            console.print(f"[yellow]Parei a triagem: {e}[/]")
            break
        except Exception as e:
            erros_seguidos += 1
            console.print(f"[red]Erro triando {v['id']}: {str(e)[:300]}[/]")
            continue
        erros_seguidos = 0
        if not r.get("vaga_valida", True):
            banco.atualizar(v["id"], status="descartada", nota=0, analise=r)
            continue
        extra = {}
        for campo in ("titulo", "empresa", "local"):
            if r.get(campo) and (v["fonte"] not in ("gupy", "linkedin") or not v[campo]):
                extra[campo] = r[campo]
        status = "triada" if r["nota"] >= busca.get("nota_descarte", 40) else "descartada"
        banco.atualizar(v["id"], status=status, nota=r["nota"], analise=r, **extra)
        cor = "green" if r["nota"] >= busca.get("nota_minima", 65) else "dim"
        console.print(f"[{cor}]{r['nota']:>3}  {r.get('titulo') or v['titulo']} — {r.get('empresa') or v['empresa'] or '?'}[/]")


def cmd_triar(cfg, banco, llm, args):
    nav = NavPreguicoso(cfg)
    try:
        triar(cfg, banco, llm, nav)
    finally:
        nav.fechar()


# ---------------------------------------------------------------- revisar
def cmd_revisar(cfg, banco, llm, args):
    minimo = None if args.todas else cfg.get("busca", {}).get("nota_minima", 65)
    vagas = banco.por_status("triada", nota_min=minimo)
    if not vagas:
        console.print("Nada pra revisar. Rode [bold]buscar[/] primeiro (ou use --todas).")
        return
    for n, v in enumerate(vagas, 1):
        a = json.loads(v["analise"] or "{}")
        corpo = (
            f"[bold]{v['empresa'] or '?'}[/] · {v['local'] or '?'} · {a.get('modalidade') or ''} · {v['fonte']}\n"
            f"{v['url']}\n\n{a.get('motivo', '')}\n"
            + "".join(f"\n[green]+[/] {p}" for p in a.get("pontos_fortes", []))
            + "".join(f"\n[red]![/] {p}" for p in a.get("alertas", []))
        )
        console.print(Panel(corpo, title=f"{n}/{len(vagas)} · nota {v['nota']} · {v['titulo']}"))
        while True:
            op = Prompt.ask("[a]provar  [r]ejeitar  [d]escrição  [o]abrir no navegador  [p]ular  [q]sair",
                            choices=list("ardopq"), default="a")
            if op == "d":
                console.print((v["descricao"] or "")[:4000])
            elif op == "o":
                webbrowser.open(v["url"])
            else:
                break
        if op == "q":
            break
        if op in "ar":
            banco.atualizar(v["id"], status="aprovada" if op == "a" else "rejeitada")
    console.print(f"\nAprovadas na fila: {len(banco.por_status('aprovada'))}. Rode [bold]python -m agente aplicar[/].")


# ---------------------------------------------------------------- aplicar
def cmd_aplicar(cfg, banco, llm, args):
    vagas = [banco.get(args.id)] if args.id else banco.por_status("aprovada")
    vagas = [v for v in vagas if v]
    if not vagas:
        console.print("Nenhuma vaga aprovada. Rode [bold]revisar[/] primeiro.")
        return
    with Navegador(cfg) as nav:
        candidatura.rodar(nav, llm, cfg, banco, vagas)


# ---------------------------------------------------------------- login / listar
def cmd_login(cfg, banco, llm, args):
    with Navegador(cfg) as nav:
        for i, url in enumerate(cfg.get("login_urls", [])):
            p = nav.page if i == 0 else nav.ctx.new_page()
            try:
                p.goto(url, wait_until="domcontentloaded", timeout=45000)
            except Exception as e:
                console.print(f"[yellow]{url}: {e}[/]")
        console.print("Faça login em cada aba (pode usar 'Continuar com o Google').\n"
                      "Quando terminar, aperte [bold]Enter[/] aqui ou feche o navegador.")
        nav.esperar_input(lambda: input())
        console.print("[green]Login salvo.[/] Não precisa fazer de novo.")


def cmd_painel(cfg, banco, llm, args):
    from .painel import servir
    servir(cfg, banco, args.porta)


def cmd_empresas(cfg, banco, llm, args):
    """Monta o dossiê das empresas das vagas aprovadas/enviadas que ainda não têm."""
    vistas = set()
    for v in banco.por_status("aprovada", "enviada"):
        if not v["empresa"] or v["empresa"] in vistas:
            continue
        vistas.add(v["empresa"])
        try:
            d = empresas.garantir(banco, llm, v, forcar=args.atualizar, licoes=aprendizado.para_prompt(cfg))
            console.print(f"[green]✓[/] {v['empresa']}: fit cultural {' > '.join(d.get('ordem_fit_cultural', []))}")
        except CotaEsgotada as e:
            console.print(f"[yellow]{e}[/]")
            break
        except Exception as e:
            console.print(f"[red]{v['empresa']}: {e}[/]")
    if not vistas:
        console.print("Nenhuma vaga aprovada ainda. Aprove no painel ou no `revisar`.")


def cmd_aprender(cfg, banco, llm, args):
    """Sem texto: lista as lições. Com texto: registra um resultado e tira uma lição."""
    if not args.resultado:
        itens = aprendizado.carregar(cfg)
        for i in itens:
            console.print(f"[dim]{i.get('data')}[/] [bold]{i.get('empresa') or 'geral'}[/] · {i.get('etapa')}: {i.get('licao')}")
        if not itens:
            console.print('Nenhuma lição ainda. Ex.: python -m agente aprender "fit cultural 61/100" --empresa "Empresa X"')
        return
    d = banco.empresa(args.empresa) if args.empresa else None
    item = aprendizado.registrar(cfg, llm, " ".join(args.resultado), args.empresa or "", d)
    console.print(f"[green]Lição salva:[/] {item['licao']}  [dim](vale para: {item['vale_para']})[/]")


def cmd_andamento(cfg, banco, llm, args):
    """Entra (logado) na Gupy e no LinkedIn e atualiza etapa/status das suas candidaturas."""
    from . import andamento
    sites = tuple(args.site) if args.site else ("gupy", "linkedin")
    console.print(f"Lendo suas candidaturas em: {', '.join(sites)} (o navegador vai abrir)...")
    with Navegador(cfg) as nav:
        andamento.sincronizar(cfg, banco, llm, nav, sites, avisar=console.print)
    console.print("Pronto. Veja na aba [bold]Candidaturas[/] do painel.")


def cmd_perfil(cfg, banco, llm, args):
    """Monta o perfil.md a partir do curriculo.pdf."""
    from . import perfil_auto
    console.print("Lendo o currículo e montando o perfil...")
    caminho, faltam = perfil_auto.gerar(cfg, llm)
    console.print(f"[green]Pronto:[/] {caminho}")
    if faltam:
        console.print(f"[yellow]Ficaram {faltam} campos PREENCHER[/] (o que não estava no currículo). "
                      "Abra o perfil.md e complete — principalmente 'O que procuro'.")
    console.print("Depois confira também o respostas.yaml (pretensão de bolsa, CNH, inglês...).")


def cmd_assistente(cfg, banco, llm, args):
    from .assistente import abrir
    abrir(cfg, banco, llm)


def cmd_listar(cfg, banco, llm, args):
    console.print(banco.contagem())
    if args.status:
        t = Table("nota", "título", "empresa", "fonte", "id")
        for v in banco.por_status(args.status):
            t.add_row(str(v["nota"] or ""), (v["titulo"] or "")[:60], (v["empresa"] or "")[:30], v["fonte"], v["id"])
        console.print(t)


def main():
    ap = argparse.ArgumentParser(prog="python -m agente", description="Agente que procura vagas e ajuda a se candidatar.")
    ap.add_argument("--config", default="config.yaml")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("login", help="abre o navegador pra você logar nos sites (uma vez)")
    b = sub.add_parser("buscar", help="coleta vagas novas e dá nota com IA")
    b.add_argument("--fonte", action="append", help="só esta fonte (pode repetir)")
    b.add_argument("--sem-triagem", action="store_true")
    sub.add_parser("triar", help="dá nota às vagas já coletadas que ainda estão sem nota")
    r = sub.add_parser("revisar", help="aprova/rejeita as vagas triadas")
    r.add_argument("--todas", action="store_true", help="inclui as abaixo da nota mínima")
    a = sub.add_parser("aplicar", help="candidatura assistida nas aprovadas")
    a.add_argument("--id")
    l = sub.add_parser("listar", help="resumo do banco")
    l.add_argument("--status", choices=STATUS)
    em = sub.add_parser("empresas", help="pesquisa as empresas das vagas aprovadas (dossiê)")
    em.add_argument("--atualizar", action="store_true", help="refaz mesmo os que já existem")
    ap_ = sub.add_parser("aprender", help="registra um resultado (ex.: nota de teste) e tira uma lição")
    ap_.add_argument("resultado", nargs="*", help='ex.: "fit cultural 61/100"')
    ap_.add_argument("--empresa")
    an = sub.add_parser("andamento", help="atualiza etapa/status das candidaturas (Gupy + LinkedIn)")
    an.add_argument("--site", action="append", choices=["gupy", "linkedin"])
    sub.add_parser("perfil", help="gera o perfil.md a partir do curriculo.pdf")
    sub.add_parser("assistente", help="janela que lê sua tela (Ctrl+Shift+Espaço) e sugere o que fazer")
    pn = sub.add_parser("painel", help="painel web pra ver/aprovar vagas pelo celular")
    pn.add_argument("--porta", type=int, default=8000)
    args = ap.parse_args()

    cfg = Config(args.config)
    banco = Banco(cfg.caminho("banco", "dados/vagas.db"))
    llm = LLM(cfg.get("llm", {})) if args.cmd in ("buscar", "triar", "aplicar", "empresas", "assistente", "aprender", "andamento", "perfil") else None  # painel/login não usam IA
    {"login": cmd_login, "buscar": cmd_buscar, "triar": cmd_triar, "empresas": cmd_empresas, "aprender": cmd_aprender, "andamento": cmd_andamento, "perfil": cmd_perfil, "assistente": cmd_assistente, "revisar": cmd_revisar,
     "aplicar": cmd_aplicar, "listar": cmd_listar, "painel": cmd_painel}[args.cmd](cfg, banco, llm, args)
