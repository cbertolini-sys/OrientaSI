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


@pytest.mark.django_db
def test_tag_aceita_perfil_explicito():
    professor = Usuario.objects.create_user(
        email="p@ufsm.br", password="x", nome_completo="P", cpf="98765432100"
    )
    html = _render('{% ajuda "linha_tcc_i" perfil="orientador" %}', professor)
    assert "Aprove a versão" in html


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


# --- CSS sempre atualizado em desenvolvimento ---------------------------------
#
# Relato do usuário (2026-11-26): o "?" "não ficou laranja e aparece embaixo do
# título". O CSS compilado estava certo; o navegador reaproveitava o
# orientasi.css antigo, porque o servidor de desenvolvimento não manda
# Cache-Control. A URL passa a levar a data de modificação do arquivo.


def _renderiza_estatico(caminho):
    return Template("{% load estaticos %}{% estatico_versionado '" + caminho + "' %}").render(
        Context({})
    )


def test_css_leva_a_versao_do_arquivo_em_desenvolvimento(settings):
    import os

    from django.contrib.staticfiles import finders

    settings.DEBUG = True
    arquivo = finders.find("css/entrada.css")
    url = _renderiza_estatico("css/entrada.css")
    assert url == f"/static/css/entrada.css?v={int(os.path.getmtime(arquivo))}"


def test_css_sem_versao_fora_de_desenvolvimento(settings):
    settings.DEBUG = False
    assert _renderiza_estatico("css/entrada.css") == "/static/css/entrada.css"


def test_base_usa_o_css_versionado():
    base = (TEMPLATES / "base.html").read_text()
    assert "{% estatico_versionado 'css/orientasi.css' %}" in base
