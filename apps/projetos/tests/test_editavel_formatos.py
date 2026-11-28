"""Versão editável da submissão em formatos abertos/Mac/LaTeX ou por link.

Pedido explícito do usuário (2026-11-26): além de `.docx`, aceitar `.odt`
(formato aberto), `.pages` (Mac), `.tex`/`.zip` (LaTeX) ou um link `https://`
(Google Docs, Overleaf...). Exatamente UM dos dois — arquivo ou link —, nunca
os dois e nunca nenhum (CheckConstraint `submissao_editavel_arquivo_xor_link`).
Também corrige a falha de o orientador não ter link nenhum para o editável.
"""

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.template import Context, Template
from django.urls import reverse

from apps.comum.validators import valida_extensao_editavel
from apps.contas.models import PerfilAluno, PerfilProfessor, Usuario
from apps.projetos import services
from apps.projetos.forms import FormularioSubmissao
from apps.projetos.models import Projeto, Submissao
from conftest import gera_cpf

LINK = "https://docs.google.com/document/d/abc123/edit"


def _arquivo(nome, conteudo=b"conteudo"):
    return SimpleUploadedFile(nome, conteudo)


@pytest.fixture
def projeto(db):
    aluno = Usuario.objects.create_user(
        email="aluno.editavel@ufsm.br",
        password="x",
        nome_completo="Aluno Editável",
        papel=Usuario.ALUNO,
        cpf=gera_cpf(950000101),
    )
    PerfilAluno.objects.create(usuario=aluno, matricula="2026EDT0001")
    professor = Usuario.objects.create_user(
        email="professor.editavel@ufsm.br",
        password="x",
        nome_completo="Professor Editável",
        cpf=gera_cpf(950000102),
    )
    PerfilProfessor.objects.create(usuario=professor, siape="9500101")
    return Projeto.objects.create(
        aluno=aluno, orientador=professor, etapa=Projeto.TCC_I, ano=2026, periodo=2
    )


# --- validator ---------------------------------------------------------------


@pytest.mark.parametrize("nome", ["t.docx", "t.odt", "t.pages", "t.tex", "projeto.zip", "T.ODT"])
def test_editavel_aceita_formatos_abertos_mac_e_latex(nome):
    valida_extensao_editavel(_arquivo(nome))  # não levanta


@pytest.mark.parametrize("nome", ["t.pdf", "t.exe", "t.doc", "sem-extensao"])
def test_editavel_recusa_outros_formatos(nome):
    with pytest.raises(ValidationError):
        valida_extensao_editavel(_arquivo(nome))


# --- formulário --------------------------------------------------------------


def _formulario(editavel=None, link=""):
    arquivos = {"pdf": _arquivo("t.pdf")}
    if editavel:
        arquivos["editavel"] = editavel
    return FormularioSubmissao({"link_editavel": link}, arquivos)


def test_formulario_aceita_so_arquivo():
    assert _formulario(editavel=_arquivo("t.odt")).is_valid()


def test_formulario_aceita_so_link():
    assert _formulario(link=LINK).is_valid()


def test_formulario_recusa_arquivo_e_link_juntos():
    formulario = _formulario(editavel=_arquivo("t.odt"), link=LINK)
    assert not formulario.is_valid()
    assert "Envie o arquivo editável ou o link, não os dois." in formulario.non_field_errors()


def test_formulario_recusa_nenhum_dos_dois():
    formulario = _formulario()
    assert not formulario.is_valid()
    assert "Envie o arquivo editável ou informe um link." in formulario.non_field_errors()


def test_formulario_recusa_link_sem_https():
    formulario = _formulario(link="http://docs.google.com/document/d/abc123")
    assert not formulario.is_valid()
    assert "link_editavel" in formulario.errors


# --- serviço -----------------------------------------------------------------


def test_envio_por_link_grava_o_link_sem_arquivo(projeto):
    submissao = services.enviar_submissao(
        projeto, por=projeto.aluno, pdf=_arquivo("t.pdf"), link_editavel=LINK
    )
    submissao.refresh_from_db()
    assert submissao.link_editavel == LINK
    assert not submissao.editavel


def test_reenvio_trocando_arquivo_por_link_limpa_o_arquivo(projeto):
    services.enviar_submissao(
        projeto, por=projeto.aluno, pdf=_arquivo("v1.pdf"), editavel=_arquivo("v1.odt")
    )
    submissao = services.enviar_submissao(
        projeto, por=projeto.aluno, pdf=_arquivo("v2.pdf"), link_editavel=LINK
    )
    submissao.refresh_from_db()
    assert submissao.versao == 2
    assert submissao.link_editavel == LINK
    assert not submissao.editavel


def test_reenvio_trocando_link_por_arquivo_limpa_o_link(projeto):
    services.enviar_submissao(
        projeto, por=projeto.aluno, pdf=_arquivo("v1.pdf"), link_editavel=LINK
    )
    submissao = services.enviar_submissao(
        projeto, por=projeto.aluno, pdf=_arquivo("v2.pdf"), editavel=_arquivo("v2.tex")
    )
    submissao.refresh_from_db()
    assert submissao.link_editavel == ""
    assert submissao.editavel.name.endswith(".tex")


def test_servico_recusa_arquivo_e_link_juntos(projeto):
    with pytest.raises(ValidationError):
        services.enviar_submissao(
            projeto,
            por=projeto.aluno,
            pdf=_arquivo("t.pdf"),
            editavel=_arquivo("t.odt"),
            link_editavel=LINK,
        )
    assert not Submissao.objects.filter(projeto=projeto).exists()


def test_servico_recusa_nenhum_dos_dois(projeto):
    with pytest.raises(ValidationError):
        services.enviar_submissao(projeto, por=projeto.aluno, pdf=_arquivo("t.pdf"))
    assert not Submissao.objects.filter(projeto=projeto).exists()


# --- banco -------------------------------------------------------------------


def test_banco_recusa_arquivo_e_link_juntos(projeto):
    with pytest.raises(IntegrityError), transaction.atomic():
        Submissao.objects.create(
            projeto=projeto, pdf=_arquivo("t.pdf"), editavel=_arquivo("t.odt"), link_editavel=LINK
        )


def test_banco_recusa_nenhum_dos_dois(projeto):
    with pytest.raises(IntegrityError), transaction.atomic():
        Submissao.objects.create(projeto=projeto, pdf=_arquivo("t.pdf"))


# --- telas -------------------------------------------------------------------


def test_filtro_extensao():
    html = Template("{% load arquivos %}{{ nome|extensao }}").render(
        Context({"nome": "submissoes/trabalho_final.ODT"})
    )
    assert html == ".odt"


def test_orientador_ve_o_arquivo_editavel_na_linha_do_tempo(client, projeto):
    services.enviar_submissao(
        projeto, por=projeto.aluno, pdf=_arquivo("t.pdf"), editavel=_arquivo("t.odt")
    )
    client.force_login(projeto.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[projeto.pk])).content.decode()
    assert "Ver editável (.odt)" in html
    assert projeto.submissao.editavel.url in html


def test_orientador_ve_o_link_editavel_na_linha_do_tempo(client, projeto):
    services.enviar_submissao(projeto, por=projeto.aluno, pdf=_arquivo("t.pdf"), link_editavel=LINK)
    client.force_login(projeto.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[projeto.pk])).content.decode()
    assert "Abrir editável (link externo)" in html
    assert f'href="{LINK}"' in html


def test_orientador_ve_o_editavel_depois_de_aprovar_a_versao(client, projeto):
    services.enviar_submissao(projeto, por=projeto.aluno, pdf=_arquivo("t.pdf"), link_editavel=LINK)
    services.revisar_submissao(projeto, por=projeto.orientador, aprovado=True)
    client.force_login(projeto.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[projeto.pk])).content.decode()
    assert f'href="{LINK}"' in html


def test_aluno_ve_o_editavel_enviado_no_meu_tcc(client, projeto):
    services.enviar_submissao(projeto, por=projeto.aluno, pdf=_arquivo("t.pdf"), link_editavel=LINK)
    client.force_login(projeto.aluno)
    html = client.get(reverse("projetos:meu_tcc")).content.decode()
    assert f'href="{LINK}"' in html
    assert projeto.submissao.pdf.url in html


def test_campo_de_link_tem_a_moldura_do_daisyui():
    """`URLInput` não herda de `TextInput` (os dois herdam direto de
    `Input`): sem entrar explicitamente em `aplica_estilo`, o campo de link
    saía sem a classe `input` — transparente, sem moldura (relato do
    usuário, 2026-11-26)."""
    html = str(FormularioSubmissao()["link_editavel"])
    assert 'class="input w-full"' in html


def test_todo_campo_de_entrada_ganha_a_moldura_menos_checkbox():
    """Regra geral de `aplica_estilo` (revisão /simplify, 2026-11-26): todo
    `forms.Input` que não é checkbox/radio/hidden/arquivo recebe
    `input w-full`, sem lista de tipos mantida à mão (o `URLInput` ficou de
    fora uma vez justamente por isso)."""
    from django import forms as dj_forms

    from apps.contas.forms import MisturaAcessibilidadeFormulario

    class Exemplo(MisturaAcessibilidadeFormulario, dj_forms.Form):
        numero = dj_forms.IntegerField()
        data = dj_forms.DateTimeField(widget=dj_forms.DateTimeInput(attrs={"type": "date"}))
        marcado = dj_forms.BooleanField(required=False)
        oculto = dj_forms.CharField(widget=dj_forms.HiddenInput)

    campos = Exemplo().fields
    assert campos["numero"].widget.attrs["class"] == "input w-full"
    assert campos["data"].widget.attrs["class"] == "input w-full"
    assert "class" not in campos["marcado"].widget.attrs
    assert "class" not in campos["oculto"].widget.attrs
