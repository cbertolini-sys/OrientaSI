"""Testes de `/orientacoes/finalizadas/` — pedido explícito do usuário
(2026-09-23): card de quantidade + lista (aluno, ano/período em que
finalizou, tema) das orientações `CONCLUIDO` do professor autenticado,
complemento de `orientandos_atuais` (que exclui justamente os projetos
terminais)."""

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.bancas.models import Banca
from apps.comum.semestre import semestre_vigente
from apps.contas.models import Area, PerfilAluno, PerfilProfessor, Usuario
from apps.contas.validators import _digito
from apps.documentos import services as documentos_services
from apps.projetos.models import Projeto, Tema


def _cpf(indice):
    """CPF sintético com dígitos verificadores válidos, faixa 910000000+ —
    livre (conferida por grep) para os testes de orientações finalizadas."""
    base = f"{910000000 + indice:09d}"
    d1 = _digito(base, 10)
    d2 = _digito(base + str(d1), 11)
    return base + str(d1) + str(d2)


def _professor(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"professor.finalizadas.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        cpf=_cpf(indice),
    )
    return PerfilProfessor.objects.create(usuario=usuario, siape=f"FIN{indice:03d}")


def _aluno(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"aluno.finalizadas.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        papel=Usuario.ALUNO,
        cpf=_cpf(indice),
    )
    PerfilAluno.objects.create(usuario=usuario, matricula=f"2026FIN{indice:02d}")
    return usuario


@pytest.fixture
def sugrad(db):
    return Usuario.objects.create_user(
        email="sugrad.finalizadas@ufsm.br",
        password="x",
        nome_completo="SUGRAD",
        papel=Usuario.SUGRAD,
        cpf=None,
    )


def _concluir_projeto(orientador, aluno, tema=None, ano=2026, periodo=1, *, sugrad):
    """Fluxo real até `CONCLUIDO`: banca realizada, ata gerada, SUGRAD
    aprova. Mesmo padrão de `apps/documentos/tests/test_revisao.py` — só
    assim `RevisaoSUGRAD.decidida_em` é gravado de verdade, o campo que
    `views.orientacoes_finalizadas` usa pra derivar o ano/período."""
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador,
        tema=tema,
        etapa=Projeto.TCC_I,
        status=Projeto.APROVADO,
        ano=ano,
        periodo=periodo,
    )
    Banca.objects.create(
        projeto=projeto,
        data_hora=timezone.now(),
        local="Sala Finalizadas",
        status=Banca.REALIZADA,
        nota=8.0,
        resultado=Projeto.APROVADO_COM_RESSALVAS,
    )
    ata = documentos_services.gerar_ata(projeto)
    documentos_services.aprovar_ata(ata, por=sugrad)
    projeto.refresh_from_db()
    return projeto


@pytest.mark.django_db
def test_recusa_quem_nao_e_professor(client):
    aluno = _aluno(1, "Aluno Sem Perfil")
    client.force_login(aluno)
    resposta = client.get(reverse("projetos:orientacoes_finalizadas"))
    assert resposta.status_code == 403


@pytest.mark.django_db
def test_mostra_quantidade_e_aluno_tema_ano_periodo(client, sugrad):
    orientador = _professor(2, "Orientador Finalizadas")
    aluno = _aluno(3, "Aluno Finalizado")
    area = Area.objects.create(nome="Área Finalizadas")
    tema = Tema.objects.create(
        professor=orientador, titulo="Tema Finalizado", descricao="Descrição."
    )
    tema.areas.set([area])
    _concluir_projeto(orientador.usuario, aluno, tema=tema, sugrad=sugrad)

    client.force_login(orientador.usuario)
    html = client.get(reverse("projetos:orientacoes_finalizadas")).content.decode()

    assert "Aluno Finalizado" in html
    assert "Tema Finalizado" in html
    ano, periodo = semestre_vigente()
    assert f"({ano}/{periodo})" in html


@pytest.mark.django_db
def test_quantidade_bate_com_o_numero_de_projetos(client, sugrad):
    orientador = _professor(4, "Orientador Quantidade")
    aluno1 = _aluno(5, "Aluno Quantidade Um")
    aluno2 = _aluno(6, "Aluno Quantidade Dois")
    _concluir_projeto(orientador.usuario, aluno1, sugrad=sugrad)
    _concluir_projeto(orientador.usuario, aluno2, sugrad=sugrad)

    client.force_login(orientador.usuario)
    resposta = client.get(reverse("projetos:orientacoes_finalizadas"))
    assert resposta.context["quantidade"] == 2


@pytest.mark.django_db
def test_nao_mostra_projeto_de_outro_professor(client, sugrad):
    dono = _professor(7, "Orientador Dono Finalizadas")
    outro = _professor(8, "Outro Orientador Finalizadas")
    aluno_do_outro = _aluno(9, "Aluno Do Outro Professor")
    _concluir_projeto(outro.usuario, aluno_do_outro, sugrad=sugrad)

    client.force_login(dono.usuario)
    html = client.get(reverse("projetos:orientacoes_finalizadas")).content.decode()
    assert "Aluno Do Outro Professor" not in html


@pytest.mark.django_db
def test_nao_mostra_projeto_nao_concluido(client):
    orientador = _professor(10, "Orientador Em Andamento")
    aluno = _aluno(11, "Aluno Em Andamento Finalizadas")
    Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.EM_ANDAMENTO,
        ano=2026,
        periodo=1,
    )
    client.force_login(orientador.usuario)
    html = client.get(reverse("projetos:orientacoes_finalizadas")).content.decode()
    assert "Aluno Em Andamento Finalizadas" not in html


@pytest.mark.django_db
def test_estado_vazio(client):
    orientador = _professor(12, "Orientador Sem Finalizadas")
    client.force_login(orientador.usuario)
    resposta = client.get(reverse("projetos:orientacoes_finalizadas"))
    assert "Nenhuma orientação finalizada ainda." in resposta.content.decode()
    assert resposta.context["quantidade"] == 0


@pytest.mark.django_db
def test_orientacoes_linka_para_finalizadas(client):
    orientador = _professor(13, "Orientador Link Finalizadas")
    client.force_login(orientador.usuario)
    html = client.get(reverse("projetos:orientacoes")).content.decode()
    assert reverse("projetos:orientacoes_finalizadas") in html
