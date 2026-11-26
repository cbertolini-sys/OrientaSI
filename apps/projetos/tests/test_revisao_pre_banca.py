"""Testes do fluxo de revisão pré-banca (pedido explícito do usuário,
2026-09-23): o orientador aprova ou pede ajuste na submissão do aluno,
possivelmente em várias rodadas, antes de poder agendar a banca
(`services.revisar_submissao`); e confirma (ou troca) o tema de um TCC II
recém-criado automaticamente antes do aluno poder enviar qualquer coisa
(`services.confirmar_tema_tcc_ii`)."""

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from apps.bancas import services as bancas_services
from apps.contas.models import Area, PerfilAluno, PerfilProfessor, Usuario
from apps.contas.validators import _digito
from apps.projetos import services
from apps.projetos.models import Projeto, Submissao, Tema


def _cpf(indice):
    """Faixa 970000000+, livre (conferida por grep) para esta suíte."""
    base = f"{970000000 + indice:09d}"
    d1 = _digito(base, 10)
    d2 = _digito(base + str(d1), 11)
    return base + str(d1) + str(d2)


def _professor(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"professor.revpre.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        cpf=_cpf(indice),
    )
    return PerfilProfessor.objects.create(usuario=usuario, siape=f"REVPRE{indice:03d}")


def _aluno(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"aluno.revpre.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        papel=Usuario.ALUNO,
        cpf=_cpf(indice),
    )
    PerfilAluno.objects.create(usuario=usuario, matricula=f"2026REVPRE{indice:02d}")
    return usuario


@pytest.fixture
def orientador(db):
    return _professor(1, "Orientador Revisão Pré-Banca")


@pytest.fixture
def projeto_com_submissao(db, orientador):
    aluno = _aluno(2, "Aluno Revisão Pré-Banca")
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.EM_ANDAMENTO,
        ano=2026,
        periodo=1,
    )
    Submissao.objects.create(
        projeto=projeto, pdf="submissoes/revpre.pdf", editavel="submissoes/revpre.docx"
    )
    return projeto


# --- services.revisar_submissao -----------------------------------------


@pytest.mark.django_db
def test_revisar_submissao_aprova_libera_agendar_banca(projeto_com_submissao, orientador):
    services.revisar_submissao(projeto_com_submissao, por=orientador.usuario, aprovado=True)
    projeto_com_submissao.submissao.refresh_from_db()
    assert projeto_com_submissao.submissao.aprovada_pelo_orientador is True
    # Prova de ponta a ponta: agendar banca só funciona DEPOIS da aprovação.
    membro1 = _professor(3, "Membro Um Revisão")
    membro2 = _professor(4, "Membro Dois Revisão")
    banca = bancas_services.agendar_banca(
        projeto_com_submissao,
        data_hora=timezone.now(),
        local="Sala 1",
        membros=[{"professor": membro1}, {"professor": membro2}],
        por=orientador.usuario,
    )
    assert banca.pk is not None


@pytest.mark.django_db
def test_revisar_submissao_pedir_ajuste_exige_comentario(projeto_com_submissao, orientador):
    with pytest.raises(ValidationError):
        services.revisar_submissao(
            projeto_com_submissao, por=orientador.usuario, aprovado=False, comentario="   "
        )


@pytest.mark.django_db
def test_revisar_submissao_pedir_ajuste_grava_comentario(projeto_com_submissao, orientador):
    services.revisar_submissao(
        projeto_com_submissao,
        por=orientador.usuario,
        aprovado=False,
        comentario="Falta revisar a introdução.",
    )
    projeto_com_submissao.submissao.refresh_from_db()
    submissao = projeto_com_submissao.submissao
    assert submissao.aprovada_pelo_orientador is False
    assert submissao.comentario_revisao == "Falta revisar a introdução."


@pytest.mark.django_db
def test_revisar_submissao_recusa_quem_nao_e_o_orientador(projeto_com_submissao):
    outro = Usuario.objects.create_user(
        email="outro.revpre@ufsm.br", password="x", nome_completo="Outro Revisão", cpf=_cpf(5)
    )
    with pytest.raises(PermissionDenied):
        services.revisar_submissao(projeto_com_submissao, por=outro, aprovado=True)


@pytest.mark.django_db
def test_revisar_submissao_recusa_fora_de_em_andamento(projeto_com_submissao, orientador):
    projeto_com_submissao.status = Projeto.AGUARDANDO_DEFESA
    projeto_com_submissao.save(update_fields=["status"])
    with pytest.raises(ValidationError):
        services.revisar_submissao(projeto_com_submissao, por=orientador.usuario, aprovado=True)


@pytest.mark.django_db
def test_revisar_submissao_recusa_sem_submissao(orientador):
    aluno = _aluno(6, "Aluno Sem Submissão Revisão")
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.EM_ANDAMENTO,
        ano=2026,
        periodo=1,
    )
    with pytest.raises(ValidationError):
        services.revisar_submissao(projeto, por=orientador.usuario, aprovado=True)


@pytest.mark.django_db
def test_revisar_submissao_novo_reenvio_reseta_aprovacao_anterior(
    projeto_com_submissao, orientador
):
    """Prova de ponta a ponta que `enviar_submissao` reseta a aprovação a
    cada nova versão (o campo pertence à `Submissao`, testado isoladamente
    em `test_submissao.py`; aqui é o ciclo completo: aprova, aluno reenvia,
    a aprovação anterior não vale mais para a versão nova)."""
    services.revisar_submissao(projeto_com_submissao, por=orientador.usuario, aprovado=True)
    services.enviar_submissao(
        projeto_com_submissao,
        por=projeto_com_submissao.aluno,
        pdf="submissoes/v2.pdf",
        editavel="submissoes/v2.docx",
    )
    projeto_com_submissao.submissao.refresh_from_db()
    assert projeto_com_submissao.submissao.aprovada_pelo_orientador is False


@pytest.mark.django_db
def test_revisar_submissao_pedir_ajuste_agenda_email(
    projeto_com_submissao, orientador, settings, django_capture_on_commit_callbacks
):
    from django.core import mail

    settings.CELERY_TASK_ALWAYS_EAGER = True
    with django_capture_on_commit_callbacks(execute=True):
        services.revisar_submissao(
            projeto_com_submissao,
            por=orientador.usuario,
            aprovado=False,
            comentario="Ajuste a metodologia.",
        )
    assert len(mail.outbox) == 1
    assert projeto_com_submissao.aluno.email in mail.outbox[0].to


# --- views: aprovar-versao / pedir-ajuste -------------------------------


@pytest.mark.django_db
def test_aprovar_versao_view_redireciona_para_linha_do_tempo(
    client, projeto_com_submissao, orientador
):
    client.force_login(orientador.usuario)
    resposta = client.post(f"/orientacoes/{projeto_com_submissao.pk}/aprovar-versao/")
    assert resposta.status_code == 302
    projeto_com_submissao.submissao.refresh_from_db()
    assert projeto_com_submissao.submissao.aprovada_pelo_orientador is True


@pytest.mark.django_db
def test_aprovar_versao_view_recusa_projeto_alheio_com_404(client, projeto_com_submissao):
    outro = _professor(7, "Outro Professor Aprovar Versão")
    client.force_login(outro.usuario)
    resposta = client.post(f"/orientacoes/{projeto_com_submissao.pk}/aprovar-versao/")
    assert resposta.status_code == 404


@pytest.mark.django_db
def test_pedir_ajuste_view_get_mostra_formulario(client, projeto_com_submissao, orientador):
    client.force_login(orientador.usuario)
    resposta = client.get(f"/orientacoes/{projeto_com_submissao.pk}/pedir-ajuste/")
    assert resposta.status_code == 200


@pytest.mark.django_db
def test_pedir_ajuste_view_post_grava_e_redireciona(client, projeto_com_submissao, orientador):
    client.force_login(orientador.usuario)
    resposta = client.post(
        f"/orientacoes/{projeto_com_submissao.pk}/pedir-ajuste/",
        {"comentario": "Revise as referências."},
    )
    assert resposta.status_code == 302
    projeto_com_submissao.submissao.refresh_from_db()
    assert projeto_com_submissao.submissao.comentario_revisao == "Revise as referências."


@pytest.mark.django_db
def test_pedir_ajuste_view_sem_comentario_reexibe_formulario(
    client, projeto_com_submissao, orientador
):
    client.force_login(orientador.usuario)
    resposta = client.post(
        f"/orientacoes/{projeto_com_submissao.pk}/pedir-ajuste/", {"comentario": ""}
    )
    assert resposta.status_code == 200
    projeto_com_submissao.submissao.refresh_from_db()
    assert projeto_com_submissao.submissao.comentario_revisao == ""


# --- services.confirmar_tema_tcc_ii -------------------------------------


@pytest.fixture
def tcc_ii_sem_tema_confirmado(db, orientador):
    aluno = _aluno(8, "Aluno TCC II Sem Tema")
    return Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_II,
        status=Projeto.EM_ANDAMENTO,
        tema_confirmado=False,
        ano=2026,
        periodo=1,
    )


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_com_tema_do_proprio_professor(
    tcc_ii_sem_tema_confirmado, orientador
):
    area = Area.objects.create(nome="Área Confirmar Tema")
    tema = Tema.objects.create(
        professor=orientador, titulo="Tema Confirmado", descricao="Descrição."
    )
    tema.areas.set([area])
    services.confirmar_tema_tcc_ii(tcc_ii_sem_tema_confirmado, tema=tema, por=orientador.usuario)
    tcc_ii_sem_tema_confirmado.refresh_from_db()
    assert tcc_ii_sem_tema_confirmado.tema_id == tema.id
    assert tcc_ii_sem_tema_confirmado.tema_confirmado is True


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_aceita_none(tcc_ii_sem_tema_confirmado, orientador):
    services.confirmar_tema_tcc_ii(tcc_ii_sem_tema_confirmado, tema=None, por=orientador.usuario)
    tcc_ii_sem_tema_confirmado.refresh_from_db()
    assert tcc_ii_sem_tema_confirmado.tema_id is None
    assert tcc_ii_sem_tema_confirmado.tema_confirmado is True


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_recusa_tema_de_outro_professor(
    tcc_ii_sem_tema_confirmado, orientador
):
    outro = _professor(9, "Outro Professor Dono do Tema")
    area = Area.objects.create(nome="Área Outro Professor")
    tema_alheio = Tema.objects.create(professor=outro, titulo="Tema Alheio", descricao="Descrição.")
    tema_alheio.areas.set([area])
    with pytest.raises(PermissionDenied):
        services.confirmar_tema_tcc_ii(
            tcc_ii_sem_tema_confirmado, tema=tema_alheio, por=orientador.usuario
        )


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_recusa_ja_confirmado(tcc_ii_sem_tema_confirmado, orientador):
    services.confirmar_tema_tcc_ii(tcc_ii_sem_tema_confirmado, tema=None, por=orientador.usuario)
    with pytest.raises(ValidationError):
        services.confirmar_tema_tcc_ii(
            tcc_ii_sem_tema_confirmado, tema=None, por=orientador.usuario
        )


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_recusa_tcc_i(orientador):
    aluno = _aluno(10, "Aluno TCC I Confirmar Tema")
    tcc_i = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.EM_ANDAMENTO,
        ano=2026,
        periodo=1,
    )
    with pytest.raises(ValidationError):
        services.confirmar_tema_tcc_ii(tcc_i, tema=None, por=orientador.usuario)


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_recusa_quem_nao_e_o_orientador(tcc_ii_sem_tema_confirmado):
    outro = Usuario.objects.create_user(
        email="outro.confirmartema@ufsm.br",
        password="x",
        nome_completo="Outro Confirmar Tema",
        cpf=_cpf(11),
    )
    with pytest.raises(PermissionDenied):
        services.confirmar_tema_tcc_ii(tcc_ii_sem_tema_confirmado, tema=None, por=outro)


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_libera_envio_do_aluno(tcc_ii_sem_tema_confirmado, orientador):
    """Ponta a ponta: antes de confirmar, `enviar_submissao` recusa; depois
    de confirmar, aceita."""
    with pytest.raises(ValidationError):
        services.enviar_submissao(
            tcc_ii_sem_tema_confirmado,
            por=tcc_ii_sem_tema_confirmado.aluno,
            pdf="submissoes/tema-pendente.pdf",
            editavel="submissoes/tema-pendente.docx",
        )
    services.confirmar_tema_tcc_ii(tcc_ii_sem_tema_confirmado, tema=None, por=orientador.usuario)
    submissao = services.enviar_submissao(
        tcc_ii_sem_tema_confirmado,
        por=tcc_ii_sem_tema_confirmado.aluno,
        pdf="submissoes/tema-confirmado.pdf",
        editavel="submissoes/tema-confirmado.docx",
    )
    assert submissao.pk is not None


# --- view: confirmar-tema ------------------------------------------------


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_view_get_mostra_formulario(
    client, tcc_ii_sem_tema_confirmado, orientador
):
    client.force_login(orientador.usuario)
    resposta = client.get(f"/orientacoes/{tcc_ii_sem_tema_confirmado.pk}/confirmar-tema/")
    assert resposta.status_code == 200


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_view_post_sem_tema_confirma_e_redireciona(
    client, tcc_ii_sem_tema_confirmado, orientador
):
    client.force_login(orientador.usuario)
    resposta = client.post(
        f"/orientacoes/{tcc_ii_sem_tema_confirmado.pk}/confirmar-tema/", {"tema": ""}
    )
    assert resposta.status_code == 302
    tcc_ii_sem_tema_confirmado.refresh_from_db()
    assert tcc_ii_sem_tema_confirmado.tema_confirmado is True


@pytest.mark.django_db
def test_confirmar_tema_tcc_ii_view_recusa_projeto_alheio_com_404(
    client, tcc_ii_sem_tema_confirmado
):
    outro = _professor(12, "Outro Professor View Confirmar Tema")
    client.force_login(outro.usuario)
    resposta = client.get(f"/orientacoes/{tcc_ii_sem_tema_confirmado.pk}/confirmar-tema/")
    assert resposta.status_code == 404
