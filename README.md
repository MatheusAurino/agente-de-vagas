# Agente de Vagas 🤖

Agente em Python que **procura estágios/vagas na Gupy e no LinkedIn**, dá uma **nota de 0 a 100** pra cada vaga
com base no **seu currículo** (IA Gemini, plano grátis), mostra tudo num **painel web** (abre até no celular)
e **ajuda a se candidatar**. Quem clica em "Enviar" é sempre você.

## O que ele faz
- **Busca** vagas na Gupy (API pública) e no LinkedIn (busca pública), filtrando remoto, estágio e área.
- **Triagem com IA:** nota + motivo + pontos fortes + alertas pra cada vaga; descarta o que não tem a ver.
- **Painel web:** vagas por nota, data de publicação, aprovar/rejeitar com um toque, botão "Buscar agora".
- **Dossiê da empresa:** ao aprovar uma vaga, pesquisa valores, cultura e a ordem provável no teste de fit cultural.
- **Candidatura assistida:** abre a vaga, clica em "Candidatar-se" e preenche o formulário com os seus dados.
- **Assistente de tela:** aperte `Ctrl+Shift+Espaço` e ele lê sua tela e sugere o que responder
  (em provas de conhecimento ele só dá dica).
- **Andamento:** lê "Minhas candidaturas" da Gupy/LinkedIn e mostra a etapa de cada processo e o que você precisa fazer.
- **Aprende com os resultados:** você registra "fit cultural 61/100" e ele ajusta as próximas sugestões.

## Como usar
**[COMO-USAR.md](COMO-USAR.md)**: passo a passo para Windows (instalar o Python, rodar o `INSTALAR.bat`,
gerar o perfil a partir do seu `curriculo.pdf` e usar os atalhos `.bat`).

Baixar: botão verde **Code → Download ZIP**, depois extrair a pasta.

## Tecnologias
Python · Playwright · SQLite · Gemini API (formato OpenAI; também aceita Groq, Ollama ou Claude) · BeautifulSoup · Tkinter

Detalhes de cada comando: [DETALHES-TECNICOS.md](DETALHES-TECNICOS.md).

> Use com moderação: LinkedIn e Indeed não permitem automação nos termos de uso. A busca do LinkedIn é anônima
> e a candidatura é sempre enviada por você, mas evite diminuir as pausas entre páginas.
