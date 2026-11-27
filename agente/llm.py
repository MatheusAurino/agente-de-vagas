"""Cliente de IA. Padrão: Gemini (plano grátis). Também aceita Groq (grátis), Ollama (local) e Claude.

Gemini, Groq e Ollama falam o formato da API da OpenAI, então é um cliente só.
"""
import base64
import json
import os
import re
import time

import requests

PROVEDORES = {
    "gemini": ("https://generativelanguage.googleapis.com/v1beta/openai", "GEMINI_API_KEY", 6.5),
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", 2.5),
    "ollama": ("http://localhost:11434/v1", None, 0),
}
ONDE_PEGAR = {
    "GEMINI_API_KEY": "aistudio.google.com/apikey (grátis, sem cartão)",
    "GROQ_API_KEY": "console.groq.com/keys (grátis, sem cartão)",
    "ANTHROPIC_API_KEY": "console.anthropic.com (pago)",
}


def extrair_json(txt: str):
    """Pega o primeiro objeto/lista JSON da resposta, mesmo com texto ou ``` em volta."""
    bloco = re.search(r"```(?:json)?\s*(.*?)```", txt, re.S)
    if bloco:
        txt = bloco.group(1)
    inicios = [p for p in (txt.find("{"), txt.find("[")) if p != -1]
    if not inicios:
        raise ValueError(f"Resposta sem JSON: {txt[:200]}")
    obj, _ = json.JSONDecoder().raw_decode(txt[min(inicios):])
    return obj


def _exigir_chave(var):
    chave = os.getenv(var)
    if not chave or chave.startswith("cole-"):
        raise SystemExit(f"Defina {var} no arquivo .env — pegue em {ONDE_PEGAR.get(var, var)}")
    return chave


class CotaEsgotada(Exception):
    """A cota do dia acabou: não adianta insistir."""


class LLM:
    def __init__(self, cfg: dict):
        self.provedor = cfg.get("provedor", "gemini")
        self.modelo_triagem = cfg.get("modelo_triagem", "gemini-3.5-flash-lite")
        self.modelo_respostas = cfg.get("modelo_respostas", "gemini-3.5-flash")
        self._ultima = 0.0
        self._trocas = {}  # modelo pedido -> modelo que funcionou
        self._esforco = {}  # modelo -> reasoning_effort aceito ("none", "low" ou None)
        self._min_tokens = {}  # modelo -> max_tokens que já se mostrou necessário
        if self.provedor == "anthropic":
            import anthropic  # opcional: pip install anthropic
            _exigir_chave("ANTHROPIC_API_KEY")
            self.cliente = anthropic.Anthropic()
            self.intervalo = cfg.get("intervalo_segundos", 0)
            return
        if self.provedor not in PROVEDORES:
            raise SystemExit(f"provedor '{self.provedor}' desconhecido. Use: gemini, groq, ollama ou anthropic.")
        base, var, intervalo = PROVEDORES[self.provedor]
        self.base = cfg.get("url_base", base).rstrip("/")
        self.chave = _exigir_chave(var) if var else "ollama"
        # plano grátis tem limite de pedidos por minuto: espera entre chamadas
        self.intervalo = cfg.get("intervalo_segundos", intervalo)

    def _esperar_vez(self):
        falta = self.intervalo - (time.time() - self._ultima)
        if falta > 0:
            time.sleep(falta)
        self._ultima = time.time()

    def json(self, modelo, sistema, usuario, max_tokens=1500):
        return extrair_json(self.texto(modelo, sistema, usuario, max_tokens, como_json=True))

    def texto(self, modelo, sistema, usuario, max_tokens=1500, imagem_jpeg: bytes | None = None, como_json=False):
        """Resposta em texto livre. `imagem_jpeg` manda um print junto (modelos com visão)."""
        self._esperar_vez()
        conteudo = usuario
        if imagem_jpeg is not None:
            b64 = base64.b64encode(imagem_jpeg).decode()
            if self.provedor == "anthropic":
                conteudo = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                            {"type": "text", "text": usuario}]
            else:
                conteudo = [{"type": "text", "text": usuario},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}]
        if self.provedor == "anthropic":
            r = self.cliente.messages.create(model=modelo, max_tokens=max_tokens, system=sistema,
                                             messages=[{"role": "user", "content": conteudo}])
            return "".join(b.text for b in r.content if b.type == "text")
        return self._chat(modelo, sistema, conteudo, max_tokens, como_json)

    def _chat(self, modelo, sistema, usuario, max_tokens, como_json=True):
        corpo = {
            "model": modelo,
            "messages": [{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
            "max_tokens": max_tokens,
            "temperature": 0.2,
        }
        if como_json:
            corpo["response_format"] = {"type": "json_object"}
        modelo = self._trocas.get(modelo, modelo)
        corpo["model"] = modelo
        corpo["max_tokens"] = max(max_tokens, self._min_tokens.get(modelo, 0))
        if self.provedor == "gemini":
            # sem "pensamento": mais rápido e não gasta a cota (lembra o que o modelo aceitou)
            esforco = self._esforco.get(modelo, "none")
            if esforco:
                corpo["reasoning_effort"] = esforco
        for tentativa in range(8):
            try:
                r = requests.post(f"{self.base}/chat/completions", json=corpo, timeout=120,
                                  headers={"Authorization": f"Bearer {self.chave}"})
            except requests.Timeout:
                print("  (a IA demorou pra responder — tentando de novo)")
                time.sleep(5)
                continue
            except requests.ConnectionError:
                if self.provedor == "ollama":
                    raise SystemExit("Ollama não está rodando. Abra o Ollama e rode: ollama pull " + modelo)
                raise
            if r.status_code == 404:
                # modelo aposentado: usa o que a própria API sugere ("use models/xxx"), senão o de triagem
                sugerido = re.search(r"use models/([\w.\-]+)", r.text)
                novo = sugerido.group(1) if sugerido else (
                    self.modelo_triagem if modelo != self.modelo_triagem else None)
                novo = self._trocas.get(novo, novo)
                if novo and novo != modelo:
                    print(f"  (modelo {modelo} indisponível — usando {novo}; ajuste no config.yaml)")
                    self._trocas[corpo["model"]] = novo
                    modelo = corpo["model"] = novo
                    corpo["max_tokens"] = max(corpo["max_tokens"], self._min_tokens.get(modelo, 0))
                    if self.provedor == "gemini":
                        corpo["reasoning_effort"] = self._esforco.get(modelo, "none")
                        if not corpo["reasoning_effort"]:
                            corpo.pop("reasoning_effort")
                    continue
            if r.status_code == 400 and "reasoning_effort" in corpo:
                # modelo que não aceita "none": tenta "low", depois tira o parâmetro
                if corpo["reasoning_effort"] == "none":
                    corpo["reasoning_effort"] = self._esforco[modelo] = "low"
                else:
                    corpo.pop("reasoning_effort")
                    self._esforco[modelo] = None
                continue
            if r.status_code == 429:
                corpo_txt = r.text
                cota = re.search(r'"quotaId"\s*:\s*"([^"]+)"', corpo_txt)
                if cota and "perday" in cota.group(1).lower():
                    raise CotaEsgotada(f"a cota diária grátis do {self.provedor} acabou ({cota.group(1)}). "
                                       "As vagas sem nota recebem nota na próxima busca (amanhã).")
                # limite por minuto: vai mais devagar daqui pra frente (ajusta sozinho ao plano)
                if self.intervalo < 30:
                    self.intervalo = min(30, max(self.intervalo * 1.5, 4))
                    print(f"  (limite por minuto — agora {self.intervalo:.0f}s entre cada vaga)")
                sugerido = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', corpo_txt)
                espera = (float(r.headers.get("retry-after") or 0) or (float(sugerido.group(1)) if sugerido else 0)
                          or min(60, 10 * 2 ** tentativa))
                print(f"  (limite do plano grátis — esperando {espera:.0f}s)")
                time.sleep(espera)
                continue
            if r.status_code in (500, 502, 503):
                espera = min(60, 10 * 2 ** tentativa)
                print(f"  (servidor da IA instável — esperando {espera:.0f}s)")
                time.sleep(espera)
                continue
            if r.status_code >= 400:
                raise RuntimeError(f"{self.provedor} {r.status_code}: {r.text[:300]}")
            texto = r.json()["choices"][0]["message"].get("content") or ""
            if not texto.strip() and corpo["max_tokens"] < 16000:
                corpo["max_tokens"] *= 3  # o "pensamento" do modelo gastou os tokens: tenta com mais folga
                self._min_tokens[modelo] = corpo["max_tokens"]
                continue
            return texto
        raise CotaEsgotada(f"{self.provedor}: limite de uso estourado várias vezes seguidas. "
                           "As vagas sem nota recebem nota na próxima busca.")
