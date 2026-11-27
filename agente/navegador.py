import sys
import threading
import time

from playwright.sync_api import sync_playwright


class Navegador:
    """Chrome com perfil persistente: você faz login uma vez (comando `login`) e ele lembra."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.opts = cfg.get("navegador", {})

    def __enter__(self):
        self.pw = sync_playwright().start()
        args = dict(
            user_data_dir=str(self.cfg.caminho("pasta_perfil_navegador", "dados/navegador")),
            headless=self.opts.get("headless", False),
            viewport=None,
            locale="pt-BR",
            args=["--disable-blink-features=AutomationControlled", "--start-maximized"],
            # sem a barra "controlado por software de teste": o login com Google recusa navegador automatizado
            ignore_default_args=["--enable-automation"],
            # sem o aviso "--no-sandbox" (que também atrapalha o login do Google); no Windows é o normal do Chrome
            chromium_sandbox=self.opts.get("sandbox", sys.platform == "win32"),
        )
        if self.opts.get("canal"):  # "chrome" usa o Chrome instalado em vez do Chromium do Playwright
            args["channel"] = self.opts["canal"]
        self.ctx = self.pw.chromium.launch_persistent_context(**args)
        self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
        return self

    def __exit__(self, *_):
        try:
            self.ctx.close()
        finally:
            self.pw.stop()

    def ativa(self):
        """Aba mais recente (a candidatura às vezes abre em nova aba)."""
        abertas = [p for p in self.ctx.pages if not p.is_closed()]
        return abertas[-1] if abertas else self.ctx.new_page()

    def esperar_input(self, perguntar):
        """Espera você responder no terminal SEM travar o navegador.

        O Playwright só atende o navegador quando o Python está livre; se ficar parado num input(),
        janelas novas (login com Google, "Candidatar" em outra aba) ficam em branco ("Debugger pausado").
        Aqui o input roda em outra thread e o navegador continua sendo atendido.
        """
        resposta = {}
        t = threading.Thread(target=lambda: resposta.setdefault("r", perguntar()), daemon=True)
        t.start()
        while t.is_alive():
            try:
                abertas = [p for p in self.ctx.pages if not p.is_closed()]
            except Exception:
                abertas = []
            if not abertas:  # você fechou o navegador
                return None
            try:
                abertas[-1].wait_for_timeout(200)
            except Exception:
                time.sleep(0.2)
        return resposta.get("r")

    def abrir(self, url, espera_ms=2500):
        self.page.goto(url, wait_until="domcontentloaded", timeout=45000)
        self.page.wait_for_timeout(espera_ms)
        return self.page

    def texto(self, url) -> str:
        p = self.abrir(url)
        return p.inner_text("body")[:12000]
