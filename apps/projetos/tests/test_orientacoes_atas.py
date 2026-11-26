"""Testes do link pro Painel SUGRAD em `templates/base.html`.

As ações do Bloco E antes provadas aqui (Aprovar em Aprovado com
Ressalvas, comentário+Reenviar em ata devolvida) migraram pra dentro da
linha do tempo (pedido do usuário, 2026-09-23) — cobertura equivalente em
`test_linha_do_tempo.py`."""

import pytest

from apps.contas.models import PerfilAluno, PerfilProfessor, Usuario
from apps.contas.validators import _digito


def _cpf(indice):
    base = f"{760000000 + indice:09d}"
    d1 = _digito(base, 10)
    d2 = _digito(base + str(d1), 11)
    return base + str(d1) + str(d2)


def _professor(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"professor.orientacoesatas.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        cpf=_cpf(indice),
    )
    return PerfilProfessor.objects.create(usuario=usuario, siape=f"ORIA{indice:03d}")


def _aluno(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"aluno.orientacoesatas.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        papel=Usuario.ALUNO,
        cpf=_cpf(indice),
    )
    PerfilAluno.objects.create(usuario=usuario, matricula=f"2026ORIA{indice:03d}")
    return usuario


@pytest.mark.django_db
def test_base_mostra_link_painel_sugrad_so_para_sugrad(client):
    sugrad = Usuario.objects.create_user(
        email="sugrad.navlink@ufsm.br",
        password="x",
        nome_completo="SUGRAD",
        papel=Usuario.SUGRAD,
        cpf=None,
    )
    client.force_login(sugrad)
    conteudo = client.get("/").content.decode()
    assert 'href="/painel/sugrad/"' in conteudo


@pytest.mark.django_db
def test_base_esconde_link_painel_sugrad_para_professor(client):
    professor = _professor(5, "Professor Sem SUGRAD Link")
    client.force_login(professor.usuario)
    conteudo = client.get("/").content.decode()
    assert 'href="/painel/sugrad/"' not in conteudo
