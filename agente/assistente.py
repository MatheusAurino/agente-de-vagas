"""Assistente de tela: janelinha sempre por cima + atalho Ctrl+Shift+Espaço.

Ao apertar, tira print do monitor onde está o mouse e pergunta à IA o que fazer naquela tela,
usando seu perfil, as respostas padrão e o dossiê da empresa.
"""
import io
import json
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk

from . import aprendizado, empresas

ATALHO = "<ctrl>+<shift>+<space>"
AUTO = "(detectar pela tela)"

SISTEMA = """Você ajuda o candidato durante candidaturas a estágio. Você recebe um PRINT da tela dele.
Diga, de forma direta e fácil de copiar, o que fazer NESTA tela:

- Formulário / perguntas sobre ele (dados, disponibilidade, pretensão...): dê a resposta pronta de cada
  campo usando SÓ o PERFIL e as RESPOSTAS PADRÃO. Nunca invente dados; se faltar, escreva "preencha você: <campo>".
- Teste de fit cultural / ranking / escolha de valores: dê a ordem ou opção recomendada para ESTA empresa
  usando o dossiê (ordem_fit_cultural e valores). Mantenha coerência entre perguntas.
- Pergunta aberta (motivação, "por que você", apresentação): escreva a resposta pronta, 3 a 5 frases,
  1ª pessoa, citando algo concreto da empresa e da experiência do candidato.
- Teste de conhecimento que vale nota (lógica, matemática, inglês, programação): NÃO dê a resposta.
  Diga só que é uma prova de habilidade e, no máximo, uma dica de como pensar.
- Outra tela (e-mail, lista de vagas, página da vaga): diga em 1-3 linhas qual o próximo passo.

Primeira linha sempre: "Empresa: <nome>" (a que você identificou na tela ou "não identificada").
Português, curto, sem enrolação. Use listas numeradas para ordens."""


def _dpi_aware():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


def _cursor():
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            pt = wintypes.POINT()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            return pt.x, pt.y
        except Exception:
            pass
    return None


def capturar_jpeg(max_lado=1600, qualidade=70) -> bytes:
    """Print do monitor onde está o mouse, reduzido (menos tokens)."""
    import mss
    from PIL import Image
    with mss.mss() as sct:
        monitores = sct.monitors[1:] or sct.monitors
        alvo = monitores[0]
        pos = _cursor()
        if pos:
            for m in monitores:
                if m["left"] <= pos[0] < m["left"] + m["width"] and m["top"] <= pos[1] < m["top"] + m["height"]:
                    alvo = m
                    break
        shot = sct.grab(alvo)
    img = Image.frombytes("RGB", shot.size, shot.rgb)
    img.thumbnail((max_lado, max_lado))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=qualidade)
    return buf.getvalue()


def montar_pergunta(cfg, dossies: dict, empresa_escolhida: str, extra: str) -> str:
    if empresa_escolhida != AUTO and empresa_escolhida in dossies:
        contexto = empresas.resumo_curto(dossies[empresa_escolhida])
    else:  # deixa a IA identificar pela tela entre as empresas que você aprovou
        contexto = "\n\n".join(empresas.resumo_curto(d) for d in list(dossies.values())[:8]) or "(nenhum dossiê salvo)"
    licoes = aprendizado.para_prompt(cfg)
    return (f"<perfil>\n{cfg.perfil}\n</perfil>\n\n<respostas_padrao>\n{cfg.respostas}\n</respostas_padrao>\n\n"
            f"<dossies_empresas>\n{contexto}\n</dossies_empresas>\n\n"
            + (f"{licoes}\nAplique essas lições (elas vêm de resultados reais do candidato).\n\n" if licoes else "")
            + (f"<pergunta_do_candidato>\n{extra}\n</pergunta_do_candidato>\n\n" if extra.strip() else "")
            + "O print da tela atual vai anexado.")


class Assistente:
    def __init__(self, cfg, banco, llm):
        self.cfg, self.banco, self.llm = cfg, banco, llm
        self.ocupado = False
        self.ultima = ""
        self.dossies = {r["nome"]: json.loads(r["dossie"]) for r in banco.empresas_recentes(20)}

        self.root = root = tk.Tk()
        root.title("Assistente de vagas")
        root.attributes("-topmost", True)
        largura, altura = 440, 620
        root.geometry(f"{largura}x{altura}+{root.winfo_screenwidth() - largura - 20}+{root.winfo_screenheight() - altura - 80}")

        topo = ttk.Frame(root, padding=8)
        topo.pack(fill="x")
        ttk.Label(topo, text="Empresa:").pack(side="left")
        self.empresa = ttk.Combobox(topo, values=[AUTO] + list(self.dossies), state="readonly",
                                    postcommand=self.recarregar)
        self.empresa.set(AUTO)
        self.empresa.pack(side="left", fill="x", expand=True, padx=6)

        meio = ttk.Frame(root, padding=(8, 0))
        meio.pack(fill="x")
        ttk.Label(meio, text="Pergunta extra (opcional):").pack(anchor="w")
        self.extra = ttk.Entry(meio)
        self.extra.pack(fill="x")
        self.botao = ttk.Button(meio, text="Ler tela agora  (Ctrl+Shift+Espaço)", command=self.ler)
        self.botao.pack(fill="x", pady=6)

        self.saida = tk.Text(root, wrap="word", font=("Segoe UI", 10), padx=8, pady=8)
        self.saida.pack(fill="both", expand=True, padx=8)
        aprender = ttk.Frame(root, padding=(8, 6, 8, 0))
        aprender.pack(fill="x")
        ttk.Label(aprender, text="Resultado de uma etapa (ex.: fit cultural 61/100, reprovei na entrevista):").pack(anchor="w")
        linha = ttk.Frame(aprender)
        linha.pack(fill="x")
        self.resultado = ttk.Entry(linha)
        self.resultado.pack(side="left", fill="x", expand=True)
        ttk.Button(linha, text="Aprender", command=self.aprender).pack(side="left", padx=(6, 0))

        rodape = ttk.Frame(root, padding=8)
        rodape.pack(fill="x")
        ttk.Button(rodape, text="Copiar resposta", command=self.copiar).pack(side="left")
        self.status = ttk.Label(rodape, text=f"{len(self.dossies)} dossiês de empresa carregados")
        self.status.pack(side="right")

        self.escrever("Abra a tela da candidatura e aperte Ctrl+Shift+Espaço (ou o botão).\n\n"
                      "O print é do monitor onde está o mouse. Esta janela some durante o print.")
        self._registrar_atalho()

    def _registrar_atalho(self):
        try:
            from pynput import keyboard
            self.hotkey = keyboard.GlobalHotKeys({ATALHO: lambda: self.root.after(0, self.ler)})
            self.hotkey.daemon = True
            self.hotkey.start()
        except Exception as e:
            self.status.config(text=f"atalho indisponível ({e.__class__.__name__}) — use o botão")

    def recarregar(self):
        """Pega dossiês novos (ex.: empresa que você acabou de aprovar no painel)."""
        self.dossies = {r["nome"]: json.loads(r["dossie"]) for r in self.banco.empresas_recentes(20)}
        self.empresa.config(values=[AUTO] + list(self.dossies))

    def escrever(self, texto):
        self.saida.delete("1.0", "end")
        self.saida.insert("1.0", texto)

    def copiar(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.saida.get("1.0", "end").strip())
        self.status.config(text="copiado!")

    def ler(self):
        if self.ocupado:
            return
        self.ocupado = True
        self.botao.config(state="disabled")
        self.status.config(text="tirando print...")
        self.root.withdraw()
        self.root.update()
        time.sleep(0.3)
        try:
            jpeg = capturar_jpeg()
        except Exception as e:
            self.root.deiconify()
            return self._fim(f"Não consegui tirar o print: {e}")
        self.root.deiconify()
        self.status.config(text="perguntando à IA...")
        self.recarregar()
        pergunta = montar_pergunta(self.cfg, self.dossies, self.empresa.get(), self.extra.get())

        def tarefa():
            try:
                t0 = time.time()
                r = self.llm.texto(self.llm.modelo_respostas, SISTEMA, pergunta, max_tokens=1500, imagem_jpeg=jpeg)
                self.root.after(0, lambda: self._fim(r.strip() or "(resposta vazia)", f"{time.time() - t0:.0f}s"))
            except BaseException as e:
                msg = f"Erro na IA: {e}"
                self.root.after(0, lambda: self._fim(msg))
        threading.Thread(target=tarefa, daemon=True).start()

    def aprender(self):
        texto = self.resultado.get().strip()
        if not texto or self.ocupado:
            return
        empresa = self.empresa.get()
        if empresa == AUTO:  # tenta achar a empresa na última resposta ("Empresa: X")
            empresa = next((l.split(":", 1)[1].strip() for l in self.ultima.splitlines() if l.lower().startswith("empresa:")), "")
        self.ocupado = True
        self.status.config(text="aprendendo...")

        def tarefa():
            try:
                item = aprendizado.registrar(self.cfg, self.llm, texto, empresa, self.dossies.get(empresa), self.ultima[:1500])
                msg = f"Lição salva ({item['vale_para']}):\n{item['licao']}\n\nVou usar isso nas próximas sugestões."
            except BaseException as e:
                msg = f"Não consegui salvar a lição: {e}"
            self.root.after(0, lambda: (self.resultado.delete(0, "end"), self._fim(msg)))
        threading.Thread(target=tarefa, daemon=True).start()

    def _fim(self, texto, tempo=""):
        if not texto.startswith(("Lição salva", "Erro", "Não consegui")):
            self.ultima = texto
        self.escrever(texto)
        self.ocupado = False
        self.botao.config(state="normal")
        self.status.config(text=f"pronto {tempo}".strip())

    def rodar(self):
        self.root.mainloop()


def abrir(cfg, banco, llm):
    _dpi_aware()
    Assistente(cfg, banco, llm).rodar()
