"""Testes de `/orientacoes/`: o link para `projetos:linha_do_tempo` em
qualquer estado, e as views `reabrir_projeto`/`cancelar_projeto` (Bloco D)
acionadas diretamente por POST.

Todos os botões de ação (agendar/editar/cancelar/registrar resultado,
reabrir/cancelar) migraram pra dentro da linha do tempo (pedido do
usuário, 2026-09-23, "visualização + ações") — `/orientacoes/` agora só
lista e linka pra lá; a cobertura de CADA estado mostrando o botão certo
está em `test_linha_do_tempo.py`, não mais aqui."""

import pytest

from apps.comum.semestre import semestre_vigente
from apps.contas.models import PerfilAluno, PerfilProfessor, Usuario
from apps.contas.validators import _digito
from apps.projetos.models import Projeto


def _cpf(indice):
    base = f"{680000000 + indice:09d}"
    d1 = _digito(base, 10)
    d2 = _digito(base + str(d1), 11)
    return base + str(d1) + str(d2)


def _professor(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"professor.orientacoesbancas.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        cpf=_cpf(indice),
    )
    return PerfilProfessor.objects.create(usuario=usuario, siape=f"ORIB{indice:03d}")


def _aluno(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"aluno.orientacoesbancas.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        papel=Usuario.ALUNO,
        cpf=_cpf(indice),
    )
    PerfilAluno.objects.create(usuario=usuario, matricula=f"2026ORIB{indice:03d}")
    return usuario


@pytest.mark.django_db
def test_orientacoes_linka_para_a_linha_do_tempo(client):
    """O link é incondicional (aparece pra qualquer status do projeto) —
    um só teste basta; a cobertura de CADA estado mostrando o botão certo
    é responsabilidade de `test_linha_do_tempo.py`, não desta tela mais."""
    orientador = _professor(1, "Orientador Link")
    aluno = _aluno(2, "Aluno Link")
    ano, periodo = semestre_vigente()
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.EM_ANDAMENTO,
        ano=ano,
        periodo=periodo,
    )
    client.force_login(orientador.usuario)
    resposta = client.get("/orientacoes/")
    assert f"/orientacoes/{projeto.pk}/linha-do-tempo/" in resposta.content.decode()


@pytest.mark.django_db
def test_reabrir_projeto_view_redireciona(client):
    orientador = _professor(9, "Orientador Reabrir View")
    aluno = _aluno(10, "Aluno Reabrir View")
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.REPROVADO,
        ano=2026,
        periodo=1,
    )
    client.force_login(orientador.usuario)
    resposta = client.post(f"/orientacoes/{projeto.pk}/reabrir/")
    assert resposta.status_code == 302
    projeto.refresh_from_db()
    assert projeto.status == Projeto.EM_ANDAMENTO


@pytest.mark.django_db
def test_cancelar_projeto_view_recusa_projeto_alheio_com_404(client):
    orientador = _professor(11, "Orientador Cancelar View")
    outro = _professor(12, "Outro Professor Cancelar View")
    aluno = _aluno(13, "Aluno Cancelar View")
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.REPROVADO,
        ano=2026,
        periodo=1,
    )
    client.force_login(outro.usuario)
    resposta = client.post(f"/orientacoes/{projeto.pk}/cancelar/")
    assert resposta.status_code == 404
