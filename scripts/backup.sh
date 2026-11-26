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
# `< /dev/null`: o `exec` repassa a entrada padrão ao container, e quem
# chama este script pode ter outra coisa nela — o deploy.sh manda o script
# remoto pelo stdin do ssh, e o pg_dump já engoliu o resto dele uma vez
# (o deploy terminou em silêncio, com código 0, logo depois do backup).
docker compose -f "$ARQUIVO_COMPOSE" exec -T db \
    pg_dump -U orientasi -Fc orientasi < /dev/null > "$destino/banco.dump"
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
