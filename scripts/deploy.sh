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

# Sem espaços: o ssh junta os argumentos numa linha só e o shell remoto
# separa de novo por espaço — "== remoto concluído" chegava como três
# argumentos e o $3 lá dentro era só "==".
FIM_REMOTO="==remoto-concluido=="
log="$(mktemp)"
trap 'rm -f "$log"' EXIT

# O script remoto vai pelo stdin do ssh, e TUDO fica dentro de { ... }: o
# bash lê o bloco inteiro antes de executar, então nenhum comando lá dentro
# (docker compose exec/run herdam o stdin) consegue engolir o resto do
# script. Sem o bloco, o pg_dump do backup.sh comeu as linhas seguintes e
# o bash terminou com código 0 sem rodar build/migrate/up. A linha
# $FIM_REMOTO, conferida depois, pega qualquer término silencioso parecido.
ssh -i "$DEPLOY_CHAVE" -o IdentitiesOnly=yes -o BatchMode=yes "$DEPLOY_HOST" \
    bash -s -- "$DEPLOY_DIR" "$commit" "$FIM_REMOTO" <<'REMOTO' | tee "$log"
{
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
echo "$3"
}
REMOTO

grep -qxF "$FIM_REMOTO" "$log" || falhar "o script remoto terminou antes do fim (veja a saída acima)."

echo "== verificação externa"
curl -fsS --max-time 20 -o /dev/null "$DEPLOY_URL/saude/" || falhar "$DEPLOY_URL/saude/ não respondeu."
echo "Deploy de $commit concluído: $DEPLOY_URL"
