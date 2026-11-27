# Agente de Vagas

Procura vagas em Gupy, LinkedIn, Indeed, InfoJobs, CIEE e Nube, dá uma nota de compatibilidade
com IA (Gemini, grátis) e faz a **candidatura assistida**: abre a vaga, clica em "Candidatar-se" e preenche
o formulário. **O clique final de enviar é sempre seu.**

```
buscar ──► triagem IA (nota 0–100) ──► revisar (você aprova) ──► aplicar (IA preenche, você envia)
```

## Instalação
```bash
python -m venv .venv
.venv\Scripts\activate            # Windows  (Linux/Mac: source .venv/bin/activate)
pip install -r requirements.txt
playwright install chromium       # só se apagar `canal: chrome` do config
copy config.example.yaml config.yaml   # Linux/Mac: cp
copy .env.example .env                 # cole a GEMINI_API_KEY (grátis: aistudio.google.com/apikey)
```
Depois: preencha os `PREENCHER` do `perfil.md` e do `respostas.yaml` e coloque seu currículo como `curriculo.pdf`.

## Uso
```bash
python -m agente login      # 1ª vez: abre o Chrome do agente, você loga em cada site
python -m agente buscar     # coleta + nota (use --fonte gupy pra testar uma fonte só)
python -m agente revisar    # [a]provar / [r]ejeitar / [d]escrição / [o]abrir
python -m agente aplicar    # abre cada aprovada e preenche com IA
python -m agente listar --status enviada
python -m agente painel     # painel web: abra o link no celular (mesmo Wi-Fi)
```
O painel mostra as vagas por nota, aprova/rejeita com um toque e tem "Buscar agora" (Gupy + LinkedIn).
O link tem um código de acesso; quem não tiver o link não entra.
No `aplicar`, para cada vaga:
- `p` preenche os campos vazios da tela atual (formulário em etapas: avance no site e aperte `p` de novo)
- `c` tenta clicar no botão de candidatura de novo
- `e` marca como enviada depois que **você** clicou em enviar
- `s` pula (fica pra próxima) · `r` rejeita · `q` sai

Campos marcados **PREENCHA** são obrigatórios que a IA não soube responder: preencha à mão e,
se for pergunta recorrente, adicione no `respostas.yaml`.

## Como cada fonte funciona
| Fonte | Como busca | Login |
|---|---|---|
| Gupy | API pública do portal (rápida, já vem com descrição) | só pra candidatar |
| LinkedIn | endpoint público de visitante (não usa sua conta) | só pra candidatar |
| Indeed, InfoJobs | navegador + filtro de links por regex | opcional |
| CIEE, Nube | navegador + IA escolhe os links de vaga | **sim** |

Se uma fonte do navegador não trouxer nada: faça a busca no site, copie a URL dos resultados e cole
em `fontes.genericas[].url` (use `{termo}`/`{local}`), ou apague `padrao_link` para a IA escolher os links.

## Cuidados
- LinkedIn e Indeed proíbem automação nos termos de uso. A busca do LinkedIn é anônima, e na
  candidatura é você quem envia, mas não aumente muito o ritmo (`pausa_segundos`).
- A IA só usa o que está em `perfil.md`/`respostas.yaml`; ainda assim, **revise antes de enviar**.
- Custo: zero com Gemini ou Groq (plano grátis). O plano grátis tem limite de pedidos por minuto e por dia:
  o agente espera sozinho quando bate no limite. Se travar muito, baixe `max_por_termo` ou troque de provedor.
  No plano grátis do Gemini, o Google pode usar o que você envia pra melhorar os produtos dele.
- Tudo fica em `dados/vagas.db` (SQLite) — inclusive o que foi preenchido em cada vaga (`log`).

## Assistente de tela, dossiê de empresa e aprendizados
- **Dossiê:** ao aprovar uma vaga (painel ou `revisar`), o agente pesquisa a empresa (página da vaga, página
  de carreiras da Gupy e busca na web) e guarda: o que faz, valores, cultura, ordem provável no teste de fit
  cultural e dicas de entrevista. Aparece no card ("Sobre a empresa"). `python -m agente empresas` faz para todas as aprovadas.
- **Assistente de tela** (`4-assistente-de-tela.bat`): janelinha sempre por cima. Aperte **Ctrl+Shift+Espaço**
  e ele tira print do monitor onde está o mouse e diz o que fazer naquela tela (respostas de formulário,
  ordem no fit cultural, texto pra perguntas abertas). Em prova de conhecimento (lógica, inglês, código) ele
  só dá dica — não responde por você.
- **Aprendizados** (`aprendizados.yaml`): depois de uma etapa, escreva o resultado no campo "Resultado" do
  assistente (ou `python -m agente aprender "fit cultural 61/100" --empresa "Empresa X"`). Ele vira uma lição que
  passa a valer no assistente, no dossiê e na nota das vagas. Pode editar o arquivo à mão.

## Andamento das candidaturas
`5-atualizar-andamento.bat` (ou o botão **Atualizar andamento** na aba *Candidaturas* do painel) abre o
navegador já logado, lê "Minhas candidaturas" da Gupy e do LinkedIn e a IA extrai etapa, status e se tem
**ação pendente sua** (ex.: fazer um teste). Guarda o histórico e avisa o que mudou. Candidaturas feitas fora
do agente também entram. O texto lido fica em `dados/andamento_gupy.txt` / `andamento_linkedin.txt` (depuração).
