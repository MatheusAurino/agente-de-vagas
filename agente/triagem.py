from .db import normalizar

SISTEMA = """Você é um recrutador técnico ajudando um candidato a filtrar vagas.
Avalie a compatibilidade entre o PERFIL do candidato e a VAGA. Seja realista e rigoroso:
requisito obrigatório não atendido (senioridade, formação, idioma, vaga presencial fora das
cidades que o candidato aceita, horário incompatível com a faculdade) derruba bastante a nota.

Responda SOMENTE com JSON neste formato:
{
  "vaga_valida": true,
  "titulo": "título limpo da vaga",
  "empresa": "nome da empresa ou null",
  "local": "cidade/UF, 'Remoto' ou null",
  "modalidade": "presencial | híbrido | remoto | null",
  "nota": 0,
  "motivo": "1-2 frases explicando a nota",
  "pontos_fortes": ["..."],
  "alertas": ["requisitos que o candidato não atende ou pontos de atenção"]
}
- nota: 0 a 100 (80+ = ótima, 60-79 = vale tentar, <60 = fraca).
- vaga_valida = false se o texto não for uma vaga aberta (página de login, erro, lista de vagas,
  vaga encerrada/expirada). Nesse caso a nota é 0."""


def titulo_da_area(titulo: str, termos: list[str]) -> bool:
    """True se o título tem algum termo da área (ex.: desenvolv, software, ti). Lista vazia = aceita tudo."""
    if not termos:
        return True
    t = f" {normalizar(titulo)} "
    return any((f" {normalizar(x)} " in t) if len(normalizar(x)) <= 3 else (normalizar(x) in t) for x in termos)


def excluida_por_titulo(titulo: str, termos: list[str]) -> bool:
    t = f" {normalizar(titulo)} "
    return any(f" {normalizar(x)} " in t for x in termos)


def avaliar(llm, perfil: str, vaga, licoes: str = "") -> dict:
    usuario = (
        f"<perfil>\n{perfil}\n</perfil>\n\n"
        f"<vaga>\nFonte: {vaga['fonte']}\nTítulo: {vaga['titulo']}\nEmpresa: {vaga['empresa'] or '?'}\n"
        f"Local: {vaga['local'] or '?'}\nURL: {vaga['url']}\n\n{(vaga['descricao'] or '')[:5000]}\n</vaga>"
        + (f"\n\n{licoes}\nLeve em conta essas lições ao dar a nota." if licoes else "")
    )
    r = llm.json(llm.modelo_triagem, SISTEMA, usuario, max_tokens=800)
    r["nota"] = int(r.get("nota") or 0)
    return r
