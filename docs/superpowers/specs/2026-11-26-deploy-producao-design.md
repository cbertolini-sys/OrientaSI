# Deploy de produção versionado — Spec

**Contexto:** o OrientaSI já roda em produção em `https://orientasi.ufsm.br`
(servidor da UFSM, `200.132.38.191`, Ubuntu 26.04, 2 vCPU, 3,3 GB RAM, 15 GB
de disco, usuário `orientasi` no grupo `docker`, sem sudo sem senha). O deploy
foi montado à mão em 2026-09-22/24: um clone do GitHub em `~/OrientaSI`, com
`docker-compose.prod.yml` e `Caddyfile` criados direto no servidor e **nunca
versionados**. Levantamento feito em 2026-11-26, só leitura:

- Produção roda o commit `48f52c7` (o `HEAD` de `main`); 86 arquivos locais
  sem commit (incluindo as migrações `bancas/0005` e `projetos/0008`) não
  estão lá.
- **Nenhum upload funciona.** `S3_ENDPOINT=https://200.132.38.191:9000` é
  servido pelo Caddy com `tls internal` (certificado autoassinado); o boto3
  dentro do container `web` falha com `CERTIFICATE_VERIFY_FAILED` em qualquer
  operação de storage. Bucket vazio. O mesmo certificado faria o navegador
  mostrar alerta em todo link de PDF.
- E-mail em `console` (fora do escopo: o usuário configura o SMTP depois).
- Sem backup da aplicação (o servidor tem backup próprio feito pela TI da
  UFSM).
- Disco em 81% (2,7 GB livres), ~1,1 GB recuperável em imagens e cache de
  build do Docker.
- Uso real ainda mínimo: 11 usuários, 2 temas, nenhum projeto.

## 1. Escopo

Decidido no brainstorming (2026-11-26):

1. Versionar a configuração de produção no repositório.
2. Corrigir o endpoint do MinIO para `https://orientasi.ufsm.br:9000`, com o
   certificado Let's Encrypt do domínio (opção A — sem dependência de DNS
   novo; migrar depois para um subdomínio na 443 é trocar duas linhas).
3. Backup diário local no servidor, retenção de 14 dias (proteção contra
   erro humano/migração ruim; perda do servidor fica com o backup da TI).
4. Script de deploy local de um comando (`scripts/deploy.sh`), por SSH com
   chave dedicada. Sem CI/GitHub Actions.
5. Primeiro deploy pelo fluxo novo leva o trabalho local hoje sem commit,
   depois de suíte, ruff e black passarem.

**Fora do escopo:** SMTP, CI, H9 (link do PDF do catálogo expira — o link é
gerado na renderização da página), servir arquivos pelo Django.

## 2. Arquivos novos no repositório

| Arquivo | Onde roda | Papel |
|---|---|---|
| `docker-compose.prod.yml` | servidor | stack de produção (cópia fiel da versão do servidor) |
| `Caddyfile` | servidor | proxy reverso + TLS |
| `.env.prod.example` | — | documenta as variáveis de produção, sem segredos |
| `scripts/backup.sh` | servidor | dump do banco + espelho do bucket, com retenção |
| `scripts/deploy.sh` | máquina do desenvolvedor | publica `origin/main` no servidor |

`docker-compose.prod.yml` e `Caddyfile` ficam **na raiz**, não em
`deploy/`: o nome do projeto Compose vem do diretório do arquivo
(`orientasi`), e é ele que nomeia os volumes existentes
(`orientasi_dados_postgres`, `orientasi_dados_minio`, `orientasi_dados_caddy`,
`orientasi_caddy_config`). Mover o arquivo trocaria o nome do projeto e
subiria volumes novos, vazios — perda silenciosa de dados e do certificado.

`.env` de produção **continua só no servidor** (`chmod 600`), nunca no git.

## 3. Correção do MinIO

`Caddyfile`: o bloco

```
https://200.132.38.191:9000 {
	tls internal
	reverse_proxy minio:9000
}
```

vira

```
orientasi.ufsm.br:9000 {
	reverse_proxy minio:9000
}
```

O Caddy já gerencia o certificado de `orientasi.ufsm.br` (desafio ACME pelas
portas 80/443); um bloco do mesmo hostname em outra porta reaproveita o
certificado. O `reverse_proxy` preserva o cabeçalho `Host`, então a
assinatura SigV4 que o boto3 calcula para `orientasi.ufsm.br:9000` confere
no MinIO.

`.env` do servidor: `S3_ENDPOINT=https://orientasi.ufsm.br:9000`. O container
`web` resolve o domínio para o IP público e alcança o próprio host por
hairpin NAT — o mesmo caminho que já funciona hoje com o IP (o erro atual é
de certificado, não de conexão).

Os blocos `https://200.132.38.191` e `http://200.132.38.191` (443/80) e o
`default_sni` continuam, como acesso de diagnóstico.

Nenhuma mudança em `config/settings.py`.

## 4. Backup — `scripts/backup.sh`

Roda no servidor, a partir de `~/OrientaSI`, sem sudo.

1. Cria `~/backups/AAAA-MM-DD_HHMMSS/` (com segundos: um deploy logo
   depois do cron não colide com a pasta dele).
2. Banco: `docker compose -f docker-compose.prod.yml exec -T db pg_dump -U
   orientasi -Fc orientasi > banco.dump`.
3. Arquivos: `docker run --rm --network orientasi_default` com a imagem
   `quay.io/minio/mc:RELEASE.2025-08-13T08-35-41Z-cpuv1` (já presente no
   host, a única compatível com a CPU sem x86-64-v2), `mc mirror` do bucket
   `orientasi` para `arquivos/` montado como volume. Credenciais lidas do
   `.env` (por `grep`, sem `source` — senhas com `$`/`&` quebrariam o
   shell) e passadas por variável de ambiente, nunca pela linha de comando.
   O container roda com `--user $(id -u):$(id -g)`: sem isso os arquivos
   saem com dono `root` e a limpeza de retenção (usuário `orientasi`, sem
   sudo) não consegue apagá-los.
   Compose, rede, imagem do `mc`, diretório e retenção são variáveis com
   padrão de produção (`ARQUIVO_COMPOSE`, `REDE_DOCKER`, `IMAGEM_MC`,
   `DIR_BACKUPS`, `RETENCAO_DIAS`), para o script poder ser testado contra
   a stack de desenvolvimento.
4. Valida o dump com `pg_restore --list` (dentro do container `db`); falha
   o script se o dump estiver vazio ou ilegível.
5. Apaga diretórios de backup com mais de 14 dias.
6. `set -euo pipefail`: qualquer etapa que falhe interrompe o script com
   código diferente de zero — o deploy depende disso para abortar antes do
   `git pull`.

Cron do usuário `orientasi`:
`30 3 * * * cd ~/OrientaSI && scripts/backup.sh >> ~/backups/backup.log 2>&1`.

Restauração (documentada no README, não automatizada):
`pg_restore --clean --if-exists -U orientasi -d orientasi` com o dump, e
`mc mirror` no sentido inverso para os arquivos.

## 5. Deploy — `scripts/deploy.sh`

Roda na máquina do desenvolvedor. Variáveis com padrão:
`DEPLOY_HOST=orientasi@200.132.38.191`,
`DEPLOY_CHAVE=~/.ssh/orientasi_deploy`,
`DEPLOY_DIR=OrientaSI`, `DEPLOY_URL=https://orientasi.ufsm.br`.

1. **Checagens locais** (aborta com mensagem clara): branch atual é `main`;
   working tree limpo; após `git fetch`, `HEAD` local == `origin/main`.
2. **Remoto, num único `ssh` com `set -euo pipefail`:**
   1. `git pull --ff-only origin main` — primeiro, para que o
      `backup.sh` executado a seguir seja sempre a versão do commit que
      está sendo publicado (no primeiro deploy ele nem existe antes do
      pull). O pull só troca arquivos; os containers em execução não são
      afetados até o `up -d`.
   2. `scripts/backup.sh` — antes do `migrate`, que é o passo que o
      backup protege.
   3. `docker compose -f docker-compose.prod.yml build`.
   4. `docker compose -f docker-compose.prod.yml run --rm web python
      manage.py migrate --noinput` — com a imagem nova, antes de trocar os
      containers.
   5. `docker compose -f docker-compose.prod.yml up -d --remove-orphans`.
   6. Espera o healthcheck do `web` ficar `healthy` (até ~2 min).
   7. `docker image prune -f` e `docker builder prune -f`.
3. **Verificação externa:** `curl -fsS $DEPLOY_URL/saude/` da máquina local.
4. Imprime o commit publicado.

Rollback (documentado, manual): `git checkout <commit-anterior>` no servidor
+ build + up; se uma migração corrompeu dados, restaurar o `banco.dump` do
backup feito no passo 2.1.

## 6. Transição única

Executada uma vez, nesta ordem:

1. Local: `pytest`, `ruff check .`, `black --check .` via Docker. Dois
   commits: (a) o trabalho pendente; (b) infraestrutura de deploy + este
   spec + plano. Push só com autorização explícita do usuário.
2. Chave SSH dedicada `~/.ssh/orientasi_deploy` (ed25519), instalada com
   `ssh-copy-id` usando a senha uma última vez.
3. Servidor: dump manual do banco (o `backup.sh` ainda não existe lá —
   o próprio `deploy.sh` faz o `git pull` que o traz); mover `docker-compose.prod.yml`, `Caddyfile`, `Caddyfile.bak-ip`,
   `.env.bak-ip` para `~/deploy-antigo/` (senão o `git pull` recusa
   sobrescrever arquivos não rastreados); cópia do `.env` para
   `~/deploy-antigo/.env`; editar `S3_ENDPOINT`; `docker builder prune -f`.
4. `scripts/deploy.sh` pela primeira vez. Como o Caddyfile muda, o
   `up -d` precisa recriar o container `caddy` — o arquivo é montado por
   bind mount de arquivo único, e o `git pull` troca o inode; o deploy usa
   `up -d --force-recreate caddy` além do `up -d` geral para garantir que o
   Caddy leia a versão nova (vale para todo deploy, é barato).
5. Instalar o crontab.

## 7. Verificação

- `GET https://orientasi.ufsm.br/saude/` → 200.
- Sonda de storage pelo Django em produção: grava, lê e apaga
  `__sonda_deploy__` (hoje: `SSLError`).
- URL assinada gerada em produção baixada da máquina local **sem** `-k`
  (certificado válido) → 200 com o conteúdo gravado.
- `backup.sh` gera `banco.dump` legível por `pg_restore --list` e o
  diretório `arquivos/`.
- `df -h /` depois da limpeza.
- Mutação (disciplina do projeto): `deploy.sh` com working tree sujo e com
  `HEAD` à frente de `origin/main` precisa abortar — rodado de propósito
  antes do primeiro deploy real.

## 8. Recomendações registradas, não executadas

- Trocar a senha do usuário `orientasi` depois da chave instalada (a senha
  apareceu numa conversa).
- Desabilitar login SSH por senha exige sudo — decisão da TI.
- SMTP: preencher `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, `DEFAULT_FROM_EMAIL` no `.env` e rodar o deploy.
