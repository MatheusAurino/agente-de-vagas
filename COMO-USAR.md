# Agente de Vagas: como usar

Procura estágios/vagas na **Gupy** e no **LinkedIn**, dá uma nota de 0 a 100 pra cada vaga de acordo
com o **seu** currículo, mostra tudo num painel e ajuda a se candidatar. Usa a IA **Gemini (grátis)**.
**Quem clica em "Enviar" na candidatura é sempre você.**

## 1. Instalar (uma vez)
1. Instale o **Python 3.12**: https://www.python.org/downloads/
   Na primeira tela do instalador, **marque "Add python.exe to PATH"**.
2. Tenha o **Google Chrome** instalado (se não tiver, o instalador baixa um navegador próprio).
3. Dê dois cliques em **`INSTALAR.bat`**. Ele vai abrir a página do Google AI Studio:
   entre com sua conta Google, clique em **Create API key**, copie a chave e cole na janela preta.

## 2. Colocar o seu currículo (uma vez)
1. Coloque o seu currículo em PDF nesta pasta, com o nome **`curriculo.pdf`**.
2. Dois cliques em **`6-gerar-perfil-do-curriculo.bat`**: a IA lê o PDF e preenche o `perfil.md`.
3. Abra o **`perfil.md`** e complete o que ficou como `PREENCHER`, principalmente:
   - **O que procuro**: tipo de vaga, remoto ou presencial (e em quais cidades), horário.
4. Abra o **`respostas.yaml`** e preencha pretensão de bolsa, CNH, inglês etc.
   É isso que a IA usa pra responder formulários. Ela **nunca inventa** o que não estiver nesses arquivos.

## 3. Ajustar a busca (opcional, no `config.yaml`, abra com o Bloco de Notas)
- `termos:` o que pesquisar (já vem com estágio em desenvolvimento: PHP, Java, front-end...).
  Se você é de outra área, troque (ex.: `estágio administração`).
- `so_remoto: true`: só vagas remotas. Coloque `false` se aceita presencial.
- `titulo_precisa_ter:` palavras que o título da vaga precisa ter (hoje: área de TI).
  Se for de outra área, troque pelas palavras da sua área ou deixe `[]` pra aceitar tudo.
- `so_estagio: true`: só estágio. Coloque `false` se quer júnior/efetivo também.

## 4. Usar no dia a dia
| Arquivo | O que faz |
|---|---|
| `0-login-nos-sites.bat` | Abre LinkedIn e Gupy pra você logar (**só uma vez**) |
| `1-buscar-vagas.bat` | Busca vagas novas e dá nota com IA |
| `2-abrir-painel.bat` | Abre o painel: vagas por nota, aprovar/rejeitar, data, dossiê da empresa |
| `3-candidatar.bat` | Abre as vagas aprovadas e preenche os formulários (você revisa e envia) |
| `4-assistente-de-tela.bat` | Janelinha: aperte **Ctrl+Shift+Espaço** e ela lê sua tela e diz o que responder |
| `5-atualizar-andamento.bat` | Lê "Minhas candidaturas" da Gupy/LinkedIn e mostra a etapa de cada uma no painel |

Dicas:
- O painel também abre no celular (mesmo Wi-Fi): o link aparece na janela preta.
- A IA grátis tem limite por minuto/dia. Se aparecer "esperando", é normal; se acabar a cota do dia, continua no dia seguinte.
- Depois de cada etapa (teste, entrevista), escreva o resultado no campo **Resultado** do assistente:
  ele aprende e melhora as próximas sugestões (fica salvo em `aprendizados.yaml`).
- Em provas de conhecimento (lógica, inglês, programação) o assistente só dá dica, não a resposta.

## Problemas comuns
- **"Python não encontrado"**: reinstale o Python marcando "Add python.exe to PATH".
- **Login com Google não abre**: entre com e-mail e senha (no LinkedIn, use "Esqueceu a senha?" pra criar uma).
- **"Defina GEMINI_API_KEY"**: apague o arquivo `.env` e rode o `INSTALAR.bat` de novo.
- **Nenhuma vaga aparece no painel**: a aba "Pra revisar" só mostra nota 65+; arraste o controle de nota pra baixo.
