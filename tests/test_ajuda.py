"""Ajuda nos cards (pedido do usuário, 2026-11-26): todo título de card das
telas logadas tem um botão "?" com o resumo das regras da tela. Ver
docs/superpowers/specs/2026-11-26-ajuda-nos-cards-design.md."""

import re
from pathlib import Path

import pytest
from django.template import Context, Template

from apps.comum.ajuda import AJUDA, itens_de_ajuda, valores_das_regras
from apps.contas.models import Usuario

CHAVES = {
    "candidatura",
    "meu_tcc",
    "mural",
    "perfil",
    "linha_do_tempo",
    "linha_tcc_i",
    "linha_tcc_ii",
    "meus_temas",
    "temas_cadastrados",
    "temas_historico",
    "novo_tema",
    "editar_tema",
    "orientacoes",
    "pendentes",
    "orientandos",
    "criar_orientacao",
    "orientacoes_finalizadas",
    "banca_formulario",
    "banca_resultado",
    "correcoes",
    "aprovar_projeto",
    "confirmar_tema_tcc_ii",
    "pedir_ajuste",
    "painel_coordenacao",
    "professores",
    "alunos",
    "convites",
    "convidar",
    "painel_orientacoes",
    "projetos",
    "limites",
    "conceder_limite",
    "painel_sugrad",
}
PERFIS = {"aluno", "professor", "orientador", "sugrad", "padrao"}


def test_registro_tem_todas_as_chaves_do_spec():
    assert set(AJUDA) == CHAVES


@pytest.mark.parametrize("chave", sorted(CHAVES))
def test_entrada_interpola_sem_travessao_e_tem_padrao(chave):
    entrada = AJUDA[chave]
    assert entrada["titulo"]
    assert "—" not in entrada["titulo"]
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
            assert "—" not in texto
            assert "{" not in texto and "}" not in texto


MAXIMO_ITENS, MAXIMO_CARACTERES = 3, 80


@pytest.mark.parametrize("chave", sorted(CHAVES))
def test_ajuda_e_bem_resumida(chave):
    """Pedido do usuário (2026-11-26): a primeira versão "ficou enorme, não
    dá para ler". No máximo 3 itens por card, cada um com cerca de uma linha."""
    itens = AJUDA[chave]["itens"]
    for perfil in itens if isinstance(itens, dict) else [None]:
        _, textos = itens_de_ajuda(chave, perfil)
        assert len(textos) <= MAXIMO_ITENS, f"{chave}[{perfil}]: {len(textos)} itens"
        for texto in textos:
            assert len(texto) <= MAXIMO_CARACTERES, f"{chave}[{perfil}]: {len(texto)}: {texto}"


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
        email="a@ufsm.br",
        password="x",
        nome_completo="A",
        cpf="52998224725",
        papel=Usuario.ALUNO,
    )
    html = _render('{% ajuda "mural" %}', aluno)
    assert "Ajuda: Mural de temas" in html
    assert "Minha candidatura" in html  # item exclusivo do texto do aluno
    assert "<details" in html and "<summary" in html


class _Projeto:
    """Só os dois ids que a tag compara: a tag não carrega `aluno`/`orientador`
    (revisão /simplify: sem consulta extra por card)."""

    def __init__(self, aluno_id, orientador_id):
        self.aluno_id, self.orientador_id = aluno_id, orientador_id


@pytest.mark.django_db
def test_tag_decide_o_perfil_pelo_projeto():
    professor = Usuario.objects.create_user(
        email="p@ufsm.br", password="x", nome_completo="P", cpf="98765432100"
    )
    aluno = Usuario.objects.create_user(
        email="a2@ufsm.br",
        password="x",
        nome_completo="A",
        cpf="52998224725",
        papel=Usuario.ALUNO,
    )
    projeto = _Projeto(aluno_id=aluno.pk, orientador_id=professor.pk)
    texto = '{% ajuda "linha_tcc_i" projeto=projeto %}'

    def render(usuario, projeto_do_card):
        return Template("{% load ajuda %}" + texto).render(
            Context({"user": usuario, "projeto": projeto_do_card})
        )

    assert "Aprove a versão" in render(professor, projeto)  # orientador
    assert "Ata aprovada pela SUGRAD" in render(aluno, projeto)  # aluno
    outro = _Projeto(aluno_id=aluno.pk, orientador_id=-1)
    assert "A banca dá Aprovado ou Reprovado" in render(professor, outro)  # padrao


@pytest.mark.django_db
def test_titulo_da_linha_do_tempo_vale_para_o_orientador_de_qualquer_etapa():
    """O "?" do título da Linha do tempo cobre TCC I e TCC II, que podem ter
    orientadores diferentes (`trocar_orientador`): quem orienta QUALQUER uma
    das etapas vê o texto de orientador (achado da revisão de código)."""
    orientador_tcc_i = Usuario.objects.create_user(
        email="p1@ufsm.br", password="x", nome_completo="P1", cpf="98765432100"
    )
    aluno = Usuario.objects.create_user(
        email="a3@ufsm.br",
        password="x",
        nome_completo="A",
        cpf="52998224725",
        papel=Usuario.ALUNO,
    )
    tcc_i = _Projeto(aluno_id=aluno.pk, orientador_id=orientador_tcc_i.pk)
    tcc_ii = _Projeto(aluno_id=aluno.pk, orientador_id=-1)
    # Qualquer coleção serve (lista, tupla, gerador), não só `list`
    # (achado da revisão de código).
    for projetos in ([tcc_i, tcc_ii], (tcc_i, tcc_ii), (p for p in (tcc_i, tcc_ii))):
        html = Template('{% load ajuda %}{% ajuda "linha_do_tempo" projeto=projetos %}').render(
            Context({"user": orientador_tcc_i, "projetos": projetos})
        )
        assert "Aja no passo destacado" in html


# --- O "sempre": todo título de card tem ajuda --------------------------------

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
# Telas públicas, login/recuperação de senha, aceite de convite, e-mails e a
# ata em PDF ficam de fora (decisão do brainstorming, spec item 2).
EXCECOES = (
    "publico/",
    "registration/",
    "email/",
    "documentos/ata_pdf.html",
    "contas/aceitar_convite.html",
    "contas/convite_invalido.html",
    "base.html",
    "inicio.html",
)
TITULO = re.compile(r'<h1\b|<h2 id="titulo-')


def _varre_templates():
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
    faltando, _ = _varre_templates()
    assert not faltando, (
        "Card sem {% ajuda %} logo após o título (CLAUDE.md: todo card nasce com "
        "ajuda): " + ", ".join(faltando)
    )


def test_toda_chave_usada_existe_e_toda_chave_e_usada():
    _, usadas = _varre_templates()
    assert usadas == set(AJUDA)


# --- Comportamento no navegador ----------------------------------------------


@pytest.mark.django_db(transaction=True)
def test_balao_abre_esc_fecha_e_devolve_o_foco(page, live_server, autentica_no_navegador):
    from apps.contas.models import PerfilAluno

    aluno = Usuario.objects.create_user(
        email="aluno-ajuda@ufsm.br",
        password="x",
        nome_completo="Aluno Ajuda",
        cpf="11144477735",
        papel=Usuario.ALUNO,
    )
    PerfilAluno.objects.create(usuario=aluno, matricula="2026AJD0001")
    autentica_no_navegador(aluno)
    page.goto(f"{live_server.url}/candidatura/")

    botao = page.locator("details.ajuda summary")
    balao = page.locator("#ajuda-candidatura")
    assert not balao.is_visible()

    botao.click()
    assert balao.is_visible()
    assert "mesmo professor" in balao.inner_text()

    page.keyboard.press("Escape")
    assert not balao.is_visible()
    assert page.evaluate("document.activeElement.tagName") == "SUMMARY"

    botao.click()
    assert balao.is_visible()
    page.locator("h1").click()  # clique fora do balão
    assert not balao.is_visible()


# --- Estáticos sempre atualizados em desenvolvimento -------------------------
#
# Relato do usuário (2026-11-26): o "?" "não ficou laranja e aparece embaixo do
# título". O CSS compilado estava certo; o navegador reaproveitava o
# orientasi.css antigo, porque o `runserver` servia os estáticos sem
# Cache-Control, por fora do WhiteNoise. A correção é na raiz (revisão
# /simplify): `whitenoise.runserver_nostatic` faz o WhiteNoise servir os
# estáticos também em desenvolvimento, e com DEBUG ligado ele já usa
# max-age=0 por padrão (sem `WHITENOISE_MAX_AGE` nenhum): o navegador
# revalida TODO arquivo, sem `?v=` em URL nenhuma.


def test_desenvolvimento_serve_estaticos_sem_cache_velho():
    from conftest import carrega_settings

    dev = carrega_settings(AMBIENTE="dev")
    apps = list(dev.INSTALLED_APPS)
    assert apps.index("whitenoise.runserver_nostatic") < apps.index("django.contrib.staticfiles")
    assert dev.DEBUG  # é o DEBUG que leva o WhiteNoise ao max-age=0


def test_base_nao_depende_de_versao_manual_na_url():
    base = (TEMPLATES / "base.html").read_text()
    assert "?v=" not in base
    assert "estatico_versionado" not in base
