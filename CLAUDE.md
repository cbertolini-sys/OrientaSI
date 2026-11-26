# Contexto do Projeto: OrientaSI

O **OrientaSI** é o sistema de gestão de TCC do curso de Sistemas de Informação.

Idioma oficial do projeto: **Português (pt-br)**.

---

## 🛠️ Comandos de Desenvolvimento (Docker Stack)

Todos os comandos devem rodar via container Docker:

* **Preparar o `.env` (uma vez, num clone novo):** `cp .env.example .env` —
  os serviços declaram `env_file: .env`, então num clone limpo o `docker
  compose up -d` falha antes de subir qualquer container. Não repita o comando
  num ambiente já configurado: ele sobrescreve o `.env` existente.
* **Subir ambiente:** `docker compose up -d` (inclui `web`, `db`, `redis`,
  `celery_worker`, `celery_beat`, `minio` e o auxiliar `tailwind`, que compila
  o CSS em modo `--watch`; nenhum desses serviços está atrás de `profiles`,
  então este único comando sobe tudo).
* **Derrubar ambiente:** `docker compose down`
* **Criar migrações:** `docker compose exec web python manage.py makemigrations`
* **Aplicar migrações:** `docker compose exec web python manage.py migrate`
* **Criar superusuário:** `docker compose exec web python manage.py createsuperuser`
* **Semear o sistema (primeira instalação):**
  `docker compose exec web python manage.py semear_sistema --email-coordenador ... --nome-coordenador "..." --cpf-coordenador ... --email-sugrad ...`
  Cria a conta única da SUGRAD e o primeiro coordenador. É idempotente (rodar de
  novo com os mesmos argumentos não duplica nada), mas **recusa** promover um
  coordenador novo se o sistema já tiver algum — depois do primeiro, nomear
  coordenadores é tarefa do painel da coordenação, não deste comando.
* **Rodar testes (Pytest + Playwright + axe-core):** `docker compose exec web pytest`
* **Linter / Formatador:** `docker compose exec web ruff check .` / `docker compose exec web black .`
* **Logs do Celery:** `docker compose logs -f celery_worker`
* **Deploy em produção:** `scripts/deploy.sh` (da máquina do desenvolvedor,
  depois do `git push`; ver README, seção "Deploy"). Produção usa
  `docker-compose.prod.yml` + `Caddyfile` da raiz — ficam na raiz porque o
  nome do projeto Compose (`orientasi`) vem do diretório e nomeia os volumes
  de dados; mover os arquivos subiria volumes vazios.
* **Backup de produção:** `scripts/backup.sh` (no servidor; cron diário 3h30
  e a cada deploy, `~/backups/`, 14 dias).
* **Trocar de usuário no ambiente local:** faixa "Ambiente local" no topo de
  toda página, com um seletor que entra como qualquer usuário ativo SEM
  senha (`apps.contas.views.entrar_como`, pedido explícito do usuário,
  2026-11-26). Duas travas: `SELETOR_USUARIO_LOCAL` (True só no bloco de dev
  do `config/settings.py`, fixo em False no de produção) e `AMBIENTE !=
  "producao"` conferido na própria view/context processor
  (`permissions.seletor_usuario_local_ativo`). A faixa aparece também
  durante os testes (rodam com `AMBIENTE=dev`), então as suítes
  transversais de acessibilidade a medem em toda rota.

---

## 🏗️ Stack Tecnológica & UI/UX

* **Backend:** Python 3.12+, Django 5+.
* **Frontend:** Django Templates + **HTMX** + **Alpine.js** + **Tailwind CSS v4** +
  **DaisyUI 5**. HTMX e Alpine são vendorizados em `static/js/` (sem CDN, ver
  regra de uploads/ativos abaixo).
* **CSS & Identidade Visual:** Tailwind v4 + DaisyUI, com tema próprio construído
  sobre as cores institucionais — marinho `#21376B`, azul `#055695`, ciano
  `#38C2C2`, laranja `#D9530E`. O laranja puro reprova o contraste AA para texto
  (branco sobre ele mede 4.04:1, abaixo do mínimo de 4.5:1); por isso o token de
  texto/ícone (`--color-warning`, usado por `.btn-warning`, `.text-warning` etc.)
  usa `#B8440B` (5.43:1, passa AA), e `#D9530E` sobrevive só como
  `--color-warning-institucional`, exclusivamente para uso **não-textual**
  (superfícies, bordas, indicadores, onde 3:1 basta). Nenhum código novo deve
  colocar texto sobre `--color-warning-institucional`. Ver `static/css/entrada.css`.
* **Flowbite não é usado.** A aparência vem do DaisyUI, o comportamento vem do
  Alpine.js — os dois disputariam o mesmo evento de clique se combinados.
* **Banco de Dados:** PostgreSQL.
* **Tarefas de Background:** Celery + Redis (envio de e-mails; processamento de
  atas fica para o Bloco E).
* **Geração de PDF:** WeasyPrint (Atas e documentos oficiais; uso real chega com
  o Bloco E, a dependência de sistema já é validada na Fase 1 — `tests/test_pdf.py`).
* **API:** Django REST Framework (DRF) + `drf-spectacular`, implementados no
  **Bloco H** — `/api/v1/catalogo/`, `/api/v1/calendario/` (só leitura),
  documentação OpenAPI/Swagger em `/api/schema/`/`/api/docs/`.
* **Armazenamento:** Mídia (`.pdf`, `.docx`, fotos) via `django-storages` usando
  S3 / MinIO local.
* **Testes de Acessibilidade:** Playwright integrado com `axe-core`.

---

## 🏗️ Arquitetura de Containers (`docker-compose.yml`)

* `web`: Aplicação Django (Gunicorn em produção).
* `db`: Banco de dados PostgreSQL.
* `redis`: Broker de mensagens e cache.
* `celery_worker`: Processamento assíncrono de e-mails e PDFs.
* `celery_beat`: Agendador — publica as tarefas periódicas (hoje, o avanço da
  cascata de candidatura por prazo vencido) na fila do `celery_worker`.
* `minio`: S3 local para desenvolvimento.
* `tailwind`: compila `static/css/entrada.css` em `static/css/orientasi.css`
  (Tailwind CLI, modo `--watch`, imagem `node:22-alpine`, sem instalação local
  de Node). Sem `profiles`: sobe junto com `docker compose up -d`.
* **Produção** (`docker-compose.prod.yml`): os mesmos serviços sem
  `tailwind` (CSS compilado no build, etapa `prod` do Dockerfile), mais
  `caddy` — TLS Let's Encrypt de `orientasi.ufsm.br` na 443 e o MinIO em
  `orientasi.ufsm.br:9000` com o mesmo certificado (`S3_ENDPOINT`).

---

## 📁 Estrutura de Apps

* `apps/comum`: validators de upload e utilitários transversais a todo o projeto.
* `apps/contas`: usuário, perfis, áreas, convites, painel de perfil e painel da
  coordenação. Única app com regra de negócio no Bloco A.
* `apps/projetos`: mural de temas, candidatura do aluno em cascata (até três
  opções, com prazo automático via Celery Beat), fila de aceite/recusa do
  professor e painel da coordenação para ajustar orientação e conceder limite
  (Bloco B, implementado). Envio/reenvio do trabalho escrito (PDF + editável)
  pelo aluno em `/meu-tcc/`, com visibilidade do estado de envio para o
  orientador em `/orientacoes/` (`Submissao`, Bloco C, implementado). Reabertura
  e cancelamento definitivo de um projeto `Reprovado` (`reabrir_projeto`/
  `cancelar_projeto`, Bloco D, implementado). Confirmação de correções
  (`aprovar_projeto`, `Aprovado com Ressalvas`/`Aprovado` → `Aprovado`,
  Bloco E, implementado — hoje exclusivo do TCC II, ver "Ciclo de Vida"
  abaixo para o desenho atual). O
  modelo `Projeto` nasce no Bloco B; as transições `EM_ANDAMENTO` →
  `Aguardando Defesa` → `Aprovado`/`Aprovado com Ressalvas` → `Concluído`
  (ou `Reprovado`/`Cancelado`) já estão todas implementadas para o TCC I e o
  TCC II (Bloco F, implementado — ver "Ciclo de Vida" para quais status
  cada etapa alcança). O TCC II nasce por
  `criar_tcc_ii_automatico` (a partir de um TCC I `Concluído`, mesmo aluno e
  orientador, `anterior` — self-FK — apontando para o TCC I, sem checar
  limite de vagas) ou por `criar_tcc_ii_manual` (professor cria do zero para
  um aluno sem TCC I no sistema, casca fina sobre `criar_projeto_sob_limite`,
  checando limite). O TCC I também ganhou um caminho manual espelhado,
  `criar_tcc_i_manual` — exceção nova à regra inegociável nº 8 (ver acima),
  pra quando o aluno já tem orientador definido fora da cascata de
  candidatura. As duas funções manuais (TCC I e TCC II) são acionadas pela
  MESMA tela, "Criar nova orientação" em `/orientacoes/`
  (`views.criar_orientacao_manual_view`, `FormularioCriarOrientacaoManual`),
  que deixa o professor escolher a etapa. `coorientador`/`coorientador_externo`
  no `Projeto` são
  só informativos, e mutuamente exclusivos (`CheckConstraint`
  `projeto_coorientador_nao_duplo`). `aprovar_projeto` é hoje EXCLUSIVO do
  TCC II (ver o acréscimo mais abaixo sobre resultado direto de banca) —
  recusa qualquer TCC I —, e exige até três gates antes de confirmar,
  dependendo do resultado que a banca deu: um `TermoPublicacao` assinado
  (existência da linha = assinado) é SEMPRE obrigatório; todos os
  `ItemCorrecao` concluídos e a versão final revisada de fato enviada
  (`Submissao.atualizada_em` depois da `data_hora` da `Banca` `REALIZADA`
  mais recente — reenvio é permitido, mas opcional, desde o Bloco G) só
  entram quando a banca deu "Aprovado com Ressalvas" (pedido explícito do
  usuário, 2026-09-22/23 — ver o acréscimo abaixo).

  **Acréscimo posterior, pedido explícito do usuário (2026-09-23) — revisão
  pré-banca:** antes de `agendar_banca` (`apps/bancas`), o orientador revisa
  a versão ATUAL da `Submissao` (`services.revisar_submissao`) e aprova
  (`aprovar_versao_view`, "Aprovar versão") ou pede ajuste com um comentário
  obrigatório (`pedir_ajuste_view`, "Pedir ajuste" — dispara e-mail ao
  aluno). Pode se repetir várias rodadas: cada reenvio do aluno
  (`enviar_submissao`) reseta `Submissao.aprovada_pelo_orientador` para
  `False` e limpa `comentario_revisao` — a aprovação vale só para a versão
  que foi revisada, nunca para a próxima. Sem histórico de rodadas (mesmo
  padrão de `RevisaoSUGRAD`/`TermoPublicacao`: uma linha só, a mais
  recente). `apps.bancas.services.agendar_banca` RECUSA agendar enquanto
  `aprovada_pelo_orientador` for `False` — o professor não pode mais
  agendar a banca sem antes ter revisado o que o aluno enviou.

  **Acréscimo posterior, mesmo pedido — nota/parecer na confirmação da
  correção:** `aprovar_projeto` agora exige `nota`/`parecer` (parâmetros
  obrigatórios) e GRAVA os dois direto em `Banca.nota`/`Banca.comentario`
  da banca `REALIZADA` mais recente, substituindo o que foi registrado no
  momento da defesa (`services.registrar_resultado`, Bloco D). Não é um
  campo novo em `Projeto`: `gerar_ata` já lê nota/comentário da banca, e
  duas fontes de "nota" por projeto criaria ambiguidade sobre qual delas é
  a válida. Vale para TCC I e TCC II igualmente — só os gates que precisam
  ser satisfeitos ANTES de chegar a `aprovar_projeto` continuam diferentes
  entre as duas etapas (ver acima).

  **Acréscimo posterior, mesmo pedido — confirmação obrigatória do tema do
  TCC II:** `Projeto.tema_confirmado` (`BooleanField`, `default=True` —
  cobre toda criação normal, que já envolve uma escolha explícita de tema)
  nasce `False` SÓ em `criar_tcc_ii_automatico` (o tema é copiado em
  silêncio do TCC I, não uma escolha nova do orientador). Enquanto
  `tema_confirmado` for `False`, `enviar_submissao` recusa o aluno — o TCC
  II fica visível na linha do tempo, mas travado, até o orientador confirmar
  (ou trocar) o tema em `confirmar_tema_tcc_ii_view`
  (`services.confirmar_tema_tcc_ii`, `/orientacoes/<id>/confirmar-tema/`).
  `tema=None` é uma confirmação válida (seguir sem tema específico); só
  `tema_confirmado` decide se o passo já aconteceu.

  **Acréscimo posterior, pedido explícito do usuário (2026-09-24) —
  resultado direto de banca:** `Banca.resultado` ganhou uma terceira opção,
  `Projeto.APROVADO` ("Aprovado", sem ressalva nenhuma), ao lado de
  `APROVADO_COM_RESSALVAS`/`REPROVADO` (`apps/bancas/models.py`). O TCC I só
  aceita `APROVADO`/`REPROVADO` — nunca "com ressalvas", porque nunca teve
  etapa de correção nenhuma — e os dois geram a `Ata` NA HORA, dentro de
  `apps.bancas.services.registrar_resultado`, sem nenhuma confirmação do
  orientador no meio (`aprovar_projeto` recusa qualquer TCC I,
  `ValidationError`). O TCC II mantém as três opções: `Reprovado` se
  comporta como no TCC I (ata na hora, sem confirmação); `Aprovado` e
  `Aprovado com Ressalvas` continuam esperando `aprovar_projeto` — a
  diferença entre os dois é só QUAIS dos três gates acima se aplicam
  (termo sempre; checklist/versão revisada só na ressalva), não SE passam
  por confirmação. `aprovar_projeto` lê `banca_realizada.resultado` (a
  `Banca` `REALIZADA` mais recente), não `projeto.status`, pra decidir isso
  — `projeto.status` já pode ter sido setado direto pra `APROVADO` por
  `registrar_resultado`, então não serve mais como pista de "veio de
  ressalva".
* `apps/bancas`: agendamento de banca (`agendar_banca`/`editar_banca`/
  `cancelar_banca`), registro do resultado da apresentação
  (`registrar_resultado`) e notificação por e-mail do agendamento (Bloco D,
  implementado). `Banca`/`MembroBanca` — nota e resultado são únicos por
  banca, não um por membro (decisão registrada, ver regra 3 abaixo e o spec
  do bloco). `ItemCorrecao` (Bloco F, implementado): checklist de correções
  pós-banca de um TCC II, digitado pelo orientador em
  `/bancas/<id>/correcoes/`, com e-mail ao aluno a cada item novo (decisão
  explícita do usuário, contra a recomendação de agrupar). Sem `Avaliacao`
  por membro (decisão do Bloco D, ver regra 3). `registrar_resultado`
  valida `resultado` por ETAPA, não só pela whitelist geral do campo
  (`_valores_de_resultado_permitidos`, acréscimo posterior, pedido
  explícito do usuário, 2026-09-24) — `Aprovado com Ressalvas` só é aceito
  pra TCC II; um TCC I com esse resultado é `ValidationError`. É a mesma
  função que gera a `Ata` na hora (TCC I em qualquer resultado, TCC II só
  `Reprovado`) — ver o acréscimo em `apps/projetos`, acima.
* `apps/documentos`: geração automática da `Ata` (PDF via WeasyPrint,
  numeração sequencial `NNN/AAAA`) ao aprovar OU reprovar um projeto (TCC I
  ou TCC II — acréscimo posterior, pedido explícito do usuário, 2026-09-24:
  antes só "aprovar" gerava ata), e
  o painel da SUGRAD (`/painel/sugrad/`) para aprovar (`→ Concluído`) ou
  devolver com comentário (`RevisaoSUGRAD`, Bloco E, implementado).
  `RevisaoSUGRAD` é uma linha só por `Ata`, sem histórico de rodadas — o
  orientador reenvia a mesma ata depois de uma devolução. Aprovar a ata de um
  TCC I `Aprovado` dispara `criar_tcc_ii_automatico` (Bloco F) — aprovar a
  de um TCC II `Aprovado` não cria nada além (fim de linha, sem "TCC III").
  **Acréscimo posterior, pedido explícito do usuário (2026-09-24):** a ata
  de um projeto `Reprovado` também entra na fila do Painel SUGRAD, mesmo
  fluxo de aprovar/devolver — mas `aprovar_ata` só muda `Projeto.status`
  (pra `Concluído`, com o TCC II automático se for TCC I) quando o status
  ERA `Aprovado`; se era `Reprovado`, aprovar a ata é só a SUGRAD
  confirmando o recebimento do documento, e o projeto continua `Reprovado`
  — `reabrir_projeto`/`cancelar_projeto` seguem disponíveis do mesmo jeito
  de sempre (regra "Ciclo de Vida", item 6).
* `apps/publico`: catálogo (`/catalogo/`) e calendário (`/calendario/`)
  públicos, sem login e sem models próprios — `services.py` só consulta
  `Projeto`/`Banca` dos apps donos (Bloco G, implementado). API REST só
  leitura sobre os mesmos dados (`/api/v1/catalogo/`,
  `/api/v1/calendario/`, DRF, `ReadOnlyModelViewSet` + serializers
  explícitos), documentada via `drf-spectacular` em `/api/schema/`
  (OpenAPI) e `/api/docs/` (Swagger UI) — Bloco H, implementado.

Todo identificador de código (apps, modelos, campos, funções, variáveis) é em
português. Interface, mensagens de erro, comentários e commits também.

Nenhum texto de interface (labels, títulos, mensagens de erro/sucesso,
texto de botão — qualquer string mostrada ao usuário final na tela) usa
travessão (—). Comentários de código, docstrings e este próprio CLAUDE.md
não são afetados por esta regra, só o que aparece na UI.

---

## ♿ Acessibilidade (WCAG 2.1 AA) & Responsividade

1. **Acessibilidade Nativa:**

   * Uso de HTML semântico (`<main>`, `<nav>`, `<header>`, `<article>`).
   * Gerenciamento de foco em modais e menus responsivos via Alpine.js.
   * Componentes acessíveis baseados em DaisyUI, com suporte total a leitores de
     tela e navegação por teclado (`Tab`, `Enter`, `Space`, `Esc`).
2. **Mobile First:**

   * Interface 100% responsiva para telas mobile e desktop, sem rolagem
     horizontal a partir de 360px.
   * Áreas clicáveis com dimensões mínimas de 44x44px.
3. **Ajuda em todo card (pedido explícito do usuário, 2026-11-26):** todo
   título de card das telas logadas (`<h1>` e `<h2 id="titulo-...">`) é
   seguido por `{% ajuda "chave" %}` — botão "?" (`<details>`/`<summary>`,
   Esc e clique fora via Alpine) que abre o resumo das regras da tela.
   Textos em `apps/comum/ajuda.py`, por perfil nas telas compartilhadas
   (sempre com `padrao`), com os números vindos das constantes
   (`LIMITE_PADRAO_VAGAS`, `PRAZO_RESPOSTA_DIAS` etc.), nunca escritos à
   mão. `tests/test_ajuda.py` reprova card novo sem ajuda e chave sem
   texto; as exceções (telas públicas, login, recuperação de senha,
   convite, e-mails, ata em PDF) ficam listadas lá. Mudou uma regra de
   negócio? Atualize o texto de ajuda correspondente.

---

## 🔒 Regras de Negócio Inegociáveis

1. **Limite de Vagas (implementado no Bloco B):** Bloqueio automático de novas
   orientações quando o professor atingir **3 alunos em TCC I** e **3 alunos em
   TCC II** no semestre letivo vigente (`LIMITE_PADRAO_VAGAS`, em
   `apps/projetos/services.py`). A coordenação pode conceder uma **exceção para
   cima** a esse teto — nunca para baixo — para um professor, uma etapa e um
   semestre específicos, com justificativa obrigatória e autoria registrada
   (`LimiteOrientacao`, em `apps/projetos/models.py`). A exceção vale só para a
   chave exata (professor, etapa, ano, período): não se propaga para outra
   etapa nem sobrevive à virada do semestre. Revogar a exceção não desfaz os
   projetos já criados sob ela, só trava o próximo aceite.
2. **Coordenadores/Admins:**

   * Máximo de **4 coordenadores** no sistema (`LIMITE_COORDENADORES`, em
     `apps/contas/services.py`).
   * Trava de segurança: o último coordenador não pode remover seu próprio
     acesso de admin sem antes nomear outro.
   * `semear_sistema` só cria o **primeiro** coordenador; a partir daí, promover
     e revogar é responsabilidade exclusiva do painel da coordenação.
3. **Membros Externos de Banca (implementado no Bloco D):** Sem autenticação e
   sem acesso ao sistema — **decisão revertida** em relação a uma versão
   anterior deste documento, que previa login por token e um modelo
   `ProfessorExterno` próprio. O orientador informa só o **nome** do avaliador
   externo ao montar a banca (campo de texto em `MembroBanca`, sem FK, sem
   CPF, sem `ProfessorExterno`) — o orientador participa da banca
   implicitamente, sem uma linha própria em `MembroBanca`. **Divergência do
   `inicio.pdf` original, decidida no brainstorming do Bloco D:** não existe
   uma nota por membro (`Avaliacao`, prevista no mapa de domínio original).
   Existe uma única nota, um único resultado e um único comentário por
   `Banca`, decididos coletivamente na apresentação e digitados pelo
   orientador (`services.registrar_resultado`, `apps/bancas/services.py`) —
   nem o membro externo nem o interno acessam alguma tela do sistema para
   registrar sua própria avaliação.
4. **Camada de Serviço (`services.py`):** Lógicas complexas (transição de status,
   envio de convites, criação de atas, validação de vagas) ficam
   obrigatoriamente na camada de serviço de cada app. `models.py` contém apenas
   campos, `Meta` e `__str__`; `views.py` não contém regra de negócio.
5. **Painel SUGRAD:** A SUGRAD interage obrigatoriamente via **Painel do
   Sistema**. Notificações por e-mail contêm links direcionando para a tela de
   login/painel.
6. **Catálogo Público:** Exibe apenas TCCs com status `Concluído`. Expor
   unicamente PDF Final, Título, Resumo, Autores e Orientador (ocultar CPF,
   telefone e dados sensíveis). (Bloco G.)
7. **Validação de Uploads:** Validar obrigatoriamente as extensões `.pdf` e
   `.docx` e limite máximo de tamanho (ex: 15MB) via *validators* nos modelos
   (`apps/comum/validators.py`, `apps/contas/validators.py`).

   **Acréscimo posterior, pedido explícito do usuário (2026-11-26) —
   versão editável da `Submissao`:** além de `.docx`, o arquivo editável
   aceita `.odt` (formato aberto), `.pages` (Mac), `.tex` e `.zip` (LaTeX,
   arquivo único ou projeto inteiro) — `EXTENSAO_EDITAVEL`. No lugar do
   arquivo, o aluno pode mandar um link `https://` qualquer (Google Docs,
   Overleaf...; sem lista de domínios, `valida_link_https`) em
   `Submissao.link_editavel`. Exatamente UM dos dois, nunca os dois e nunca
   nenhum: `FormularioSubmissao.clean`, `services.enviar_submissao` e a
   `CheckConstraint` `submissao_editavel_arquivo_xor_link`. O limite de
   tamanho e a regra do campo `pdf` (só `.pdf`) não mudam. O editável
   (arquivo ou link) aparece para orientador e aluno na linha do tempo e no
   Meu TCC (`templates/projetos/_links_submissao.html`) — antes não tinha
   link em tela nenhuma.
8. **Alocação Contínua, Não por Desempenho (Bloco B):** o aluno manifesta
   interesse por até três professores em ordem, e o primeiro professor que
   aceitar leva a vaga — não o aluno com melhor desempenho escolar. Isso
   contraria o `inicio.pdf`, que pedia alocação em lote por desempenho;
   decisão tomada, com o custo aceito de que um professor requisitado
   preenche as vagas por ordem de chegada dos alunos, não por mérito. O
   sistema não tem de onde tirar uma métrica de desempenho, então essa é
   também a única alternativa viável.

   **Exceção documentada (pedido explícito do usuário, tela "Minhas
   orientações"):** um professor também pode abrir uma orientação de TCC I
   **manualmente**, fora dessa cascata — `services.criar_tcc_i_manual`,
   espelhando exatamente `criar_tcc_ii_manual` (Bloco F), acionado por
   "Criar nova orientação" em `/orientacoes/`. É para quando o aluno já tem
   orientador definido por fora do sistema (equivalência, transferência) e
   não faz sentido forçar uma candidatura que já tem desfecho conhecido.
   Continua sob a MESMA trava de vaga e o MESMO `UniqueConstraint`
   `"projeto_ativo_unico_por_aluno_e_etapa"` de `criar_projeto_sob_limite`
   — esta exceção muda só a **entrada** (quem inicia o registro), nunca as
   garantias de vaga/unicidade em vigor para qualquer TCC I.

---

## 🔄 Ciclo de Vida e Status do TCC

Status permitidos: `Em Andamento` ➔ `Aguardando Defesa` ➔ `Aprovado com Ressalvas`
➔ `Aprovado` ➔ `Concluído` (ou `Reprovado`). **Acréscimo do Bloco D, fora do
vocabulário original do `inicio.pdf`:** `Cancelado` — encerramento definitivo
de um projeto `Reprovado`, distinto de `Reprovado` (que registra que a banca
não aprovou, não que o projeto foi encerrado). Ver regra 3.6 do spec do
Bloco D para o raciocínio completo.

O modelo `Projeto` existe desde o Bloco B (`apps/projetos/models.py`). O Bloco
C acrescentou o envio do trabalho escrito (`Submissao`). O Bloco D implementou
`agendar_banca` fechando `EM_ANDAMENTO` → `Aguardando Defesa` (exige uma
`Submissao` já enviada) e `registrar_resultado` fechando `Aguardando Defesa`
→ o resultado da banca; a partir de `Reprovado`, `reabrir_projeto`/
`cancelar_projeto` levam a `Em Andamento` (o aluno tenta de novo) ou a
`Cancelado` (fim de linha). O Bloco E fechou o restante do TCC I com
`aprovar_projeto` (`Aprovado com Ressalvas` → `Aprovado`, sem checklist) e o
Bloco F acrescentou os gates do TCC II (checklist, termo, depois versão
revisada). **Acréscimo posterior, pedido explícito do usuário (2026-09-24) —
redesenho do resultado da banca:** essa descrição original (Blocos D/E/F) não
vale mais como está — ver o parágrafo seguinte para o desenho atual;
histórico preservado acima só para contexto de como cada peça nasceu.

**Desenho atual do resultado da banca**, pedido explícito do usuário
(2026-09-24): `registrar_resultado` valida `resultado` por ETAPA
(`apps.bancas.services._valores_de_resultado_permitidos`), não por uma
whitelist só. **TCC I** só aceita `Aprovado`/`Reprovado` — nunca "com
ressalvas", porque o TCC I nunca teve etapa de correção nenhuma — e os DOIS
geram a `Ata` NA HORA, dentro do próprio `registrar_resultado`, sem
confirmação nenhuma do orientador no meio (`aprovar_projeto` recusa
qualquer TCC I direto, `ValidationError`). **TCC II** aceita as três opções:
`Reprovado` se comporta como no TCC I (ata na hora); `Aprovado` e `Aprovado
com Ressalvas` continuam esperando `aprovar_projeto` (a "Confirmação da
correção" da linha do tempo) antes da ata — a diferença entre os dois é só
quais dos três gates de `aprovar_projeto` se aplicam: o **termo de aceite
de publicação** (`TermoPublicacao`, assinado em `/meu-tcc/`) é SEMPRE
obrigatório nos dois casos (é consentimento de publicação, não uma
correção — sem ele um TCC II "aprovado direto" concluiria sem nunca poder
aparecer no catálogo público, que filtra por `termo_publicacao__isnull=
False`); o **checklist de correções** (`ItemCorrecao`, todos concluídos) e a
**versão final revisada** (`Submissao.atualizada_em` depois da `data_hora`
da `Banca` `REALIZADA` mais recente — pedido explícito do usuário,
2026-09-22) só se aplicam quando o resultado foi `Aprovado com Ressalvas`.
`aprovar_projeto` também recebe **nota final e parecer escrito**
(obrigatórios, pedido explícito do usuário, 2026-09-23), que SUBSTITUEM o
que a banca registrou na defesa (gravados direto em `Banca.nota`/
`Banca.comentario`, sem campo próprio em `Projeto`). Em qualquer um dos
caminhos (TCC I automático ou TCC II via `aprovar_projeto`), gerar a `Ata`
notifica a SUGRAD no mesmo passo. Quando a ata de um TCC I `Aprovado` é
aprovada pela SUGRAD, `criar_tcc_ii_automatico` cria o TCC II na hora (mesmo
aluno/orientador, `anterior` apontando pro TCC I, sem checar limite de
vagas); um professor também pode criar um TCC II manualmente a qualquer
momento para um aluno sem TCC I no sistema (`criar_tcc_ii_manual`,
checando limite de vagas). **A ata de um `Reprovado` também vai para o
Painel SUGRAD** (mesmo fluxo de aprovar/devolver), mas aprová-la NÃO muda
`Projeto.status` — ele continua `Reprovado`, com `reabrir_projeto`/
`cancelar_projeto` disponíveis do mesmo jeito de sempre; "aprovar" ali é só
a SUGRAD confirmando o recebimento do documento.

1. **`Em Andamento`:** Aluno aceito e elaborando o trabalho.
2. **`Aguardando Defesa`:** Aluno envia PDF/Editável; **acréscimo posterior,
   pedido explícito do usuário (2026-09-23):** o orientador revisa a versão
   enviada (`services.revisar_submissao`, "Aprovar versão"/"Pedir ajuste",
   pode se repetir em várias rodadas) e só depois de aprovar consegue
   agendar a banca (`apps/bancas`, Bloco D — `agendar_banca` recusa
   enquanto a versão atual não estiver aprovada).
3. **`Aprovado com Ressalvas`:** Defesa realizada com nota e comentários (uma
   nota geral da banca, não uma por membro — ver regra 3), exclusivo do TCC
   II (acréscimo posterior, 2026-09-24 — ver acima) — abre o checklist de
   correções, além do termo e da nota/parecer finais que qualquer TCC II
   aprovado precisa.
4. **`Aprovado`:** Resultado direto da banca (TCC I e TCC II) OU o que
   `aprovar_projeto` grava ao confirmar um TCC II que estava "com
   ressalvas". Para o TCC I, chegar aqui já basta — a `Ata` sai na hora,
   sem nenhuma confirmação do orientador (acréscimo posterior, 2026-09-24:
   "a Confirmação da correção em Linha do tempo de um aluno em TCC I não é
   necessária", pedido explícito do usuário). Para o TCC II, `aprovar_projeto`
   ("Confirmação da correção") ainda precisa rodar antes da ata — exige
   nota final/parecer e o termo de publicação sempre, mais checklist/versão
   revisada só se o caminho foi "com ressalvas" (ver acima).
5. **`Concluído`:** SUGRAD aprova a Ata no Painel SUGRAD (`aprovar_ata`,
   `/painel/sugrad/`, Bloco E, implementado) de um projeto `Aprovado`. Se a
   ata era de um TCC I, o TCC II é criado automaticamente nesse momento
   (Bloco F); se já era de um TCC II, o ciclo do aluno termina ali —
   nenhum "TCC III" é criado.
6. **`Reprovado`:** Defesa sem aprovação — a `Ata` sai na hora (acréscimo
   posterior, 2026-09-24: "em ambos os casos [aprovado ou reprovado]
   gera-se uma ata", pedido explícito do usuário) e também vai para o
   Painel SUGRAD, mas aprovar essa ata não muda o status. O orientador
   reabre (volta a `Em Andamento`) ou cancela definitivamente (`Cancelado`)
   — disponível independentemente do estado da revisão da ata.
7. **`Cancelado`:** Estado terminal — nenhuma ação definida a partir daqui
   (lacuna registrada, spec do Bloco D §2).

---

## 🗺️ Fases

O projeto é planejado e revisado em fases, uma spec e um plano por fase, em
`docs/superpowers/specs/` e `docs/superpowers/plans/`.

O domínio inteiro está mapeado em oito blocos (ver §12 do spec da Fase 1),
para que as fronteiras de cada fase sejam escolhas conscientes:

* **A — Fundação e contas** (concluído): esqueleto Django em Docker,
  modelo de usuário, perfis, áreas, convites, login/logout, recuperação de
  senha, painel de perfil, painel da coordenação, comando de semeadura.
* **B — temas e alocação (concluído)**: mural de temas, painel do professor
  para publicar/editar/desativar tema, candidatura do aluno com até três
  opções em cascata (prazo automático via Celery Beat), fila de aceite/recusa
  do professor, criação do `Projeto` de TCC I no aceite, limite de vagas com
  exceção autorizada pela coordenação, e painel da coordenação para trocar
  orientador e conceder/revogar limite.
* **C — TCC I (concluído)**: modelo `Submissao` (PDF + editável, sem
  histórico de versões — reenvio substitui e incrementa `versao`), tela do
  aluno para enviar/reenviar (`/meu-tcc/`) e visibilidade do estado de envio
  para o orientador em `/orientacoes/`. Não fecha a transição de
  `Projeto.status` para `Aguardando Defesa` — essa transição também depende
  do agendamento de uma `Banca` (Bloco D).
* **D — bancas e avaliação (concluído)**: `Banca`/`MembroBanca`
  (`apps/bancas`); agendar/editar/cancelar banca; registrar resultado (uma
  nota geral, não por membro — ver regra 3); a partir de `Reprovado`,
  reabrir o projeto ou cancelá-lo definitivamente (`Cancelado`, status novo).
  Sem `Avaliacao` por membro, sem checklist de correções (Bloco F).
* **E — atas e SUGRAD (concluído)**: `aprovar_projeto` fecha
  `Aprovado com Ressalvas → Aprovado` para o TCC I, sem checklist (decisão
  do brainstorming: checklist/termo de publicação são só do TCC II,
  Bloco F). `gerar_ata` (`apps/documentos`, PDF via WeasyPrint, numeração
  `NNN/AAAA`) roda no mesmo passo; `aprovar_ata`/`devolver_ata`
  (`/painel/sugrad/`, permissão por PAPEL — único caso do sistema além de
  `is_coordenador`) fecham `Aprovado → Concluído` ou devolvem com
  comentário (`RevisaoSUGRAD`, uma linha só por `Ata`, sem histórico).
* **F — TCC II (concluído)**: `criar_tcc_ii_automatico` (a partir de um TCC I
  `Concluído`, sem checar limite de vagas, `anterior` self-FK ligando os
  dois) e `criar_tcc_ii_manual` (professor cria do zero para aluno sem TCC I
  no sistema, casca sobre `criar_projeto_sob_limite`, checando limite).
  `coorientador`/`coorientador_externo` no `Projeto` (informativo, mutuamente
  exclusivo). Para o TCC II, `aprovar_projeto` exige o checklist
  (`ItemCorrecao`, `apps/bancas`) todo concluído, o `TermoPublicacao`
  assinado pelo aluno (`/meu-tcc/`) e a versão final revisada enviada
  (`Submissao` reenviada depois da banca, acréscimo posterior pedido pelo
  usuário) antes de aprovar; aprovar a ata de um TCC I dispara a criação
  automática do TCC II, aprovar a de um TCC II
  termina o ciclo (sem "TCC III"). Notificação por e-mail ao aluno na
  criação do TCC II e a cada item de correção novo. **Acréscimo posterior,
  pedido explícito do usuário:** `criar_tcc_i_manual`, espelhando
  `criar_tcc_ii_manual` — exceção nova à regra inegociável nº 8 (ver acima)
  — e a tela unificada "Criar nova orientação" em `/orientacoes/`
  (`views.criar_orientacao_manual_view`), que deixa o professor escolher
  TCC I ou TCC II antes de preencher aluno/tema.
* **G — catálogo e calendário públicos (concluído)**: `apps/publico`, sem
  models próprios — `/catalogo/` (TCCs `Concluído` do TCC_II com termo
  assinado, Título/Resumo vindos de `Projeto.tema`, filtro por área do
  orientador e por ano) e `/calendario/` (bancas `Agendada` com data
  futura), ambas sem login. Reabre o Bloco F: `Projeto.tema` passa a
  existir também no TCC_II (herdado do TCC I na criação automática,
  escolhido pelo professor — um tema seu — na manual). Reabre o Bloco C:
  `enviar_submissao` aceita reenvio também em `Aprovado com Ressalvas`
  quando `etapa=TCC_II`, pra depositar a versão corrigida pós-banca.
* **H — API DRF (concluído)**: `djangorestframework` + `drf-spectacular`
  instalados. `/api/v1/catalogo/` e `/api/v1/calendario/` — só leitura,
  sem autenticação, `ReadOnlyModelViewSet` (list + retrieve) sobre
  `services.catalogo_publico`/`calendario_publico` (Bloco G, nenhuma
  regra de elegibilidade reimplementada). Serializers explícitos, não
  `ModelSerializer` — nenhum campo novo do model vaza sem decisão
  própria. Paginado (20/página). `/api/schema/` (schema OpenAPI) e
  `/api/docs/` (Swagger UI) — nenhuma das duas entra nas cinco suítes
  transversais de acessibilidade (UI de terceiro, `drf-spectacular`).

Antes de assumir que uma regra de negócio, modelo ou tela já existe, confira a
qual bloco ela pertence e se aquele bloco já foi implementado.

---

## 🧪 Disciplina de Testes

Convenções de engenharia para os Blocos C em diante, tiradas de padrões que se
repetiram nas revisões do Bloco B:

* **Uma checagem nova só está provada por mutação, nunca pela suíte verde.**
  Rodar a suíte com o código certo não diz nada sobre o código errado. Prove
  removendo de propósito a checagem (a permissão, o filtro, a trava) e
  confirmando que algum teste reprova; só então desfaça a remoção. "A suíte
  passou" não é evidência de que a checagem nova é testada.
* **Uma checagem vizinha pode mascarar a ausência da checagem nova.** Uma
  trava de outra função, ou de outro elemento da mesma tela, às vezes absorve
  o efeito da mutação sem que nenhum teste perceba, e a suíte inteira continua
  verde com a checagem nova ausente. A defesa é sempre a mesma: mutar e olhar
  a saída do teste, nunca inferir cobertura pela suíte passando.
* **Uma citação de arquivo:linha só vale se conferida no momento em que é
  escrita.** Um commit anterior pode ter deslocado o arquivo, e uma citação
  copiada de memória (ou de uma revisão anterior) fica errada em silêncio. Leia
  o código real antes de citar a linha, não confie numa citação já pronta.
