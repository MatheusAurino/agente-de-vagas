"""Gera o perfil.md a partir do currículo em PDF (pra quem está começando a usar o agente)."""
import shutil

SISTEMA = """Você converte um CURRÍCULO no arquivo de PERFIL usado por um agente de vagas.
Use SOMENTE o que está no currículo. Onde a informação não existir, escreva exatamente PREENCHER.
Não invente datas, cursos, empresas nem habilidades. Escreva em português.
Responda APENAS com o markdown, exatamente nesta estrutura:

# Perfil do candidato
(A IA lê este arquivo pra dar nota às vagas e preencher formulários. Quanto mais completo, melhor.
Ela NUNCA inventa o que não estiver aqui ou no respostas.yaml.)

## Dados
- Nome completo:
- Cidade:
- E-mail:
- Telefone/WhatsApp:
- LinkedIn:
- GitHub:

## Apresentação
(2-4 frases, como no currículo)

## Formação
- Curso – Instituição
- Período / previsão de conclusão
- Turno das aulas: PREENCHER

## Experiência
### Cargo – Empresa (período)
- atividades e resultados

## Projetos
- Nome (tecnologias): o que faz

## Habilidades
- Linguagens:
- Frameworks/bibliotecas:
- Banco de dados:
- Ferramentas:
- Idiomas:

## O que procuro
- Vagas: PREENCHER (ex.: estágio em desenvolvimento de software)
- Modalidade: PREENCHER (ex.: SOMENTE REMOTO, ou presencial em <cidades>)
- Não quero: PREENCHER
- Horário disponível: PREENCHER"""


def texto_do_pdf(caminho) -> str:
    from pypdf import PdfReader
    leitor = PdfReader(str(caminho))
    return "\n".join((p.extract_text() or "") for p in leitor.pages).strip()


def gerar(cfg, llm) -> tuple[str, int]:
    """Lê o currículo (curriculo_pdf do config), escreve perfil.md (guarda o antigo). Devolve (caminho, nº de PREENCHER)."""
    pdf = cfg.curriculo
    if not pdf:
        raise SystemExit("Não achei o currículo. Coloque o PDF na pasta com o nome curriculo.pdf.")
    texto = texto_do_pdf(pdf)
    if len(texto) < 200:
        raise SystemExit("Não consegui ler texto do PDF (pode ser imagem escaneada). Preencha o perfil.md à mão.")
    md = llm.texto(llm.modelo_respostas, SISTEMA, f"<curriculo>\n{texto[:15000]}\n</curriculo>", max_tokens=3000)
    md = md.strip().removeprefix("```markdown").removeprefix("```").removesuffix("```").strip() + "\n"
    destino = cfg.caminho("perfil", "perfil.md")
    if destino.exists():
        shutil.copy(destino, destino.with_name("perfil.antigo.md"))
    destino.write_text(md, encoding="utf-8")
    return str(destino), md.count("PREENCHER")
