import os
import random
import time
from pathlib import Path

import yaml
from dotenv import load_dotenv


class Config(dict):
    """config.yaml + caminhos resolvidos a partir da pasta do projeto."""

    def __init__(self, caminho="config.yaml"):
        caminho = Path(caminho)
        if not caminho.exists():
            raise SystemExit(f"Não achei {caminho}. Copie config.example.yaml para config.yaml e ajuste.")
        self.raiz = caminho.resolve().parent
        load_dotenv(self.raiz / ".env")
        super().__init__(yaml.safe_load(caminho.read_text(encoding="utf-8")) or {})

    def caminho(self, chave, padrao):
        return self.raiz / self.get(chave, padrao)

    @property
    def perfil(self) -> str:
        return self.caminho("perfil", "perfil.md").read_text(encoding="utf-8")

    @property
    def respostas(self) -> str:
        p = self.caminho("respostas", "respostas.yaml")
        return p.read_text(encoding="utf-8") if p.exists() else ""

    @property
    def curriculo(self) -> str | None:
        if not self.get("curriculo_pdf"):
            return None
        p = self.caminho("curriculo_pdf", "")
        return str(p) if p.exists() else None

    def pausa(self):
        a, b = self.get("navegador", {}).get("pausa_segundos", [2, 5])
        time.sleep(random.uniform(a, b))
