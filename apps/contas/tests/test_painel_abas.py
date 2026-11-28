"""Painel da coordenação em abas, com busca e paginação (pedido do usuário,
2026-11-26): Professores, Alunos e Convites, cada uma com endereço próprio
(`?aba=`), campo de busca (`q`) e 20 itens por página (`pagina`). As ações
(Promover, Revogar, Reenviar, Convidar) voltam para a mesma aba, busca e
página."""

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.contas import services
from apps.contas.models import Convite, PerfilAluno, PerfilProfessor, Usuario
from conftest import gera_cpf

URL = reverse("contas:painel")


def _cpf(indice):
    return gera_cpf(980000000 + indice)


def _professor(indice, nome, siape=None):
    usuario = Usuario.objects.create_user(
        email=f"prof{indice}@ufsm.br", password="x", nome_completo=nome, cpf=_cpf(indice)
    )
    PerfilProfessor.objects.create(usuario=usuario, siape=siape or f"S{indice:06d}")
    return usuario


def _aluno(indice, nome, matricula=None):
    usuario = Usuario.objects.create_user(
        email=f"aluno{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        cpf=_cpf(indice),
        papel=Usuario.ALUNO,
    )
    PerfilAluno.objects.create(usuario=usuario, matricula=matricula or f"M{indice:06d}")
    return usuario


def _convite(email, coordenador):
    return Convite.objects.create(
        email=email,
        papel=Usuario.ALUNO,
        criado_por=coordenador,
        token_hash=f"hash-{email}",
        expira_em=timezone.now() + timezone.timedelta(days=7),
    )


@pytest.fixture
def coordenador(db):
    usuario = Usuario.objects.create_user(
        email="coord.abas@ufsm.br",
        password="x",
        nome_completo="Coordenadora Abas",
        cpf=_cpf(0),
        is_coordenador=True,
    )
    PerfilProfessor.objects.create(usuario=usuario, siape="C000000")
    return usuario


@pytest.fixture
def logado(client, coordenador):
    client.force_login(coordenador)
    return client


def _html(client, **params):
    return client.get(URL, params).content.decode()


# --- Abas ---------------------------------------------------------------------


def test_aba_padrao_e_professores_e_so_mostra_professores(logado, coordenador):
    _professor(1, "Paula Professora")
    _aluno(2, "Andre Aluno")
    _convite("convidado@ufsm.br", coordenador)

    html = _html(logado)

    assert "Paula Professora" in html
    assert "Andre Aluno" not in html
    assert "convidado@ufsm.br" not in html
    assert 'aria-current="page"' in html.split("Professores (", 1)[0].rsplit("<a", 1)[1]


def test_aba_alunos(logado, coordenador):
    _professor(1, "Paula Professora")
    _aluno(2, "Andre Aluno")

    html = _html(logado, aba="alunos")

    assert "Andre Aluno" in html
    assert "Paula Professora" not in html


def test_aba_convites_tem_formulario_de_convite_e_lista(logado, coordenador):
    _convite("convidado@ufsm.br", coordenador)

    html = _html(logado, aba="convites")

    assert "convidado@ufsm.br" in html
    assert 'id="titulo-convidar"' in html
    assert 'id="titulo-professores"' not in html


def test_aba_invalida_cai_em_professores(logado):
    _professor(1, "Paula Professora")
    assert "Paula Professora" in _html(logado, aba="qualquer")


def test_abas_mostram_os_totais(logado, coordenador):
    _professor(1, "P1")
    _aluno(2, "A1")
    _aluno(3, "A2")
    _convite("c@ufsm.br", coordenador)

    html = _html(logado)

    # coordenador também é professor
    assert "Professores (2)" in html
    assert "Alunos (2)" in html
    assert "Convites (1)" in html


# --- Busca --------------------------------------------------------------------


@pytest.mark.parametrize("termo", ["paula", "prof1@", "SIAPE9"])
def test_busca_de_professores_por_nome_email_ou_siape(logado, termo):
    _professor(1, "Paula Professora", siape="SIAPE9")
    _professor(4, "Rui Outro")

    html = _html(logado, q=termo)

    assert "Paula Professora" in html
    assert "Rui Outro" not in html


@pytest.mark.parametrize("termo", ["andre", "aluno2@", "MAT77"])
def test_busca_de_alunos_por_nome_email_ou_matricula(logado, termo):
    _aluno(2, "Andre Aluno", matricula="MAT77")
    _aluno(5, "Bia Outra")

    html = _html(logado, aba="alunos", q=termo)

    assert "Andre Aluno" in html
    assert "Bia Outra" not in html


def test_busca_de_convites_por_email(logado, coordenador):
    _convite("joana@ufsm.br", coordenador)
    _convite("pedro@ufsm.br", coordenador)

    html = _html(logado, aba="convites", q="joana")

    assert "joana@ufsm.br" in html
    assert "pedro@ufsm.br" not in html


def test_servicos_de_lista_aceitam_busca(coordenador):
    _professor(1, "Paula Professora")
    _aluno(2, "Andre Aluno")
    _convite("joana@ufsm.br", coordenador)

    assert [p.nome_completo for p in services.professores_para_painel("paula")] == [
        "Paula Professora"
    ]
    assert [a.nome_completo for a in services.alunos_sem_tcc_ii_concluido("andre")] == [
        "Andre Aluno"
    ]
    assert [c.email for c in services.convites_pendentes("joana")] == ["joana@ufsm.br"]


# --- Paginação ----------------------------------------------------------------


def test_paginacao_de_20_por_pagina_preservando_a_busca(logado):
    for indice in range(1, 22):
        _aluno(100 + indice, f"Aluno Paginado {indice:02d}")

    primeira = _html(logado, aba="alunos", q="Paginado")
    segunda = _html(logado, aba="alunos", q="Paginado", pagina=2)

    assert primeira.count("Aluno Paginado") == 20
    assert segunda.count("Aluno Paginado") == 1
    assert "Página 1 de 2" in primeira
    assert "aba=alunos&amp;q=Paginado&amp;pagina=2" in primeira


def test_pagina_fora_do_intervalo_cai_na_ultima(logado):
    for indice in range(1, 22):
        _aluno(100 + indice, f"Aluno Paginado {indice:02d}")
    assert "Página 2 de 2" in _html(logado, aba="alunos", pagina=99)


def test_convites_nao_tem_mais_o_corte_de_50(logado, coordenador):
    for indice in range(55):
        _convite(f"lote{indice:02d}@ufsm.br", coordenador)
    html = _html(logado, aba="convites", pagina=3)
    assert "Página 3 de 3" in html


# --- Ações voltam para a mesma aba, busca e página ----------------------------


def test_promover_volta_para_a_mesma_aba_busca_e_pagina(logado):
    alvo = _professor(1, "Paula Professora")
    voltar = f"{URL}?aba=professores&q=paula&pagina=1"

    resposta = logado.post(reverse("contas:promover"), {"usuario_id": alvo.pk, "voltar": voltar})

    assert resposta.status_code == 302
    assert resposta.url == voltar


def test_reenviar_volta_para_a_aba_de_convites(logado, coordenador):
    convite = _convite("joana@ufsm.br", coordenador)
    voltar = f"{URL}?aba=convites&q=joana"

    resposta = logado.post(reverse("contas:reenviar"), {"convite_id": convite.pk, "voltar": voltar})

    assert resposta.url == voltar


def test_voltar_externo_e_ignorado(logado):
    alvo = _professor(1, "Paula Professora")
    resposta = logado.post(
        reverse("contas:promover"),
        {"usuario_id": alvo.pk, "voltar": "https://malicioso.example/painel/"},
    )
    assert resposta.url == URL


def test_voltar_para_outra_tela_do_site_e_ignorado(logado):
    alvo = _professor(1, "Paula Professora")
    resposta = logado.post(
        reverse("contas:promover"), {"usuario_id": alvo.pk, "voltar": "/temas/meus/"}
    )
    assert resposta.url == URL


def test_convidar_volta_para_a_aba_de_convites(logado, settings):
    settings.CELERY_TASK_ALWAYS_EAGER = True
    resposta = logado.post(f"{URL}?aba=convites", {"email": "novo@ufsm.br", "papel": Usuario.ALUNO})
    assert resposta.status_code == 302
    assert resposta.url == f"{URL}?aba=convites"


def test_formularios_de_acao_levam_o_endereco_atual(logado):
    _professor(1, "Paula Professora")
    html = _html(logado, q="paula")
    assert 'name="voltar" value="/painel/?q=paula"' in html


def test_aba_usa_o_servico_vigente_a_cada_requisicao(logado, monkeypatch):
    """O registro das abas guarda o NOME do serviço, procurado a cada
    requisição: trocar `services.<função>` (monkeypatch, ou uma troca futura)
    muda o que a tela lista (achado da revisão de código)."""
    monkeypatch.setattr(services, "convites_pendentes", lambda busca="": Convite.objects.none())
    _convite("some@ufsm.br", Usuario.objects.get(email="coord.abas@ufsm.br"))
    assert "some@ufsm.br" not in _html(logado, aba="convites")
