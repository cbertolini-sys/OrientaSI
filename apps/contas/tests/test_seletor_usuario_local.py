"""Seletor de usuário do ambiente local: troca de usuário sem senha, só em dev.

Pedido explícito do usuário (2026-11-26): testar o sistema localmente com
perfis diferentes sem logar e deslogar a cada troca. É um atalho de login
SEM SENHA — por isso as travas (`SELETOR_USUARIO_LOCAL` e `AMBIENTE`) são o
que mais importa testar aqui, e cada uma tem o seu teste de 404.
"""

import pytest
from django.urls import reverse

from apps.contas import services
from apps.contas.models import Usuario


@pytest.fixture
def usuarios(db):
    coordenador = Usuario.objects.create_user(
        email="coord@ufsm.br",
        password="x",
        nome_completo="Carla Coordenadora",
        cpf="12345678909",
        is_coordenador=True,
    )
    professor = Usuario.objects.create_user(
        email="prof@ufsm.br", password="x", nome_completo="Paulo Professor", cpf="98765432100"
    )
    aluno = Usuario.objects.create_user(
        email="aluno@ufsm.br",
        password="x",
        nome_completo="Alice Aluna",
        cpf="52998224725",
        papel=Usuario.ALUNO,
    )
    sugrad = Usuario.objects.create_user(
        email="sugrad@ufsm.br", password="x", nome_completo="Secretaria", papel=Usuario.SUGRAD
    )
    inativo = Usuario.objects.create_user(
        email="inativo@ufsm.br",
        password="x",
        nome_completo="Igor Inativo",
        cpf="11144477735",
        is_active=False,
    )
    return {
        "coordenador": coordenador,
        "professor": professor,
        "aluno": aluno,
        "sugrad": sugrad,
        "inativo": inativo,
    }


URL = "contas:entrar_como"


@pytest.fixture(autouse=True)
def seletor_ligado(settings):
    """O conftest desliga a faixa em todo teste (ver
    `seletor_usuario_local_desligado`); aqui ela é o assunto."""
    settings.SELETOR_USUARIO_LOCAL = True


def usuario_da_sessao(client):
    return client.session.get("_auth_user_id")


def test_troca_para_o_usuario_escolhido_e_volta_para_a_pagina(client, usuarios):
    client.force_login(usuarios["professor"])
    resposta = client.post(reverse(URL), {"usuario": usuarios["aluno"].pk, "next": "/meu-tcc/"})
    assert resposta.status_code == 302
    assert resposta.url == "/meu-tcc/"
    assert usuario_da_sessao(client) == str(usuarios["aluno"].pk)


def test_entra_sem_estar_logado(client, usuarios):
    resposta = client.post(reverse(URL), {"usuario": usuarios["sugrad"].pk, "next": "/"})
    assert resposta.status_code == 302
    assert usuario_da_sessao(client) == str(usuarios["sugrad"].pk)


def test_endereco_de_volta_externo_e_ignorado(client, usuarios):
    resposta = client.post(
        reverse(URL), {"usuario": usuarios["aluno"].pk, "next": "https://malicioso.example/"}
    )
    assert resposta.status_code == 302
    assert resposta.url == "/"


def test_visitante_encerra_a_sessao(client, usuarios):
    client.force_login(usuarios["professor"])
    resposta = client.post(reverse(URL), {"usuario": "", "next": "/catalogo/"})
    assert resposta.status_code == 302
    assert resposta.url == "/catalogo/"
    assert usuario_da_sessao(client) is None


def test_get_nao_troca_usuario(client, usuarios):
    resposta = client.get(reverse(URL), {"usuario": usuarios["aluno"].pk})
    assert resposta.status_code == 405
    assert usuario_da_sessao(client) is None


def test_usuario_inativo_responde_404(client, usuarios):
    resposta = client.post(reverse(URL), {"usuario": usuarios["inativo"].pk})
    assert resposta.status_code == 404
    assert usuario_da_sessao(client) is None


def test_usuario_inexistente_responde_404(client, usuarios):
    resposta = client.post(reverse(URL), {"usuario": 999999})
    assert resposta.status_code == 404


def test_identificador_invalido_responde_404(client, usuarios):
    resposta = client.post(reverse(URL), {"usuario": "abc"})
    assert resposta.status_code == 404


def test_desligado_responde_404(client, usuarios, settings):
    settings.SELETOR_USUARIO_LOCAL = False
    resposta = client.post(reverse(URL), {"usuario": usuarios["aluno"].pk})
    assert resposta.status_code == 404
    assert usuario_da_sessao(client) is None


def test_em_producao_responde_404_mesmo_ligado(client, usuarios, settings):
    """Segunda trava: se alguém ligar a opção em produção por engano, a view
    continua recusando — o atalho é login sem senha."""
    settings.SELETOR_USUARIO_LOCAL = True
    settings.AMBIENTE = "producao"
    resposta = client.post(reverse(URL), {"usuario": usuarios["aluno"].pk})
    assert resposta.status_code == 404
    assert usuario_da_sessao(client) is None


def test_lista_agrupa_por_perfil_e_omite_inativos(usuarios):
    grupos = dict(services.usuarios_para_seletor_local())
    assert list(grupos) == ["Coordenação", "Professores", "Alunos", "SUGRAD"]
    assert grupos["Coordenação"] == [usuarios["coordenador"]]
    assert grupos["Professores"] == [usuarios["professor"]]
    assert grupos["Alunos"] == [usuarios["aluno"]]
    assert grupos["SUGRAD"] == [usuarios["sugrad"]]


def test_faixa_aparece_com_usuarios_e_o_atual_selecionado(client, usuarios):
    client.force_login(usuarios["aluno"])
    html = client.get("/catalogo/").content.decode()
    assert "Ambiente local" in html
    assert 'optgroup label="Coordenação"' in html
    assert "Paulo Professor" in html
    assert "Igor Inativo" not in html
    assert f'value="{usuarios["aluno"].pk}" selected' in html
    assert 'name="next" value="/catalogo/"' in html


def test_faixa_some_quando_desligado(client, usuarios, settings):
    settings.SELETOR_USUARIO_LOCAL = False
    html = client.get("/catalogo/").content.decode()
    assert "Ambiente local" not in html
    assert "Paulo Professor" not in html
