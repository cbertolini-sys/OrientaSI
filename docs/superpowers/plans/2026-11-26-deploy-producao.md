# Deploy de produção versionado — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Versionar a configuração de produção, corrigir o endpoint do MinIO (uploads hoje quebrados por certificado autoassinado), criar backup diário e um deploy de um comando, e publicar o trabalho local pendente por esse fluxo.

**Architecture:** `docker-compose.prod.yml` e `Caddyfile` saem do servidor e entram na raiz do repositório (a raiz preserva o nome de projeto Compose `orientasi` e, com ele, os volumes existentes). O MinIO passa a ser servido pelo Caddy em `orientasi.ufsm.br:9000` com o certificado Let's Encrypt do domínio. `scripts/backup.sh` roda no servidor (cron + deploy); `scripts/deploy.sh` roda na máquina do desenvolvedor e executa, por SSH com chave dedicada, pull → backup → build → migrate → up → healthcheck → limpeza.

**Tech Stack:** Bash, Docker Compose v2, Caddy 2, PostgreSQL 16 (`pg_dump`/`pg_restore`), MinIO + `mc` (build `-cpuv1`), OpenSSH.

**Spec:** `docs/superpowers/specs/2026-11-26-deploy-producao-design.md`

## Global Constraints

- Idioma: comentários, mensagens dos scripts, documentação e commits em português (pt-br).
- Servidor: `orientasi@200.132.38.191`, repositório em `~/OrientaSI`, sem sudo sem senha; usuário no grupo `docker`.
- Domínio: `https://orientasi.ufsm.br` (alias de `orientasi.cfw.ufsm.br`).
- Arquivos de produção na **raiz** do repositório (nunca em subpasta): o projeto Compose precisa continuar se chamando `orientasi`.
- O `.env` de produção nunca entra no git; nenhum segredo em linha de comando, log ou arquivo versionado.
- Imagem do `mc` em produção: `quay.io/minio/mc:RELEASE.2025-08-13T08-35-41Z-cpuv1` (CPU do servidor sem x86-64-v2).
- Backup: `~/backups/AAAA-MM-DD_HHMMSS/{banco.dump,arquivos/}`, retenção 14 dias, cron `30 3 * * *`.
- Chave SSH de deploy: `~/.ssh/orientasi_deploy` (ed25519).
- Push para o GitHub e qualquer escrita no servidor só depois da autorização explícita do usuário (Task 5).
- Fora do escopo: SMTP, CI, H9, mudanças em `config/settings.py`.

## Mapa de arquivos

| Arquivo | Ação | Responsabilidade |
|---|---|---|
| `docker-compose.prod.yml` | criar (cópia do servidor) | stack de produção |
| `Caddyfile` | criar (versão do servidor + correção) | proxy reverso, TLS, MinIO na 9000 |
| `.env.prod.example` | criar | documenta variáveis de produção |
| `scripts/backup.sh` | criar | dump + espelho do bucket + retenção |
| `scripts/deploy.sh` | criar | publica `origin/main` no servidor |
| `README.md` | modificar | seção "Deploy (produção)" |
| `CLAUDE.md` | modificar | comandos de deploy/backup e stack de produção |

Os commits seguem o combinado com o usuário: **um** commit do trabalho pendente (Task 1) e **um** commit de infraestrutura no fim da Task 4 (spec + plano + Tasks 2–4).

---

### Task 1: Validar e commitar o trabalho pendente

**Files:**
- Commit: os 86 arquivos hoje modificados/não rastreados, **exceto** `docs/superpowers/specs/2026-11-26-deploy-producao-design.md` e este plano (vão no commit da Task 4).

**Interfaces:**
- Produces: `main` local com o trabalho pendente commitado, suíte verde.

- [ ] **Step 1: Garantir a stack de dev no ar**

Run: `docker compose ps --format '{{.Service}} {{.Status}}'`
Expected: `web`, `db`, `redis`, `minio` com `Up`.

- [ ] **Step 2: Rodar a suíte completa**

Run: `docker compose exec web pytest -q`
Expected: todos passam. **Se algum teste falhar: parar e reportar ao usuário a saída dos que falharam. Não corrigir por conta própria** — é trabalho do usuário em andamento.

- [ ] **Step 3: Lint e formatação**

Run: `docker compose exec web ruff check . && docker compose exec web black --check .`
Expected: `All checks passed!` e `... files would be left unchanged.` Se o black apontar arquivos, reportar ao usuário antes de formatar.

- [ ] **Step 4: Conferir que nenhum segredo entra no commit**

Run: `git status --porcelain | grep -iE '\.env$|settings\.local|user\.txt|\.pem|id_ed25519'`
Expected: nenhuma saída.

- [ ] **Step 5: Commit**

```bash
git add -A
git reset -q docs/superpowers/specs/2026-11-26-deploy-producao-design.md docs/superpowers/plans/2026-11-26-deploy-producao.md
git commit -m "$(cat <<'EOF'
Linha do tempo, revisão pré-banca, confirmação de tema do TCC II e resultado direto de banca

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
git status --porcelain
```

Expected: o `git status` final lista só o spec e o plano (`??`).

---

### Task 2: Versionar a configuração de produção com o MinIO corrigido

**Files:**
- Create: `docker-compose.prod.yml` (cópia byte a byte do servidor)
- Create: `Caddyfile`
- Create: `.env.prod.example`

**Interfaces:**
- Produces: serviço `caddy` publicando `80`, `443`, `9000`; bloco `orientasi.ufsm.br:9000 → minio:9000`; serviços `db` (usuário/banco `orientasi`), `minio`, `web`, `celery_worker`, `celery_beat`, `minio_init`; rede padrão `orientasi_default`.

- [ ] **Step 1: Copiar o compose de produção do servidor (só leitura no servidor)**

```bash
export SSHPASS='<senha fornecida pelo usuário na conversa>'
sshpass -e scp -o PubkeyAuthentication=no orientasi@200.132.38.191:OrientaSI/docker-compose.prod.yml ./docker-compose.prod.yml
sshpass -e ssh -o PubkeyAuthentication=no orientasi@200.132.38.191 'sha256sum OrientaSI/docker-compose.prod.yml'
shasum -a 256 docker-compose.prod.yml
```

Expected: os dois hashes iguais. O arquivo não é editado.

- [ ] **Step 2: Escrever o `Caddyfile`**

Conteúdo completo (tabs na indentação):

```
# Proxy reverso de produção (servidor 200.132.38.191, orientasi.ufsm.br).
# Versionado a partir de 2026-11-26; antes vivia só no servidor. Ver
# docs/superpowers/specs/2026-11-26-deploy-producao-design.md.

# default_sni (opcoes globais): um cliente que conecta pelo IP literal
# (curl, boa parte dos navegadores) geralmente NAO manda SNI no
# ClientHello -- RFC 6066 define SNI para hostname, nao IP. Sem isto, o
# handshake do bloco de IP abaixo trava com clientes sem SNI.
{
	default_sni 200.132.38.191
}

# Site principal -- dominio real (orientasi.ufsm.br, alias de
# orientasi.cfw.ufsm.br, configurado no DNS da UFSM em 2026-09-24),
# TLS automatico via Let's Encrypt. Caddy cuida do redirect http->https
# sozinho para blocos com hostname (automatic HTTPS).
orientasi.ufsm.br {
	reverse_proxy web:8000
}

# MinIO (API S3) no mesmo dominio, porta 9000, com o MESMO certificado
# Let's Encrypt do bloco acima (certificado e por hostname, nao por porta;
# o desafio ACME continua nas portas 80/443). E o endpoint que o boto3 usa
# tanto para gravar (de dentro do Docker, via hairpin NAT) quanto para
# montar as URLs assinadas que o navegador segue -- S3_ENDPOINT no .env.
# Antes era https://200.132.38.191:9000 com `tls internal` (autoassinado):
# o boto3 recusava o certificado e NENHUM upload funcionava em producao.
# O reverse_proxy preserva o cabecalho Host, entao a assinatura SigV4
# calculada para orientasi.ufsm.br:9000 confere no MinIO.
orientasi.ufsm.br:9000 {
	reverse_proxy minio:9000
}

# Acesso direto por IP continua disponivel (self-signed) -- fallback de
# diagnostico, mantido do deploy original antes do dominio existir.
https://200.132.38.191 {
	tls internal
	reverse_proxy web:8000
}

http://200.132.38.191 {
	redir https://200.132.38.191{uri} permanent
}
```

- [ ] **Step 3: Validar o `Caddyfile`**

Run:
```bash
docker run --rm -v "$PWD/Caddyfile:/etc/caddy/Caddyfile:ro" caddy:2-alpine \
  caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile
docker run --rm -v "$PWD/Caddyfile:/etc/caddy/Caddyfile:ro" caddy:2-alpine \
  caddy fmt /etc/caddy/Caddyfile | diff - Caddyfile && echo "formatado"
```
Expected: `Valid configuration` e `formatado`. Se o `fmt` divergir só em espaços, aplicar a saída do `fmt` ao arquivo.

- [ ] **Step 4: Validar o compose**

Run: `docker compose -f docker-compose.prod.yml config -q && echo ok`
Expected: `ok` (usa o `.env` de dev local só para resolver variáveis; nada sobe).

- [ ] **Step 5: Escrever `.env.prod.example`**

```
# Variáveis do servidor de produção (orientasi.ufsm.br). Copie para `.env`
# na raiz do repositório NO SERVIDOR, `chmod 600 .env`, e preencha os
# segredos. O `.env` real nunca entra no git.
AMBIENTE=producao

# Gerar com: python -c "import secrets; print(secrets.token_urlsafe(50))"
SECRET_KEY=

# A senha do DATABASE_URL tem que ser a mesma de POSTGRES_PASSWORD.
POSTGRES_PASSWORD=
DATABASE_URL=postgres://orientasi:SENHA_DO_POSTGRES@db:5432/orientasi

# `localhost` é usado pelo healthcheck do container web.
ALLOWED_HOSTS=orientasi.ufsm.br,orientasi.cfw.ufsm.br,200.132.38.191,localhost
REDIS_URL=redis://redis:6379/0
URL_BASE=https://orientasi.ufsm.br

# E-mail: enquanto o SMTP não estiver configurado, o backend de console
# manda os e-mails só para o log do container (`docker compose logs`).
# EMAIL_HOST é obrigatório em produção mesmo com o backend de console.
EMAIL_BACKEND=django.core.mail.backends.console.EmailBackend
EMAIL_HOST=smtp-nao-configurado.local
EMAIL_PORT=587
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
DEFAULT_FROM_EMAIL=nao-responda@orientasi.local

# MinIO: endpoint público com o certificado Let's Encrypt do domínio
# (bloco orientasi.ufsm.br:9000 do Caddyfile). As mesmas credenciais são o
# usuário root do MinIO (docker-compose.prod.yml).
S3_ENDPOINT=https://orientasi.ufsm.br:9000
S3_BUCKET=orientasi
S3_ACCESS_KEY=
S3_SECRET_KEY=
```

- [ ] **Step 6: Conferir que o exemplo cobre todas as variáveis do servidor (nomes só, sem valores)**

Run:
```bash
export SSHPASS='<senha fornecida pelo usuário na conversa>'
comm -23 \
  <(sshpass -e ssh -o PubkeyAuthentication=no orientasi@200.132.38.191 'cut -d= -f1 OrientaSI/.env | sort') \
  <(grep -E '^[A-Z0-9_]+=' .env.prod.example | cut -d= -f1 | sort)
```
Expected: nenhuma saída (toda variável do servidor está no exemplo).

---

### Task 3: `scripts/backup.sh`

**Files:**
- Create: `scripts/backup.sh` (executável)

**Interfaces:**
- Consumes: serviço `db` e `minio` do compose (Task 2), `.env` com `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_BUCKET`.
- Produces: `scripts/backup.sh` sem argumentos, executado da raiz do repositório; variáveis opcionais `ARQUIVO_COMPOSE` (padrão `docker-compose.prod.yml`), `REDE_DOCKER` (`orientasi_default`), `IMAGEM_MC` (imagem `-cpuv1`), `DIR_BACKUPS` (`$HOME/backups`), `RETENCAO_DIAS` (`14`), `ARQUIVO_ENV` (`.env`). Sai com código ≠ 0 em qualquer falha.

- [ ] **Step 1: Rodar o teste antes do script existir**

Run:
```bash
B="$(mktemp -d)/backups"
ARQUIVO_COMPOSE=docker-compose.yml IMAGEM_MC=minio/mc DIR_BACKUPS="$B" scripts/backup.sh; echo "saida=$?"
```
Expected: `No such file or directory`, `saida=127`.

- [ ] **Step 2: Escrever o script**

```bash
#!/usr/bin/env bash
# Backup do OrientaSI: dump do Postgres + espelho do bucket do MinIO, com
# retenção. Roda no servidor de produção, a partir da raiz do repositório,
# sem sudo. Chamado pelo cron (todo dia, 3h30) e pelo scripts/deploy.sh
# antes do migrate. Ver docs/superpowers/specs/2026-11-26-deploy-producao-design.md §4.
#
# Restauração (manual):
#   banco:    docker compose -f docker-compose.prod.yml exec -T db \
#               pg_restore --clean --if-exists -U orientasi -d orientasi < banco.dump
#   arquivos: mesmo `docker run` do mc abaixo, com `mc mirror /saida origem/orientasi`.
set -euo pipefail

ARQUIVO_COMPOSE="${ARQUIVO_COMPOSE:-docker-compose.prod.yml}"
REDE_DOCKER="${REDE_DOCKER:-orientasi_default}"
IMAGEM_MC="${IMAGEM_MC:-quay.io/minio/mc:RELEASE.2025-08-13T08-35-41Z-cpuv1}"
DIR_BACKUPS="${DIR_BACKUPS:-$HOME/backups}"
RETENCAO_DIAS="${RETENCAO_DIAS:-14}"
ARQUIVO_ENV="${ARQUIVO_ENV:-.env}"

agora() { date '+%Y-%m-%dT%H:%M:%S'; }

ler_env() {
    # Lê uma variável do .env por grep, sem `source`: senhas com $, & ou
    # aspas quebrariam o shell. Tira aspas em volta, se houver.
    local valor
    valor="$(grep -E "^$1=" "$ARQUIVO_ENV" | tail -n1 | cut -d= -f2- || true)"
    valor="${valor%\"}"
    valor="${valor#\"}"
    valor="${valor%\'}"
    valor="${valor#\'}"
    printf '%s' "$valor"
}

ACESSO_S3="$(ler_env S3_ACCESS_KEY)"
SEGREDO_S3="$(ler_env S3_SECRET_KEY)"
S3_BUCKET="$(ler_env S3_BUCKET)"
S3_BUCKET="${S3_BUCKET:-orientasi}"
[ -n "$ACESSO_S3" ] || { echo "S3_ACCESS_KEY ausente em $ARQUIVO_ENV" >&2; exit 1; }
[ -n "$SEGREDO_S3" ] || { echo "S3_SECRET_KEY ausente em $ARQUIVO_ENV" >&2; exit 1; }
export ACESSO_S3 SEGREDO_S3 S3_BUCKET

destino="$DIR_BACKUPS/$(date '+%Y-%m-%d_%H%M%S')"
mkdir -p "$DIR_BACKUPS"
mkdir "$destino" "$destino/arquivos"
echo "[$(agora)] backup em $destino"

# Banco: formato custom (-Fc), validado com pg_restore --list.
docker compose -f "$ARQUIVO_COMPOSE" exec -T db \
    pg_dump -U orientasi -Fc orientasi > "$destino/banco.dump"
test -s "$destino/banco.dump"
docker compose -f "$ARQUIVO_COMPOSE" exec -T db \
    pg_restore --list < "$destino/banco.dump" > /dev/null
echo "banco: $(du -h "$destino/banco.dump" | cut -f1)"

# Arquivos: --user com o uid de quem roda, senão os arquivos saem com dono
# root e a limpeza de retenção abaixo (sem sudo) não consegue apagá-los.
# Credenciais entram por variável de ambiente (-e NOME, sem valor na linha
# de comando), nunca como argumento.
docker run --rm --network "$REDE_DOCKER" --user "$(id -u):$(id -g)" \
    -e ACESSO_S3 -e SEGREDO_S3 -e S3_BUCKET \
    -v "$destino/arquivos:/saida" --entrypoint sh "$IMAGEM_MC" -c '
        mc --config-dir /tmp/mc alias set origem http://minio:9000 "$ACESSO_S3" "$SEGREDO_S3" > /dev/null &&
        mc --config-dir /tmp/mc mirror --quiet "origem/$S3_BUCKET" /saida > /dev/null'
echo "arquivos: $(find "$destino/arquivos" -type f | wc -l | tr -d ' ') objeto(s)"

find "$DIR_BACKUPS" -mindepth 1 -maxdepth 1 -type d -mtime +"$RETENCAO_DIAS" -exec rm -rf {} +
echo "[$(agora)] backup concluído"
```

Run: `chmod +x scripts/backup.sh`

- [ ] **Step 3: Lint**

Run: `docker run --rm -v "$PWD:/mnt:ro" koalaman/shellcheck:stable /mnt/scripts/backup.sh && echo limpo`
Expected: `limpo`.

- [ ] **Step 4: Rodar contra a stack de dev**

Run (mesmo comando do Step 1; `mktemp -d` cai em `/var/folders`, que o Docker Desktop compartilha por padrão):
```bash
B="$(mktemp -d)/backups"
ARQUIVO_COMPOSE=docker-compose.yml IMAGEM_MC=minio/mc DIR_BACKUPS="$B" scripts/backup.sh; echo "saida=$?"
ls -la "$B"/*/ ; ls -la "$B"/*/arquivos | head
```
Expected: `backup concluído`, `saida=0`, `banco.dump` não vazio, `arquivos/` com dono do usuário local (não `root`) e com os objetos do bucket de dev.

- [ ] **Step 5: Provar que as travas reprovam (mutação)**

Run:
```bash
B="$(mktemp -d)/backups"; mkdir -p "$B"
# credencial ausente -> aborta antes de criar pasta
printf 'S3_BUCKET=orientasi\n' > "$B/env-sem-chave"
ARQUIVO_ENV="$B/env-sem-chave" ARQUIVO_COMPOSE=docker-compose.yml IMAGEM_MC=minio/mc DIR_BACKUPS="$B" scripts/backup.sh; echo "saida=$?"
# serviço de banco inexistente -> pg_dump falha, script aborta
printf 'services: {}\n' > "$B/compose-vazio.yml"
ARQUIVO_COMPOSE="$B/compose-vazio.yml" IMAGEM_MC=minio/mc DIR_BACKUPS="$B" scripts/backup.sh; echo "saida=$?"
# retenção: pasta "velha" é apagada
mkdir "$B/2000-01-01_000000" && touch -t 200001010000 "$B/2000-01-01_000000"
ARQUIVO_COMPOSE=docker-compose.yml IMAGEM_MC=minio/mc DIR_BACKUPS="$B" scripts/backup.sh > /dev/null; ls "$B" | grep -c 2000-01-01 || true
rm -rf "$B"
```
Expected: `S3_ACCESS_KEY ausente`, `saida=1`; depois erro do compose e `saida≠0`; por fim `0` (a pasta de 2000 foi apagada).

---

### Task 4: `scripts/deploy.sh`, documentação e commit de infraestrutura

**Files:**
- Create: `scripts/deploy.sh` (executável)
- Modify: `README.md` (nova seção depois de "## Testes")
- Modify: `CLAUDE.md` (seção "🛠️ Comandos de Desenvolvimento" e "🏗️ Arquitetura de Containers")

**Interfaces:**
- Consumes: `docker-compose.prod.yml`, `Caddyfile` (Task 2), `scripts/backup.sh` (Task 3).
- Produces: `scripts/deploy.sh` sem argumentos; variáveis opcionais `DEPLOY_HOST` (`orientasi@200.132.38.191`), `DEPLOY_CHAVE` (`$HOME/.ssh/orientasi_deploy`), `DEPLOY_DIR` (`OrientaSI`), `DEPLOY_URL` (`https://orientasi.ufsm.br`).

- [ ] **Step 1: Escrever o script**

```bash
#!/usr/bin/env bash
# Publica origin/main no servidor de produção do OrientaSI.
# Roda na máquina do desenvolvedor, a partir de qualquer pasta do repositório.
# Ver docs/superpowers/specs/2026-11-26-deploy-producao-design.md §5.
#
# Rollback (manual): no servidor, `git checkout <commit-anterior>`, depois
# `docker compose -f docker-compose.prod.yml build && ... up -d`; se uma
# migração estragou dados, restaurar o banco.dump do backup que este script
# fez antes do migrate (~/backups/, ver scripts/backup.sh).
set -euo pipefail

DEPLOY_HOST="${DEPLOY_HOST:-orientasi@200.132.38.191}"
DEPLOY_CHAVE="${DEPLOY_CHAVE:-$HOME/.ssh/orientasi_deploy}"
DEPLOY_DIR="${DEPLOY_DIR:-OrientaSI}"
DEPLOY_URL="${DEPLOY_URL:-https://orientasi.ufsm.br}"

falhar() {
    echo "deploy abortado: $*" >&2
    exit 1
}

cd "$(git rev-parse --show-toplevel)"

# O servidor faz `git pull` de origin/main: publicar qualquer outra coisa
# que não seja exatamente esse commit seria publicar algo diferente do que
# o desenvolvedor está vendo.
[ "$(git branch --show-current)" = "main" ] || falhar "a branch atual não é a main."
[ -z "$(git status --porcelain)" ] || falhar "há mudanças sem commit (veja git status)."
git fetch --quiet origin main
[ "$(git rev-parse HEAD)" = "$(git rev-parse origin/main)" ] ||
    falhar "o commit local é diferente de origin/main (falta push ou pull)."

commit="$(git rev-parse --short HEAD)"
echo "Publicando $commit em $DEPLOY_HOST ..."

ssh -i "$DEPLOY_CHAVE" -o IdentitiesOnly=yes -o BatchMode=yes "$DEPLOY_HOST" \
    bash -s -- "$DEPLOY_DIR" "$commit" <<'REMOTO'
set -euo pipefail
cd "$HOME/$1"
compose() { docker compose -f docker-compose.prod.yml "$@"; }

echo "== git pull"
git pull --ff-only origin main
publicado="$(git rev-parse --short HEAD)"
[ "$publicado" = "$2" ] || { echo "servidor ficou em $publicado, esperado $2" >&2; exit 1; }

echo "== backup"
scripts/backup.sh

echo "== build"
compose build

echo "== migrate"
compose run --rm web python manage.py migrate --noinput

echo "== up"
compose up -d --remove-orphans
# O Caddyfile entra por bind mount de arquivo único: o git pull troca o
# inode e o container continuaria lendo a versão antiga. Recriar é barato.
compose up -d --force-recreate caddy

echo "== aguardando o web ficar healthy"
estado=""
for _ in $(seq 1 24); do
    estado="$(docker inspect -f '{{.State.Health.Status}}' "$(compose ps -q web)")"
    [ "$estado" = "healthy" ] && break
    sleep 5
done
if [ "$estado" != "healthy" ]; then
    echo "web não ficou healthy (estado: $estado)" >&2
    compose logs --tail 50 web >&2
    exit 1
fi

echo "== limpeza"
docker image prune -f > /dev/null
docker builder prune -f > /dev/null
df -h / | tail -1
REMOTO

echo "== verificação externa"
curl -fsS --max-time 20 -o /dev/null "$DEPLOY_URL/saude/" || falhar "$DEPLOY_URL/saude/ não respondeu."
echo "Deploy de $commit concluído: $DEPLOY_URL"
```

Run: `chmod +x scripts/deploy.sh`

- [ ] **Step 2: Lint**

Run: `docker run --rm -v "$PWD:/mnt:ro" koalaman/shellcheck:stable /mnt/scripts/deploy.sh /mnt/scripts/backup.sh && echo limpo`
Expected: `limpo`.

- [ ] **Step 3: Documentação — `README.md`**

Inserir depois da seção `## Testes` (antes de `## Stack`):

````markdown
## Deploy (produção)

Produção roda em `https://orientasi.ufsm.br` (servidor da UFSM,
`200.132.38.191`), com `docker-compose.prod.yml` + `Caddyfile` da raiz do
repositório. O `.env` de produção existe só no servidor (modelo em
`.env.prod.example`).

```bash
git push origin main
scripts/deploy.sh
```

O script recusa publicar fora da `main`, com mudanças sem commit ou com o
commit local diferente de `origin/main`. No servidor ele faz `git pull`,
backup, build, `migrate`, `up -d`, espera o healthcheck e limpa imagens
antigas. Acesso por SSH com a chave `~/.ssh/orientasi_deploy`.

**Backup:** `scripts/backup.sh` roda todo dia às 3h30 (cron do usuário
`orientasi`) e a cada deploy, em `~/backups/AAAA-MM-DD_HHMMSS/`
(`banco.dump` + `arquivos/`), com 14 dias de retenção. Restauração e
rollback: comentários no topo de `scripts/backup.sh` e `scripts/deploy.sh`.
````

- [ ] **Step 4: Documentação — `CLAUDE.md`**

Na seção "🛠️ Comandos de Desenvolvimento", depois do item "Logs do Celery", acrescentar:

```markdown
* **Deploy em produção:** `scripts/deploy.sh` (da máquina do desenvolvedor,
  depois do `git push`; ver README, seção "Deploy"). Produção usa
  `docker-compose.prod.yml` + `Caddyfile` da raiz — ficam na raiz porque o
  nome do projeto Compose (`orientasi`) vem do diretório e nomeia os volumes
  de dados; mover os arquivos subiria volumes vazios.
* **Backup de produção:** `scripts/backup.sh` (no servidor; cron diário 3h30
  e a cada deploy, `~/backups/`, 14 dias).
```

Na seção "🏗️ Arquitetura de Containers", depois do item `tailwind`, acrescentar:

```markdown
* **Produção** (`docker-compose.prod.yml`): os mesmos serviços sem
  `tailwind` (CSS compilado no build, etapa `prod` do Dockerfile), mais
  `caddy` — TLS Let's Encrypt de `orientasi.ufsm.br` na 443 e o MinIO em
  `orientasi.ufsm.br:9000` com o mesmo certificado (`S3_ENDPOINT`).
```

- [ ] **Step 5: Commit de infraestrutura**

```bash
git add docker-compose.prod.yml Caddyfile .env.prod.example scripts/backup.sh scripts/deploy.sh \
  README.md CLAUDE.md docs/superpowers/specs/2026-11-26-deploy-producao-design.md \
  docs/superpowers/plans/2026-11-26-deploy-producao.md
git commit -m "$(cat <<'EOF'
Deploy de produção versionado: compose, Caddyfile, backup e script de deploy

Corrige o endpoint do MinIO (orientasi.ufsm.br:9000 com o certificado
Let's Encrypt do domínio): o certificado autoassinado anterior fazia todo
upload falhar em produção.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
EOF
)"
git status --porcelain
```

Expected: `git status` vazio.

- [ ] **Step 6: Provar que as travas do deploy reprovam (mutação, antes do push)**

Todas com `DEPLOY_HOST=invalido.local`: mesmo que uma trava falhasse, o SSH não alcançaria servidor nenhum.

```bash
export DEPLOY_HOST=invalido.local
# 1. local à frente de origin/main (os dois commits ainda não têm push)
scripts/deploy.sh; echo "saida=$?"
# 2. mudança sem commit
touch sonda-deploy.tmp; scripts/deploy.sh; echo "saida=$?"; rm sonda-deploy.tmp
# 3. outra branch
git switch -q -c sonda-deploy; scripts/deploy.sh; echo "saida=$?"; git switch -q main; git branch -q -D sonda-deploy
unset DEPLOY_HOST
```

Expected, em ordem: `diferente de origin/main` / `saida=1`; `mudanças sem commit` / `saida=1`; `não é a main` / `saida=1`. Nenhuma linha `Publicando`.

---

### Task 5: Autorização e push

**Interfaces:**
- Produces: `origin/main` == `main` local.

- [ ] **Step 1: Pedir autorização ao usuário**

Mostrar `git log --oneline origin/main..main` (os dois commits) e perguntar explicitamente se pode fazer o push e, em seguida, mexer no servidor (Tasks 6–7). **Não seguir sem um "sim".**

- [ ] **Step 2: Push**

Run: `git push origin main && git status -sb | head -1`
Expected: `## main...origin/main` sem `ahead`.

---

### Task 6: Transição no servidor e primeiro deploy

**Interfaces:**
- Consumes: tudo das Tasks 2–5 já em `origin/main`.
- Produces: produção no commit novo, MinIO em `orientasi.ufsm.br:9000`, chave SSH instalada.

- [ ] **Step 1: Chave SSH dedicada**

```bash
[ -e ~/.ssh/orientasi_deploy ] || ssh-keygen -t ed25519 -f ~/.ssh/orientasi_deploy -N "" -C "deploy orientasi"
export SSHPASS='<senha fornecida pelo usuário na conversa>'
sshpass -e ssh-copy-id -i ~/.ssh/orientasi_deploy.pub -o PubkeyAuthentication=no orientasi@200.132.38.191
unset SSHPASS
ssh -i ~/.ssh/orientasi_deploy -o IdentitiesOnly=yes -o BatchMode=yes orientasi@200.132.38.191 'echo chave-ok'
```
Expected: `chave-ok`. A partir daqui, nenhum comando usa a senha.

- [ ] **Step 2: Dump manual de segurança e espaço em disco**

```bash
ssh -i ~/.ssh/orientasi_deploy -o IdentitiesOnly=yes orientasi@200.132.38.191 '
set -euo pipefail; cd ~/OrientaSI
mkdir -p ~/deploy-antigo
docker compose -f docker-compose.prod.yml exec -T db pg_dump -U orientasi -Fc orientasi > ~/deploy-antigo/banco-antes-do-deploy.dump
docker compose -f docker-compose.prod.yml exec -T db pg_restore --list < ~/deploy-antigo/banco-antes-do-deploy.dump > /dev/null
ls -la ~/deploy-antigo/banco-antes-do-deploy.dump
docker builder prune -f > /dev/null; df -h / | tail -1'
```
Expected: dump com ~100 KB, sem erro; disco com mais espaço livre que os 2,7 GB de antes.

- [ ] **Step 3: Tirar os arquivos não rastreados do caminho e ajustar o `.env`**

```bash
ssh -i ~/.ssh/orientasi_deploy -o IdentitiesOnly=yes orientasi@200.132.38.191 '
set -euo pipefail; cd ~/OrientaSI
cp -p .env ~/deploy-antigo/.env
mv docker-compose.prod.yml Caddyfile Caddyfile.bak-ip .env.bak-ip ~/deploy-antigo/
sed -i "s#^S3_ENDPOINT=.*#S3_ENDPOINT=https://orientasi.ufsm.br:9000#" .env
grep ^S3_ENDPOINT= .env
git status --porcelain'
```
Expected: `S3_ENDPOINT=https://orientasi.ufsm.br:9000` e `git status` vazio. Os containers continuam no ar (o Caddy mantém o inode antigo do Caddyfile aberto; o compose não é relido até o próximo comando).

- [ ] **Step 4: Primeiro deploy**

Run: `scripts/deploy.sh`
Expected: as etapas `== git pull` … `== limpeza` sem erro, `backup concluído`, migrações `bancas.0005` e `projetos.0008` aplicadas, `Deploy de <commit> concluído`.

**Ocorrido na execução (2026-11-26):** a primeira rodada imprimiu `Deploy de d47f68e concluído`, mas parou logo depois do backup — o `docker compose exec` do `pg_dump` herdou o stdin do `ssh` e consumiu o resto do script remoto, e o bash terminou com código 0. Nada além do `git pull` aconteceu (containers antigos seguiram no ar). Correção no commit seguinte: script remoto dentro de `{ ... }`, linha final `== remoto concluído` conferida pelo lado local, `pg_dump` lendo de `/dev/null`. O código do `deploy.sh` mostrado na Task 4 acima é a versão anterior à correção; a versão válida é a de `scripts/deploy.sh`. Testado com `ssh`/`docker`/`git` falsos e um `backup.sh` que engole o stdin de propósito: com a correção o deploy chega ao fim; sem o bloco `{ }` ele aborta com `o script remoto terminou antes do fim`.

**Se falhar depois do `migrate`:** não tentar de novo às cegas — ler o log, e se o banco precisar voltar, restaurar `~/deploy-antigo/banco-antes-do-deploy.dump`. **Se o Caddy não subir:** `docker compose -f docker-compose.prod.yml logs caddy` no servidor; o `Caddyfile` antigo está em `~/deploy-antigo/` para voltar.

---

### Task 7: Verificação e cron

- [ ] **Step 1: Site e certificado da 9000**

```bash
curl -fsS -o /dev/null -w 'site %{http_code}\n' https://orientasi.ufsm.br/saude/
curl -fsS -o /dev/null -w 'minio %{http_code}\n' https://orientasi.ufsm.br:9000/minio/health/live
```
Expected: `site 200` e `minio 200` — **sem `-k`**, ou seja, certificado válido nas duas portas.

- [ ] **Step 2: Sonda de storage pelo Django (o que hoje falha com `SSLError`): grava, lê, baixa de fora, apaga**

```bash
SAIDA="$(mktemp)"
ssh -i ~/.ssh/orientasi_deploy -o IdentitiesOnly=yes orientasi@200.132.38.191 'cd ~/OrientaSI && docker compose -f docker-compose.prod.yml exec -T web python manage.py shell -c "
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage as s
nome = s.save(\"sonda/__sonda_deploy__.txt\", ContentFile(b\"sonda-ok\"))
print(\"NOME\", nome)
print(\"LIDO\", s.open(nome).read().decode())
print(\"URL\", s.url(nome))
"' | tee "$SAIDA"
URL=$(grep ^URL "$SAIDA" | cut -d' ' -f2-)
NOME=$(grep ^NOME "$SAIDA" | cut -d' ' -f2-)
echo "BAIXADO $(curl -fsS "$URL")"
ssh -i ~/.ssh/orientasi_deploy -o IdentitiesOnly=yes orientasi@200.132.38.191 "cd ~/OrientaSI && docker compose -f docker-compose.prod.yml exec -T web python manage.py shell -c \"from django.core.files.storage import default_storage as s; s.delete('$NOME'); print('existe:', s.exists('$NOME'))\""
rm "$SAIDA"
```
Expected: `LIDO sonda-ok`; URL começando com `https://orientasi.ufsm.br:9000/orientasi/sonda/`; `BAIXADO sonda-ok` (o `curl` local, **sem `-k`**, segue a URL assinada); `existe: False` no fim.

- [ ] **Step 3: Instalar o cron (idempotente) e conferir o backup do deploy**

```bash
ssh -i ~/.ssh/orientasi_deploy -o IdentitiesOnly=yes orientasi@200.132.38.191 '
( crontab -l 2>/dev/null | grep -v "scripts/backup.sh" || true
  echo "30 3 * * * cd \$HOME/OrientaSI && scripts/backup.sh >> \$HOME/backups/backup.log 2>&1"
) | crontab -
crontab -l
ls -la ~/backups/*/ | head -20'
```
Expected: uma linha de cron com `scripts/backup.sh`; o backup feito pelo deploy com `banco.dump` não vazio e `arquivos/`.

- [ ] **Step 4: Disco**

Run: `ssh -i ~/.ssh/orientasi_deploy -o IdentitiesOnly=yes orientasi@200.132.38.191 'df -h / | tail -1; docker system df'`
Expected: uso abaixo dos 81% de antes.

- [ ] **Step 5: Relatar ao usuário**

Resumo com: commit publicado, resultado de cada verificação acima, espaço em disco antes/depois, onde ficaram os arquivos antigos (`~/deploy-antigo/`), e as recomendações pendentes do spec §8 (trocar a senha do usuário `orientasi`; SMTP).
