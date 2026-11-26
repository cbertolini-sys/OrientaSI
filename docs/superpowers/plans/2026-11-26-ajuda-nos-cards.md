# Ajuda nos cards — Plano de implementação

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Todo card das telas logadas ganha um botão "?" que abre um balão com o resumo das regras daquela tela, com texto por perfil nas telas compartilhadas.

**Architecture:** Registro central de textos (`apps/comum/ajuda.py`) + inclusion tag `{% ajuda "chave" %}` que renderiza um `<details>`/`<summary>` (Alpine só para Esc e clique fora). Um teste varre `templates/` e reprova título de card sem ajuda.

**Tech Stack:** Django templates, Alpine.js (já vendorizado), Tailwind v4 + DaisyUI 5, pytest + Playwright.

**Spec:** `docs/superpowers/specs/2026-11-26-ajuda-nos-cards-design.md`

## Global Constraints

- Identificadores, comentários e textos em português (pt-br).
- Nenhum texto de interface usa travessão (—).
- Alvo de toque mínimo 44×44px; sem rolagem horizontal a partir de 360px.
- Título de card = todo `<h1` e todo `<h2 id="titulo-` fora das exceções; cada um é seguido imediatamente por `{% ajuda "..." %}`.
- Exceções (sem ajuda): `templates/publico/`, `templates/registration/`, `templates/email/`, `templates/documentos/ata_pdf.html`, `templates/contas/aceitar_convite.html`, `templates/contas/convite_invalido.html`, `templates/base.html`, `templates/inicio.html`.
- Perfis do registro: `aluno`, `professor`, `orientador`, `sugrad`, `padrao`. Toda entrada por perfil TEM `padrao`.
- Números das regras interpolados de constantes, nunca escritos à mão.
- Todos os comandos rodam no container: `docker compose exec -T web ...`.
- Commits só se o usuário autorizar; senão, as mudanças ficam no working tree.

## Mapa de arquivos

| Arquivo | Ação | Responsabilidade |
|---|---|---|
| `apps/comum/ajuda.py` | criar | registro `AJUDA`, `valores_das_regras()`, `itens_de_ajuda(chave, perfil)` |
| `apps/comum/templatetags/ajuda.py` | criar | inclusion tag `ajuda` |
| `templates/comum/_ajuda.html` | criar | botão + balão |
| `tests/test_ajuda.py` | criar | registro, tag, varredura dos templates, navegador |
| 16 templates de tela | modificar | `{% load ajuda %}` + `{% ajuda %}` após cada título |
| `apps/projetos/views.py` (`linha_do_tempo`) | modificar | `perfil_ajuda` por projeto |
| `CLAUDE.md` | modificar | regra "todo card nasce com ajuda" |

---

### Task 1: Registro, tag e componente

**Files:**
- Create: `apps/comum/ajuda.py`, `apps/comum/templatetags/ajuda.py`, `templates/comum/_ajuda.html`
- Test: `tests/test_ajuda.py`

**Interfaces:**
- Produces: `AJUDA: dict[str, dict]` (cada valor: `{"titulo": str, "itens": list[str] | dict[str, list[str]]}`); `valores_das_regras() -> dict[str, str]`; `itens_de_ajuda(chave: str, perfil: str) -> tuple[str, list[str]]` (título, itens já interpolados; `KeyError` se a chave não existe); tag `{% ajuda "chave" %}` / `{% ajuda "chave" perfil="orientador" %}`.

- [ ] **Step 1: Testes do registro e da tag (falhando)**

```python
"""Ajuda nos cards (pedido do usuário, 2026-11-26). Ver
docs/superpowers/specs/2026-11-26-ajuda-nos-cards-design.md."""

import re
from pathlib import Path

import pytest
from django.template import Context, Template

from apps.comum.ajuda import AJUDA, itens_de_ajuda, valores_das_regras
from apps.contas.models import Usuario

CHAVES = {
    "candidatura", "meu_tcc", "mural", "perfil", "linha_do_tempo", "linha_tcc_i",
    "linha_tcc_ii", "meus_temas", "temas_cadastrados", "novo_tema", "editar_tema",
    "orientacoes", "pendentes", "orientandos", "criar_orientacao",
    "orientacoes_finalizadas", "banca_formulario", "banca_resultado", "correcoes",
    "aprovar_projeto", "confirmar_tema_tcc_ii", "pedir_ajuste", "painel_coordenacao",
    "professores", "alunos", "convites", "convidar", "painel_orientacoes", "projetos",
    "limites", "conceder_limite", "painel_sugrad",
}
PERFIS = {"aluno", "professor", "orientador", "sugrad", "padrao"}


def test_registro_tem_todas_as_chaves_do_spec():
    assert set(AJUDA) == CHAVES


@pytest.mark.parametrize("chave", sorted(CHAVES))
def test_entrada_interpola_sem_travessao_e_tem_padrao(chave):
    entrada = AJUDA[chave]
    assert entrada["titulo"]
    itens = entrada["itens"]
    if isinstance(itens, dict):
        assert set(itens) <= PERFIS, f"{chave}: perfil desconhecido"
        assert "padrao" in itens, f"{chave}: falta o texto 'padrao'"
        listas = list(itens.values())
    else:
        listas = [itens]
    for lista in listas:
        assert lista
        for item in lista:
            texto = item.format(**valores_das_regras())
            assert "—" not in texto and "{" not in texto


def test_numeros_vem_das_constantes(settings):
    settings.PRAZO_RESPOSTA_DIAS = 11
    _, itens = itens_de_ajuda("candidatura", "aluno")
    assert any("11 dias" in item for item in itens)


def test_perfil_ausente_cai_no_padrao():
    _, itens = itens_de_ajuda("mural", "sugrad")
    assert itens == itens_de_ajuda("mural", "padrao")[1]


def _render(texto, usuario):
    return Template("{% load ajuda %}" + texto).render(Context({"user": usuario}))


@pytest.mark.django_db
def test_tag_escolhe_o_texto_pelo_papel_do_usuario():
    aluno = Usuario.objects.create_user(
        email="a@ufsm.br", password="x", nome_completo="A", cpf="52998224725",
        papel=Usuario.ALUNO,
    )
    html = _render('{% ajuda "mural" %}', aluno)
    assert "Ajuda: Mural de temas" in html
    assert "Minha candidatura" in html  # item do aluno
    assert "<details" in html and "<summary" in html


@pytest.mark.django_db
def test_tag_aceita_perfil_explicito():
    professor = Usuario.objects.create_user(
        email="p@ufsm.br", password="x", nome_completo="P", cpf="98765432100"
    )
    html = _render('{% ajuda "linha_tcc_i" perfil="orientador" %}', professor)
    assert "Aprovar versão" in html
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `docker compose exec -T web pytest -q -p no:cacheprovider tests/test_ajuda.py`
Expected: `ModuleNotFoundError: No module named 'apps.comum.ajuda'`.

- [ ] **Step 3: `apps/comum/ajuda.py`**

```python
"""Textos de ajuda dos cards (botão "?" ao lado de cada título).

Pedido do usuário (2026-11-26): todo card das telas logadas mostra um resumo
das regras da tela. Fonte única dos textos, revisados no spec
docs/superpowers/specs/2026-11-26-ajuda-nos-cards-design.md (§4). Números
das regras entram por `{marcador}`, preenchidos por `valores_das_regras()`
a partir das constantes do código — a ajuda nunca diverge da regra.

`itens` é uma lista (mesmo texto para todos) ou um dicionário por perfil
(`aluno`, `professor`, `orientador`, `sugrad`), sempre com `padrao`.
Nenhum texto usa travessão (regra de UI do CLAUDE.md).
"""

from django.conf import settings


def valores_das_regras():
    from apps.comum.validators import EXTENSAO_EDITAVEL
    from apps.contas.services import LIMITE_COORDENADORES
    from apps.projetos.services import LIMITE_PADRAO_VAGAS

    return {
        "limite_vagas": LIMITE_PADRAO_VAGAS,
        "prazo_dias": settings.PRAZO_RESPOSTA_DIAS,
        "tamanho_mb": settings.TAMANHO_MAXIMO_UPLOAD_MB,
        "limite_coordenadores": LIMITE_COORDENADORES,
        "validade_convite": settings.CONVITE_VALIDADE_DIAS,
        "formatos_editavel": ", ".join(sorted(EXTENSAO_EDITAVEL)),
    }


AJUDA = {
    # Transcrever o §4 do spec VERBATIM, uma entrada por título de card.
    # Formato (exemplo real, `candidatura`):
    "candidatura": {
        "titulo": "Minha candidatura",
        "itens": [
            "Escolha até 3 temas do mural, em ordem de preferência. "
            "Só a 1ª opção é obrigatória.",
            "Cada orientador só pode aparecer uma vez: não dá para escolher "
            "dois temas do mesmo professor.",
            "A candidatura vai para um professor por vez. Se ele recusar ou não "
            "responder em {prazo_dias} dias, ela passa sozinha para a próxima opção.",
            "O primeiro professor que aceitar vira seu orientador. Vale a ordem "
            "de chegada, não o desempenho.",
            "Professor sem vaga no semestre ({limite_vagas} orientandos em TCC I) "
            "não pode ser escolhido.",
            "Enquanto a candidatura estiver em curso, você pode cancelá-la.",
        ],
    },
    # ... demais 31 chaves de `CHAVES` (tests/test_ajuda.py), com estas
    # adaptações ao spec: nas entradas `linha_do_tempo`, `linha_tcc_i` e
    # `linha_tcc_ii`, o texto "coordenacao" do spec vai na chave `padrao`;
    # em `mural`/`perfil`, `padrao` já existe no spec.
}


def itens_de_ajuda(chave, perfil):
    entrada = AJUDA[chave]
    itens = entrada["itens"]
    if isinstance(itens, dict):
        itens = itens.get(perfil) or itens["padrao"]
    valores = valores_das_regras()
    return entrada["titulo"], [item.format(**valores) for item in itens]
```

(Nota para quem executa: o comentário "... demais 31 chaves" é a instrução de transcrição — cada texto vem palavra por palavra do §4 do spec, que é a fonte revisada pelo usuário. `test_registro_tem_todas_as_chaves_do_spec` reprova se faltar alguma.)

- [ ] **Step 4: Tag e parcial**

`apps/comum/templatetags/ajuda.py`:

```python
from django import template

from apps.comum.ajuda import itens_de_ajuda

register = template.Library()


def _perfil_do_usuario(usuario):
    papel = getattr(usuario, "papel", None)
    if papel == "ALUNO":
        return "aluno"
    if papel == "SUGRAD":
        return "sugrad"
    return "professor"


@register.inclusion_tag("comum/_ajuda.html", takes_context=True)
def ajuda(context, chave, perfil=None):
    """Botão "?" + balão com as regras do card `chave` (apps/comum/ajuda.py).
    `perfil` explícito vence o papel do usuário — a Linha do tempo passa
    "orientador"/"aluno", porque coordenador também é professor."""
    titulo, itens = itens_de_ajuda(chave, perfil or _perfil_do_usuario(context.get("user")))
    return {"chave": chave, "titulo": titulo, "itens": itens}
```

`templates/comum/_ajuda.html`:

```html
{% comment %}
  Ajuda do card (apps/comum/ajuda.py). <details>/<summary> abre e fecha por
  clique, toque, Enter e Espaço sem script; o Alpine só acrescenta Esc
  (devolvendo o foco ao botão) e clique fora. Sem role="tooltip": isso é
  para dica de hover, não interativa. Largura limitada para nunca rolar na
  horizontal em 360px.
{% endcomment %}
<details class="ajuda relative shrink-0" x-data
         @keydown.escape.prevent="$el.open = false; $refs.botao.focus()"
         @click.outside="$el.open = false">
  <summary x-ref="botao"
           class="flex min-h-11 min-w-11 cursor-pointer list-none items-center justify-center rounded-full [&::-webkit-details-marker]:hidden">
    <span aria-hidden="true"
          class="flex h-7 w-7 items-center justify-center rounded-full border-2 border-primary text-sm font-bold text-primary">?</span>
    <span class="sr-only">Ajuda: {{ titulo }}</span>
  </summary>
  <div id="ajuda-{{ chave }}"
       class="absolute right-0 z-30 mt-2 w-[min(20rem,calc(100vw-2rem))] rounded-box border border-base-300 bg-base-100 p-4 text-left text-sm font-normal text-base-content shadow-lg">
    <p class="font-semibold text-primary">{{ titulo }}</p>
    <ul class="mt-2 list-disc space-y-1 pl-5">
      {% for item in itens %}<li>{{ item }}</li>{% endfor %}
    </ul>
  </div>
</details>
```

- [ ] **Step 5: Rodar e ver passar**

Run: `docker compose exec -T web pytest -q -p no:cacheprovider tests/test_ajuda.py`
Expected: todos passam.

---

### Task 2: Varredura dos templates (o "sempre") e ajuda em cada card

**Files:**
- Test: `tests/test_ajuda.py` (acrescentar)
- Modify: os templates listados abaixo; `apps/projetos/views.py::linha_do_tempo`

**Interfaces:**
- Consumes: tag `ajuda` (Task 1).
- Produces: `perfil_ajuda` em cada projeto da Linha do tempo (`"aluno"`, `"orientador"` ou `None`).

- [ ] **Step 1: Teste de varredura (falhando)**

```python
TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
EXCECOES = (
    "publico/", "registration/", "email/", "documentos/ata_pdf.html",
    "contas/aceitar_convite.html", "contas/convite_invalido.html", "base.html",
    "inicio.html",
)
TITULO = re.compile(r'<h1\b|<h2 id="titulo-')


def _titulos_sem_ajuda():
    faltando, chaves_usadas = [], set()
    for arquivo in sorted(TEMPLATES.rglob("*.html")):
        relativo = arquivo.relative_to(TEMPLATES).as_posix()
        if relativo.startswith(EXCECOES):
            continue
        texto = arquivo.read_text()
        chaves_usadas |= set(re.findall(r'{%\s*ajuda\s+"([a-z_]+)"', texto))
        for achado in TITULO.finditer(texto):
            tag = "h1" if achado.group().startswith("<h1") else "h2"
            fim = texto.index(f"</{tag}>", achado.end()) + len(f"</{tag}>")
            if not re.match(r'\s*{%\s*ajuda\s+"', texto[fim:]):
                linha = texto.count("\n", 0, achado.start()) + 1
                faltando.append(f"{relativo}:{linha}")
    return faltando, chaves_usadas


def test_todo_titulo_de_card_tem_ajuda():
    faltando, _ = _titulos_sem_ajuda()
    assert not faltando, (
        "Card sem {% ajuda %} logo após o título (CLAUDE.md: todo card nasce com "
        "ajuda): " + ", ".join(faltando)
    )


def test_toda_chave_usada_existe_e_toda_chave_e_usada():
    _, usadas = _titulos_sem_ajuda()
    assert usadas == set(AJUDA)
```

- [ ] **Step 2: Rodar e ver falhar**

Run: `docker compose exec -T web pytest -q -p no:cacheprovider tests/test_ajuda.py -k "titulo_de_card or chave_usada"`
Expected: FAIL listando cada `arquivo:linha` sem ajuda.

- [ ] **Step 3: Inserir a ajuda em cada card**

Padrão (o título passa a dividir a linha com o botão; classes do título não mudam):

```html
<div class="flex items-start justify-between gap-2">
  <h1 class="font-display text-2xl font-bold text-primary">Minha candidatura</h1>
  {% ajuda "candidatura" %}
</div>
```

`{% load ajuda %}` logo abaixo do `{% extends %}` de cada arquivo. Mapeamento:

| Template | Título | Chave |
|---|---|---|
| `projetos/candidatura.html` | h1 Minha candidatura | `candidatura` |
| `projetos/meu_tcc.html` | h1 Meu TCC | `meu_tcc` |
| `projetos/mural.html` | h1 Mural de temas | `mural` |
| `contas/perfil.html` | h1 Meu perfil | `perfil` |
| `projetos/linha_do_tempo.html` | h1 | `linha_do_tempo` com `perfil=perfil_ajuda` |
| `projetos/linha_do_tempo.html` | h2 `titulo-tcc-i` | `linha_tcc_i` com `perfil=tcc_i.perfil_ajuda` |
| `projetos/linha_do_tempo.html` | h2 `titulo-tcc-ii` (as duas ocorrências) | `linha_tcc_ii` com `perfil=tcc_ii.perfil_ajuda` |
| `projetos/meus_temas.html` | h1 / h2 `titulo-temas` / h2 `titulo-novo-tema` | `meus_temas` / `temas_cadastrados` / `novo_tema` |
| `projetos/editar_tema.html` | h1 | `editar_tema` |
| `projetos/orientacoes.html` | h1 / `titulo-pendentes` / `titulo-orientandos` / `titulo-criar-orientacao` | `orientacoes` / `pendentes` / `orientandos` / `criar_orientacao` |
| `projetos/criar_orientacao.html` | h1 | `criar_orientacao` |
| `projetos/orientacoes_finalizadas.html` | h1 | `orientacoes_finalizadas` |
| `bancas/formulario.html` | h1 | `banca_formulario` |
| `bancas/resultado.html` | h1 | `banca_resultado` |
| `bancas/correcoes.html` | h1 | `correcoes` |
| `projetos/aprovar_projeto.html` | h1 | `aprovar_projeto` |
| `projetos/confirmar_tema_tcc_ii.html` | h1 | `confirmar_tema_tcc_ii` |
| `projetos/pedir_ajuste.html` | h1 | `pedir_ajuste` |
| `contas/painel_coordenacao.html` | h1 / `titulo-professores` / `titulo-alunos` / `titulo-convites` / `titulo-convidar` | `painel_coordenacao` / `professores` / `alunos` / `convites` / `convidar` |
| `projetos/painel_orientacoes.html` | h1 / `titulo-projetos` / `titulo-limites` / `titulo-conceder-limite` | `painel_orientacoes` / `projetos` / `limites` / `conceder_limite` |
| `documentos/painel_sugrad.html` | h1 | `painel_sugrad` |

Na view `linha_do_tempo`, ao lado de onde cada projeto ganha `pode_agir`/`enviou_trabalho`:

```python
p.perfil_ajuda = (
    "aluno" if request.user == p.aluno
    else "orientador" if request.user == p.orientador
    else None  # coordenação: cai no texto `padrao`
)
```

E no h1 da tela: `perfil_ajuda` = o do TCC mais recente exibido (mesma expressão sobre o projeto da URL), passado no contexto.

- [ ] **Step 4: Rodar a varredura e as telas**

Run: `docker compose exec -T web pytest -q -p no:cacheprovider tests/test_ajuda.py apps/projetos apps/contas apps/bancas apps/documentos`
Expected: tudo passa. Se um teste antigo comparava o HTML do título literalmente, ajustar o teste só se a asserção era sobre a marcação do título, não sobre comportamento.

---

### Task 3: Comportamento no navegador, suítes transversais e documentação

**Files:**
- Test: `tests/test_ajuda.py` (acrescentar)
- Modify: `CLAUDE.md`

- [ ] **Step 1: Teste de navegador**

```python
@pytest.mark.django_db(transaction=True)
def test_balao_abre_esc_fecha_e_devolve_o_foco(page, live_server, autentica_no_navegador):
    from apps.contas.models import PerfilAluno

    aluno = Usuario.objects.create_user(
        email="aluno-ajuda@ufsm.br", password="x", nome_completo="Aluno Ajuda",
        cpf="11144477735", papel=Usuario.ALUNO,
    )
    PerfilAluno.objects.create(usuario=aluno, matricula="2026AJD0001")
    autentica_no_navegador(aluno)
    page.goto(f"{live_server.url}/candidatura/")

    botao = page.locator("details.ajuda summary")
    balao = page.locator("#ajuda-candidatura")
    assert not balao.is_visible()
    botao.click()
    assert balao.is_visible()
    assert "um tema" in balao.inner_text() or "mesmo professor" in balao.inner_text()

    page.keyboard.press("Escape")
    assert not balao.is_visible()
    assert page.evaluate("document.activeElement.tagName") == "SUMMARY"

    botao.click()
    page.locator("h1").click()  # clique fora
    assert not balao.is_visible()
```

- [ ] **Step 2: Rodar**

Run: `docker compose exec -T web pytest -q -p no:cacheprovider tests/test_ajuda.py -k balao`
Expected: PASS. (Se falhar no Esc, conferir que o Alpine está em `base.html` e o `x-data` no `<details>`.)

- [ ] **Step 3: Prova por mutação** (disciplina do CLAUDE.md), uma por vez, desfazendo depois:
  1. Remover um `{% ajuda %}` de `candidatura.html` → `test_todo_titulo_de_card_tem_ajuda` reprova.
  2. Remover `padrao` de `mural` → `test_entrada_interpola...[mural]` reprova.
  3. Trocar `{prazo_dias}` por `7` em `candidatura` → `test_numeros_vem_das_constantes` reprova.
  4. Remover `@keydown.escape...` do parcial → teste do balão reprova.
  5. Ignorar `perfil` na tag → `test_tag_aceita_perfil_explicito` reprova.

- [ ] **Step 4: Suíte completa + lint**

Run: `docker compose exec -T web pytest -q -p no:cacheprovider` e `ruff check .` / `black --check .`
Expected: tudo verde — inclusive acessibilidade (axe), toque (summary de 44px), teclado e 360px sobre todas as rotas, que agora têm o botão.

- [ ] **Step 5: `CLAUDE.md`**

Na seção "♿ Acessibilidade", item novo:

```markdown
3. **Ajuda em todo card (pedido explícito do usuário, 2026-11-26):** todo
   título de card das telas logadas (`<h1>` e `<h2 id="titulo-...">`) é
   seguido por `{% ajuda "chave" %}` — botão "?" que abre o resumo das
   regras da tela. Textos em `apps/comum/ajuda.py` (por perfil nas telas
   compartilhadas, números vindos das constantes). `tests/test_ajuda.py`
   reprova card novo sem ajuda; exceções (telas públicas, login, e-mails,
   ata em PDF) ficam listadas lá.
```
