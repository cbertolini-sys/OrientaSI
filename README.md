# OrientaSI

Sistema de gestão de TCC do Curso de Sistemas de Informação.

## Como subir o ambiente

```bash
cp .env.example .env
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec web python manage.py semear_sistema \
  --email-coordenador coordenacao@ufsm.br \
  --nome-coordenador "Coordenação do Curso" \
  --cpf-coordenador 39053344705 \
  --email-sugrad sugrad@ufsm.br
```

`docker compose up -d` sobe todos os serviços de uma vez — `web`, `db`, `redis`,
`celery_worker`, `celery_beat`, `minio` e o auxiliar `tailwind` (compila o CSS
em modo `--watch`) — nenhum deles está atrás de um profile. O `celery_beat`
agenda as tarefas periódicas (hoje, o avanço automático da cascata de
candidatura por prazo vencido); quem as executa é o `celery_worker`.

`semear_sistema` cria a conta única da SUGRAD e o primeiro coordenador do
sistema; é idempotente, mas recusa nomear um segundo coordenador se o sistema
já tiver um — depois do primeiro, use o painel da coordenação.

O sistema fica em http://localhost:8000 e o console do MinIO em
http://localhost:9001.

## Testes

```bash
docker compose exec web pytest
docker compose exec web ruff check .
docker compose exec web black --check .
```

A suíte inclui verificação automática de acessibilidade (WCAG 2.1 AA) com
Playwright e axe-core, alvos de toque, responsividade, navegação por teclado,
arquitetura (camada de serviço, ausência de regra de negócio em `views.py`/
`models.py`), configuração de produção e geração de PDF.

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

## Stack

Django 5 + PostgreSQL + Celery/Redis + MinIO (S3), templates Django com HTMX,
Alpine.js e Tailwind v4 + DaisyUI. Detalhes de arquitetura, identidade visual e
convenções de código em `CLAUDE.md`.

## Estrutura de apps

- `apps/comum` — validators e utilitários transversais.
- `apps/contas` — usuário, perfis, áreas, convites, painel de perfil e painel
  da coordenação. Única app com regra de negócio no Bloco A.
- `apps/projetos` — mural de temas, candidatura em cascata e painel de
  orientações da coordenação (Bloco B, implementado).
- `apps/bancas`, `apps/documentos` — criadas e registradas, vazias, reservadas
  para os blocos D–E.

## Documentação

- Contexto, convenções e regras de negócio: `CLAUDE.md`
- Especificações por fase: `docs/superpowers/specs/`
- Planos de implementação por fase: `docs/superpowers/plans/`
