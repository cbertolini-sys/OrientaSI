"""Testes de `services.aprovar_projeto` (Bloco E/F, exclusivo do TCC II
desde o acréscimo pedido explicitamente pelo usuário, 2026-09-23 — ver
CLAUDE.md, "Ciclo de Vida") e do filtro ampliado de `orientandos_atuais`
(spec §3.6). Os três gates do TCC II "com ressalvas" (checklist, termo,
versão revisada) já têm suíte própria em `test_tcc_ii.py`; este arquivo
foca no mecanismo geral de `aprovar_projeto` (permissão, atomicidade,
nota/parecer) usando o caminho mais simples — um TCC II aprovado DIRETO na
banca, sem ressalva nenhuma para corrigir."""

import pytest
from django.core.exceptions import PermissionDenied, ValidationError
from django.utils import timezone

from apps.bancas.models import Banca
from apps.comum.semestre import semestre_vigente
from apps.contas.models import PerfilAluno, PerfilProfessor, Usuario
from apps.contas.validators import _digito
from apps.projetos import services
from apps.projetos.models import Projeto


def _cpf(indice):
    base = f"{710000000 + indice:09d}"
    d1 = _digito(base, 10)
    d2 = _digito(base + str(d1), 11)
    return base + str(d1) + str(d2)


def _professor(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"professor.aprovacao.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        cpf=_cpf(indice),
    )
    return PerfilProfessor.objects.create(usuario=usuario, siape=f"APROV{indice:03d}")


def _aluno(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"aluno.aprovacao.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        papel=Usuario.ALUNO,
        cpf=_cpf(indice),
    )
    PerfilAluno.objects.create(usuario=usuario, matricula=f"2026APROV{indice:02d}")
    return usuario


@pytest.fixture
def orientador(db):
    return _professor(1, "Orientador Aprovação")


@pytest.fixture
def projeto_tcc_ii_aprovado_direto(db, orientador):
    """TCC II aprovado DIRETO na banca (sem ressalvas) — pedido explícito
    do usuário (2026-09-23): esse caminho não passa pelo checklist/versão
    revisada (exclusivos de "com ressalvas", ver `test_tcc_ii.py`), mas o
    TERMO de aceite de publicação continua obrigatório nos dois caminhos
    (achado desta rodada: sem ele, um TCC II aprovado direto concluiria
    sem nunca poder aparecer no catálogo público) — a fixture já assina.
    `aprovar_projeto` exige uma `Banca` `REALIZADA` — sem ela, `gerar_ata`
    levanta `Banca.DoesNotExist`."""
    from apps.projetos.models import TermoPublicacao

    ano, periodo = semestre_vigente()
    aluno = _aluno(2, "Aluno Aprovado Direto")
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_II,
        status=Projeto.APROVADO,
        ano=ano,
        periodo=periodo,
    )
    Banca.objects.create(
        projeto=projeto,
        data_hora=timezone.now(),
        local="Sala 1",
        status=Banca.REALIZADA,
        nota=8.0,
        resultado=Projeto.APROVADO,
    )
    TermoPublicacao.objects.create(projeto=projeto)
    return projeto


@pytest.mark.django_db
def test_aprovar_projeto_muda_status(projeto_tcc_ii_aprovado_direto, orientador):
    services.aprovar_projeto(
        projeto_tcc_ii_aprovado_direto, por=orientador.usuario, nota=8.0, parecer="Aprovado."
    )
    projeto_tcc_ii_aprovado_direto.refresh_from_db()
    assert projeto_tcc_ii_aprovado_direto.status == Projeto.APROVADO


@pytest.mark.django_db
def test_aprovar_projeto_substitui_nota_e_comentario_da_banca(
    projeto_tcc_ii_aprovado_direto, orientador
):
    """Pedido explícito do usuário (2026-09-23): a nota/parecer digitados
    aqui SUBSTITUEM o que a banca registrou na defesa (`Banca.nota=8.0`,
    sem comentário, na fixture) — não é um campo novo em `Projeto`."""
    services.aprovar_projeto(
        projeto_tcc_ii_aprovado_direto,
        por=orientador.usuario,
        nota=9.5,
        parecer="Trabalho de excelente qualidade.",
    )
    banca = projeto_tcc_ii_aprovado_direto.bancas.get()
    assert banca.nota == 9.5
    assert banca.comentario == "Trabalho de excelente qualidade."


@pytest.mark.django_db
def test_aprovar_projeto_recusa_aprovado_direto_sem_termo(orientador):
    """Pedido explícito do usuário (2026-09-23): o termo de aceite de
    publicação continua obrigatório mesmo quando a banca aprovou DIRETO
    (sem ressalvas) — sem ele, um TCC II concluiria sem nunca poder
    aparecer no catálogo público."""
    ano, periodo = semestre_vigente()
    aluno = _aluno(10, "Aluno Aprovado Direto Sem Termo")
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_II,
        status=Projeto.APROVADO,
        ano=ano,
        periodo=periodo,
    )
    Banca.objects.create(
        projeto=projeto,
        data_hora=timezone.now(),
        local="Sala 1",
        status=Banca.REALIZADA,
        nota=8.0,
        resultado=Projeto.APROVADO,
    )
    with pytest.raises(ValidationError):
        services.aprovar_projeto(projeto, por=orientador.usuario, nota=8.0, parecer="Aprovado.")


@pytest.mark.django_db
def test_aprovar_projeto_recusa_quem_nao_e_o_orientador(projeto_tcc_ii_aprovado_direto):
    outro = Usuario.objects.create_user(
        email="outro.aprovar@ufsm.br", password="x", nome_completo="Outro Aprovar", cpf=_cpf(3)
    )
    with pytest.raises(PermissionDenied):
        services.aprovar_projeto(
            projeto_tcc_ii_aprovado_direto, por=outro, nota=8.0, parecer="Aprovado."
        )


@pytest.mark.django_db
def test_aprovar_projeto_recusa_fora_de_aprovado_ou_com_ressalvas(
    projeto_tcc_ii_aprovado_direto, orientador
):
    projeto_tcc_ii_aprovado_direto.status = Projeto.EM_ANDAMENTO
    projeto_tcc_ii_aprovado_direto.save()
    with pytest.raises(ValidationError):
        services.aprovar_projeto(
            projeto_tcc_ii_aprovado_direto, por=orientador.usuario, nota=8.0, parecer="Aprovado."
        )


@pytest.mark.django_db
def test_aprovar_projeto_recusa_tcc_i(orientador):
    """Pedido explícito do usuário (2026-09-23): "remover a etapa inteira
    da linha do tempo do TCC I" — o TCC I nunca confirma nada, a ata sai
    na hora dentro de `apps.bancas.services.registrar_resultado`. Defesa
    em profundidade: mesmo que a tela não ofereça mais o link, o serviço
    recusa uma chamada direta.

    Mensagem específica no `pytest.raises` (achado desta rodada, prova por
    mutação: desligar só o gate de etapa e rodar este teste): sem o termo
    assinado (este TCC I, claro, nunca tem `termo_publicacao`), o gate
    "termo obrigatório" TAMBÉM levantaria `ValidationError` — uma checagem
    vizinha mascarando a ausência da de etapa. Casar a mensagem exata é o
    que garante que É a checagem de etapa quem está barrando."""
    ano, periodo = semestre_vigente()
    aluno = _aluno(9, "Aluno TCC I Confirmação")
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.APROVADO,
        ano=ano,
        periodo=periodo,
    )
    Banca.objects.create(
        projeto=projeto,
        data_hora=timezone.now(),
        local="Sala 1",
        status=Banca.REALIZADA,
        nota=8.0,
        resultado=Projeto.APROVADO,
    )
    with pytest.raises(ValidationError, match="O TCC I não passa por confirmação"):
        services.aprovar_projeto(projeto, por=orientador.usuario, nota=8.0, parecer="Aprovado.")


@pytest.mark.django_db
def test_aprovar_projeto_e_atomico_uma_falha_na_ata_desfaz_o_status(
    projeto_tcc_ii_aprovado_direto, orientador, monkeypatch
):
    """ACHADO C2/H8 da auditoria (2026-09-22): antes, `projeto.status =
    APROVADO` era salvo e JÁ COMMITADO (autocommit puro, sem
    `ATOMIC_REQUESTS`) antes de `gerar_ata` rodar — uma falha no meio de
    `gerar_ata` (WeasyPrint, MinIO/S3) deixava o projeto travado em
    `Aprovado` PARA SEMPRE, sem `Ata` e sem nenhum jeito de repetir a ação.
    Prova por mutação: remover o `@transaction.atomic` de `aprovar_projeto`
    faz este teste reprovar — o `status`/nota ficariam gravados mesmo com
    `gerar_ata` tendo levantado."""
    import apps.documentos.services as documentos_services

    def _gerar_ata_com_falha(projeto):
        raise RuntimeError("Falha simulada no WeasyPrint/MinIO.")

    monkeypatch.setattr(documentos_services, "gerar_ata", _gerar_ata_com_falha)

    with pytest.raises(RuntimeError):
        services.aprovar_projeto(
            projeto_tcc_ii_aprovado_direto, por=orientador.usuario, nota=8.0, parecer="Aprovado."
        )

    projeto_tcc_ii_aprovado_direto.refresh_from_db()
    assert projeto_tcc_ii_aprovado_direto.status == Projeto.APROVADO
    banca = projeto_tcc_ii_aprovado_direto.bancas.get()
    assert banca.comentario == ""


@pytest.mark.django_db
def test_orientandos_atuais_inclui_aprovado_com_ressalvas_e_aprovado(orientador):
    ano, periodo = semestre_vigente()
    aluno_ressalvas = _aluno(4, "Aluno Ressalvas Dois")
    Projeto.objects.create(
        aluno=aluno_ressalvas,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.APROVADO_COM_RESSALVAS,
        ano=ano,
        periodo=periodo,
    )
    aluno_aprovado = _aluno(5, "Aluno Aprovado")
    Projeto.objects.create(
        aluno=aluno_aprovado,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.APROVADO,
        ano=ano,
        periodo=periodo,
    )
    resultado = {p.aluno_id for p in services.orientandos_atuais(orientador)}
    assert aluno_ressalvas.id in resultado
    assert aluno_aprovado.id in resultado


@pytest.mark.django_db
def test_orientandos_atuais_exclui_concluido(orientador):
    ano, periodo = semestre_vigente()
    aluno_concluido = _aluno(6, "Aluno Concluído")
    Projeto.objects.create(
        aluno=aluno_concluido,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.CONCLUIDO,
        ano=ano,
        periodo=periodo,
    )
    resultado = {p.aluno_id for p in services.orientandos_atuais(orientador)}
    assert aluno_concluido.id not in resultado


@pytest.mark.django_db
def test_aprovar_projeto_view_redireciona(client, projeto_tcc_ii_aprovado_direto, orientador):
    client.force_login(orientador.usuario)
    resposta = client.post(
        f"/orientacoes/{projeto_tcc_ii_aprovado_direto.pk}/aprovar/",
        {"nota": "8.0", "parecer": "Aprovado."},
    )
    assert resposta.status_code == 302
    projeto_tcc_ii_aprovado_direto.refresh_from_db()
    assert projeto_tcc_ii_aprovado_direto.status == Projeto.APROVADO


@pytest.mark.django_db
def test_aprovar_projeto_view_recusa_projeto_alheio_com_404(client, projeto_tcc_ii_aprovado_direto):
    outro = _professor(7, "Outro Professor Aprovar View")
    client.force_login(outro.usuario)
    resposta = client.post(f"/orientacoes/{projeto_tcc_ii_aprovado_direto.pk}/aprovar/")
    assert resposta.status_code == 404


@pytest.mark.django_db
def test_reenviar_ata_view_redireciona(client, orientador):
    from apps.bancas.models import Banca
    from apps.documentos import services as documentos_services

    aluno = _aluno(8, "Aluno Reenviar View")
    projeto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_I,
        status=Projeto.APROVADO,
        ano=2026,
        periodo=1,
    )
    Banca.objects.create(
        projeto=projeto,
        data_hora=timezone.now(),
        local="Sala 1",
        status=Banca.REALIZADA,
        nota=7.0,
        resultado=Projeto.APROVADO,
    )
    ata = documentos_services.gerar_ata(projeto)
    sugrad = Usuario.objects.create_user(
        email="sugrad.reenviarview@ufsm.br",
        password="x",
        nome_completo="SUGRAD",
        papel=Usuario.SUGRAD,
        cpf=None,
    )
    documentos_services.devolver_ata(ata, por=sugrad, comentario="Falta algo.")

    client.force_login(orientador.usuario)
    resposta = client.post(f"/orientacoes/{ata.pk}/reenviar-sugrad/")
    assert resposta.status_code == 302
    ata.revisao.refresh_from_db()
    from apps.documentos.models import RevisaoSUGRAD

    assert ata.revisao.status == RevisaoSUGRAD.PENDENTE

    # ACHADO H7 da auditoria (2026-09-22): um segundo POST (a ata já não
    # está mais DEVOLVIDA) não deveria vazar como 500.
    segunda = client.post(f"/orientacoes/{ata.pk}/reenviar-sugrad/")
    assert segunda.status_code == 302
