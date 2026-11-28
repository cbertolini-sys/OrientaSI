"""Testes da linha do tempo (`projetos:linha_do_tempo`) — tela comum a
aluno, orientador e coordenação (pedido explícito do usuário, 2026-09-23):
o fluxograma real de um aluno específico (TCC I, ata do TCC I, TCC II,
checklist, ata do TCC II, até o fim), com as ações que antes ficavam
soltas em Orientandos atuais (agendar banca, aprovar, gerenciar
correções, reenviar à SUGRAD, reabrir/cancelar) migradas pra dentro do
passo certo."""

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.contas.models import Area, PerfilAluno, PerfilProfessor, Usuario
from apps.contas.validators import _digito
from apps.projetos import permissions, services
from apps.projetos.models import Projeto, Tema


def _cpf(indice):
    """CPF sintético com dígitos verificadores válidos, faixa 900000000+ —
    livre (conferida por grep) para os testes da linha do tempo."""
    base = f"{900000000 + indice:09d}"
    d1 = _digito(base, 10)
    d2 = _digito(base + str(d1), 11)
    return base + str(d1) + str(d2)


def _professor(indice, nome, coordenador=False):
    usuario = Usuario.objects.create_user(
        email=f"professor.lt.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        cpf=_cpf(indice),
        is_coordenador=coordenador,
        is_staff=coordenador,
    )
    return PerfilProfessor.objects.create(usuario=usuario, siape=f"LT{indice:03d}")


def _aluno(indice, nome):
    usuario = Usuario.objects.create_user(
        email=f"aluno.lt.{indice}@ufsm.br",
        password="x",
        nome_completo=nome,
        papel=Usuario.ALUNO,
        cpf=_cpf(indice),
    )
    PerfilAluno.objects.create(usuario=usuario, matricula=f"2026LT{indice:02d}")
    return usuario


def _tema(indice, professor):
    area = Area.objects.create(nome=f"Área LT {indice}")
    tema = Tema.objects.create(
        professor=professor, titulo=f"Tema LT {indice}", descricao="Descrição de teste."
    )
    tema.areas.set([area])
    return tema


@pytest.fixture
def tcc_i(db):
    orientador = _professor(1, "Orientador Linha do Tempo")
    aluno = _aluno(2, "Aluno Linha do Tempo")
    tema = _tema(1, orientador)
    return Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        tema=tema,
        etapa=Projeto.TCC_I,
        status=Projeto.EM_ANDAMENTO,
        ano=2026,
        periodo=1,
    )


@pytest.mark.django_db
def test_linha_do_tempo_do_aluno_resolve_so_tcc_i(tcc_i):
    resolvido_i, resolvido_ii = services.linha_do_tempo_do_aluno(tcc_i)
    assert resolvido_i == tcc_i
    assert resolvido_ii is None


@pytest.mark.django_db
def test_linha_do_tempo_do_aluno_resolve_os_dois(tcc_i):
    tcc_ii = Projeto.objects.create(
        aluno=tcc_i.aluno,
        orientador=tcc_i.orientador,
        etapa=Projeto.TCC_II,
        status=Projeto.EM_ANDAMENTO,
        anterior=tcc_i,
        ano=2026,
        periodo=2,
    )
    resolvido_i, resolvido_ii = services.linha_do_tempo_do_aluno(tcc_ii)
    assert resolvido_i == tcc_i
    assert resolvido_ii == tcc_ii


@pytest.mark.django_db
def test_linha_do_tempo_do_aluno_resolve_so_tcc_ii_manual():
    """`criar_tcc_ii_manual` (Bloco F) cria um TCC II sem TCC I nenhum no
    sistema — `linha_do_tempo_do_aluno` precisa devolver `tcc_i=None`, não
    um `Projeto.DoesNotExist`."""
    orientador = _professor(3, "Orientador TCC II Solo")
    aluno = _aluno(4, "Aluno TCC II Solo")
    tcc_ii = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_II,
        status=Projeto.EM_ANDAMENTO,
        ano=2026,
        periodo=1,
    )
    resolvido_i, resolvido_ii = services.linha_do_tempo_do_aluno(tcc_ii)
    assert resolvido_i is None
    assert resolvido_ii == tcc_ii


# --- Permissão ---------------------------------------------------------


@pytest.mark.django_db
def test_pode_ver_linha_do_tempo_aluno_dono(tcc_i):
    assert permissions.pode_ver_linha_do_tempo(tcc_i.aluno, tcc_i)


@pytest.mark.django_db
def test_pode_ver_linha_do_tempo_orientador_dono(tcc_i):
    assert permissions.pode_ver_linha_do_tempo(tcc_i.orientador, tcc_i)


@pytest.mark.django_db
def test_pode_ver_linha_do_tempo_coordenador(tcc_i):
    coordenadora = _professor(5, "Coordenadora Linha do Tempo", coordenador=True)
    assert permissions.pode_ver_linha_do_tempo(coordenadora.usuario, tcc_i)


@pytest.mark.django_db
def test_pode_ver_linha_do_tempo_recusa_terceiro(tcc_i):
    """Nem aluno, nem orientador, nem coordenação: outro professor
    qualquer não tem posse nem papel nenhum sobre este projeto."""
    outro = _professor(6, "Outro Professor Linha do Tempo")
    assert not permissions.pode_ver_linha_do_tempo(outro.usuario, tcc_i)


@pytest.mark.django_db
def test_view_recusa_terceiro_com_403(client, tcc_i):
    outro = _professor(7, "Outro Professor View")
    client.force_login(outro.usuario)
    resposta = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk]))
    assert resposta.status_code == 403


@pytest.mark.django_db
def test_view_aceita_aluno_orientador_e_coordenacao(client, tcc_i):
    coordenadora = _professor(8, "Coordenadora View", coordenador=True)
    for usuario in (tcc_i.aluno, tcc_i.orientador, coordenadora.usuario):
        client.force_login(usuario)
        resposta = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk]))
        assert resposta.status_code == 200, usuario.email


# --- Conteúdo e ações ---------------------------------------------------


@pytest.mark.django_db
def test_view_mostra_o_nome_do_aluno_e_o_tema(client, tcc_i):
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert tcc_i.aluno.nome_completo in html
    assert tcc_i.tema.titulo in html


@pytest.mark.django_db
def test_view_mostra_coorientador_interno(client, tcc_i):
    """Migrado de `test_orientacoes_tcc_ii.py` (2026-09-23): `/orientacoes/`
    parou de mostrar o tema/coorientador na lista (pedido do usuário — "só
    os botões, uma linha"); essa informação continua visível aqui, no
    passo "Tema e orientador"."""
    coorientador = _professor(16, "Coorientador Linha do Tempo")
    tcc_i.coorientador = coorientador
    tcc_i.save(update_fields=["coorientador"])
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert "Coorientador Linha do Tempo" in html


@pytest.mark.django_db
def test_view_so_orientador_ve_o_botao_de_agendar_banca(client, tcc_i):
    """Achado do pedido do usuário: "visualização + ações" — só o
    orientador DESTE projeto vê os botões de ação; aluno e coordenação só
    acompanham. Envia a submissão primeiro (`agendar_banca` exige isso, e
    o link "Agendar banca" só aparece depois do envio)."""
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.projetos.models import Submissao

    Submissao.objects.create(
        projeto=tcc_i,
        pdf=SimpleUploadedFile("trabalho.pdf", b"%PDF-1.4", content_type="application/pdf"),
        editavel=SimpleUploadedFile(
            "trabalho.docx",
            b"docx",
            content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        aprovada_pelo_orientador=True,
    )
    coordenadora = _professor(9, "Coordenadora Botao", coordenador=True)

    client.force_login(tcc_i.orientador)
    html_orientador = client.get(
        reverse("projetos:linha_do_tempo", args=[tcc_i.pk])
    ).content.decode()
    assert "Agendar banca" in html_orientador

    client.force_login(tcc_i.aluno)
    html_aluno = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert "Agendar banca" not in html_aluno

    client.force_login(coordenadora.usuario)
    html_coordenacao = client.get(
        reverse("projetos:linha_do_tempo", args=[tcc_i.pk])
    ).content.decode()
    assert "Agendar banca" not in html_coordenacao


@pytest.mark.django_db
def test_view_mostra_tcc_ii_quando_existe(client, tcc_i):
    Projeto.objects.create(
        aluno=tcc_i.aluno,
        orientador=tcc_i.orientador,
        etapa=Projeto.TCC_II,
        status=Projeto.EM_ANDAMENTO,
        anterior=tcc_i,
        ano=2026,
        periodo=2,
    )
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert "TCC II" in html
    assert "Checklist de correções" in html
    assert "Termo de aceite de publicação" in html


@pytest.mark.django_db
def test_view_nao_mostra_checklist_para_tcc_i(client, tcc_i):
    """O checklist e o termo são exclusivos do TCC II (CLAUDE.md) — a
    seção do PRÓPRIO TCC I (`_linha_do_tempo_etapas.html`) não pode
    oferecer esses passos. `status=CANCELADO` desliga o roadmap do TCC II
    (achado do pedido do usuário, 2026-09-23) — sem isso, o roadmap
    mencionaria os dois títulos como passo FUTURO do TCC II, o que é
    esperado e não o que este teste prova."""
    tcc_i.status = Projeto.CANCELADO
    tcc_i.save(update_fields=["status"])
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert "Checklist de correções" not in html
    assert "Termo de aceite de publicação" not in html


@pytest.mark.django_db
def test_view_mostra_roadmap_do_tcc_ii_quando_ainda_nao_existe(client, tcc_i):
    """Pedido explícito do usuário (2026-09-23): "linha completa" pra quem
    começou pelo TCC I — os passos do TCC II aparecem como roadmap
    pendente mesmo antes do TCC II existir de verdade, não só depois do
    TCC I concluído (`EM_ANDAMENTO` já deve mostrar o caminho inteiro)."""
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert "TCC II" in html
    assert "Ainda não criado." in html
    assert "Checklist de correções" in html
    assert "TCC II concluído" in html


@pytest.mark.django_db
def test_view_nao_mostra_roadmap_do_tcc_ii_quando_tcc_i_cancelado(client, tcc_i):
    """Cancelado é estado terminal sem próximo passo (CLAUDE.md) — prometer
    um TCC II que nunca vai nascer automaticamente seria enganoso."""
    tcc_i.status = Projeto.CANCELADO
    tcc_i.save(update_fields=["status"])
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert "TCC II" not in html


@pytest.mark.django_db
def test_view_mostra_roadmap_do_tcc_ii_quando_tcc_i_reprovado(client, tcc_i):
    """Reprovado NÃO é terminal (o orientador pode reabrir) — o roadmap
    continua fazendo sentido, diferente de Cancelado."""
    tcc_i.status = Projeto.REPROVADO
    tcc_i.save(update_fields=["status"])
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert "TCC II" in html
    assert "Ainda não criado." in html


@pytest.mark.django_db
def test_view_nao_mostra_tcc_i_nem_roadmap_quando_aluno_alocado_direto_no_tcc_ii(client):
    """`criar_tcc_ii_manual` (Bloco F): aluno sem TCC I no sistema — a
    tela mostra só a linha do tempo do TCC II, sem seção "TCC I" e sem
    nenhum roadmap (não há de onde "vir", `tcc_i` é `None`)."""
    orientador = _professor(17, "Orientador TCC II Direto")
    aluno = _aluno(18, "Aluno TCC II Direto")
    tcc_ii_direto = Projeto.objects.create(
        aluno=aluno,
        orientador=orientador.usuario,
        etapa=Projeto.TCC_II,
        status=Projeto.EM_ANDAMENTO,
        ano=2026,
        periodo=1,
    )
    client.force_login(orientador.usuario)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_ii_direto.pk])).content.decode()
    # `id="titulo-tcc-i"`, não a substring "TCC I": "TCC II" também
    # contém "TCC I" (a segunda seção real, que deve aparecer aqui).
    assert 'id="titulo-tcc-i"' not in html
    assert "Ainda não criado." not in html


@pytest.mark.django_db
def test_view_mostra_acoes_de_banca_agendada(client, tcc_i):
    """Migrado de `test_orientacoes_bancas.py` (2026-09-23): antes provava
    que `/orientacoes/` mostrava editar/cancelar/registrar resultado pra
    uma banca `AGENDADA`; agora é a linha do tempo quem mostra."""
    from apps.bancas import services as bancas_services
    from apps.projetos.models import Submissao

    Submissao.objects.create(
        projeto=tcc_i,
        pdf="submissoes/v1.pdf",
        editavel="submissoes/v1.docx",
        aprovada_pelo_orientador=True,
    )
    membro1 = _professor(10, "Membro Agendada Um")
    membro2 = _professor(11, "Membro Agendada Dois")
    banca = bancas_services.agendar_banca(
        tcc_i,
        data_hora=timezone.now(),
        local="Sala 7",
        membros=[{"professor": membro1}, {"professor": membro2}],
        por=tcc_i.orientador,
    )
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert f"/bancas/{banca.pk}/editar/" in html
    assert f"/bancas/{banca.pk}/cancelar/" in html
    assert f"/bancas/{banca.pk}/resultado/" in html


@pytest.mark.django_db
def test_view_mostra_reabrir_e_cancelar_para_reprovado(client, tcc_i):
    """Migrado de `test_orientacoes_bancas.py` (2026-09-23) — mesmo
    raciocínio do teste de lá: um `Projeto` `REPROVADO` de verdade sempre
    tem uma `Banca` `REALIZADA` por trás, então o teste passa pelo fluxo
    real em vez de só setar `status=REPROVADO` direto."""
    from apps.bancas import services as bancas_services
    from apps.projetos.models import Submissao

    Submissao.objects.create(
        projeto=tcc_i,
        pdf="submissoes/v2.pdf",
        editavel="submissoes/v2.docx",
        aprovada_pelo_orientador=True,
    )
    membro1 = _professor(12, "Membro Reprovado Um")
    membro2 = _professor(13, "Membro Reprovado Dois")
    banca = bancas_services.agendar_banca(
        tcc_i,
        data_hora=timezone.now(),
        local="Sala 8",
        membros=[{"professor": membro1}, {"professor": membro2}],
        por=tcc_i.orientador,
    )
    bancas_services.registrar_resultado(
        banca,
        nota=3.0,
        resultado=Projeto.REPROVADO,
        comentario="Não atendeu aos critérios.",
        por=tcc_i.orientador,
    )
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert f"/orientacoes/{tcc_i.pk}/reabrir/" in html
    assert f"/orientacoes/{tcc_i.pk}/cancelar/" in html


@pytest.mark.django_db
def test_view_nao_mostra_confirmacao_da_correcao_para_tcc_i(client, tcc_i):
    """Pedido explícito do usuário (2026-09-23): "a Confirmação da
    correção em Linha do tempo de um aluno em TCC I não é necessária" —
    o TCC I nunca confirma nada, a ata sai na hora dentro de
    `apps.bancas.services.registrar_resultado`. Migrado/substitui o teste
    antigo `test_view_mostra_aprovar_para_aprovado_com_ressalvas`, que
    testava um estado que não existe mais (TCC I nunca chega a `Aprovado
    com Ressalvas` — só `Aprovado`/`Reprovado`, ver CLAUDE.md, "Ciclo de
    Vida")."""
    tcc_i.status = Projeto.APROVADO
    tcc_i.save(update_fields=["status"])
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    # "Confirmação da correção" continua aparecendo, mas só como TÍTULO do
    # roadmap futuro do TCC II ainda não criado (ver `tcc_ii_passos_futuros`
    # em `views.linha_do_tempo`) — o que este teste prova é a AUSÊNCIA do
    # link de ação, que só a etapa TCC_II de verdade ofereceria.
    assert f"/orientacoes/{tcc_i.pk}/aprovar/" not in html


@pytest.mark.django_db
def test_view_mostra_reenviar_para_ata_devolvida(client, tcc_i):
    """Migrado de `test_orientacoes_atas.py` (2026-09-23)."""
    from apps.bancas.models import Banca
    from apps.documentos import services as documentos_services

    tcc_i.status = Projeto.APROVADO
    tcc_i.save(update_fields=["status"])
    Banca.objects.create(
        projeto=tcc_i,
        data_hora=timezone.now(),
        local="Sala 1",
        status=Banca.REALIZADA,
        nota=8.0,
        resultado=Projeto.APROVADO_COM_RESSALVAS,
    )
    ata = documentos_services.gerar_ata(tcc_i)
    sugrad = Usuario.objects.create_user(
        email="sugrad.linhadotempo@ufsm.br",
        password="x",
        nome_completo="SUGRAD",
        papel=Usuario.SUGRAD,
        cpf=None,
    )
    documentos_services.devolver_ata(ata, por=sugrad, comentario="Falta a assinatura.")

    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert "Falta a assinatura." in html
    assert f"/orientacoes/{ata.pk}/reenviar-sugrad/" in html


@pytest.fixture
def tcc_ii(tcc_i):
    return Projeto.objects.create(
        aluno=tcc_i.aluno,
        orientador=tcc_i.orientador,
        etapa=Projeto.TCC_II,
        status=Projeto.APROVADO_COM_RESSALVAS,
        anterior=tcc_i,
        ano=2026,
        periodo=2,
    )


@pytest.mark.django_db
def test_view_mostra_gerenciar_correcoes_sem_aprovar_quando_tcc_ii_nao_esta_pronto(client, tcc_ii):
    """Migrado de `test_orientacoes_tcc_ii.py` (2026-09-23): TCC II em
    Aprovado com Ressalvas mostra "Gerenciar correções", NUNCA o botão
    "Aprovar" direto — ele falharia nos três gates de
    `services.aprovar_projeto` (checklist, termo, versão revisada), e
    mostrar um botão fadado a dar erro é pior UX que apontar pro passo que
    falta."""
    client.force_login(tcc_ii.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_ii.pk])).content.decode()
    assert f"/bancas/{tcc_ii.pk}/correcoes/" in html
    assert f"/orientacoes/{tcc_ii.pk}/aprovar/" not in html


@pytest.mark.django_db
def test_view_projeto_reaberto_oferece_agendar_banca_nao_reabrir(client, tcc_i):
    """Migrado de `test_reprovacao.py` (2026-09-23) — ACHADO H-1 da
    re-auditoria (2026-09-22): o achado C1 corrigiu a constraint de banco
    pra permitir uma banca NOVA depois de `reabrir_projeto`, mas um ramo
    baseado só em `banca_ativa` truthy (sem comparar `projeto.status`)
    continuava mostrando o card do projeto REABERTO (`EM_ANDAMENTO`) como
    se ele ainda estivesse `APROVADO_COM_RESSALVAS`/`REPROVADO` —
    `projeto.banca_ativa` aponta pra banca REALIZADA antiga (histórico) até
    uma banca nova ser agendada. Reproduzido (e corrigido do mesmo jeito)
    na primeira versão desta tela — ver o comentário em
    `_linha_do_tempo_etapas.html`. Prova por mutação: trocar a comparação
    de `projeto.status` por só `projeto.banca_ativa` de novo faz este
    teste reprovar (o botão errado apareceria)."""
    from apps.bancas import services as bancas_services
    from apps.projetos.models import Submissao

    Submissao.objects.create(
        projeto=tcc_i,
        pdf="submissoes/reaberto.pdf",
        editavel="submissoes/reaberto.docx",
        aprovada_pelo_orientador=True,
    )
    membro1 = _professor(14, "Membro Reaberto Um")
    membro2 = _professor(15, "Membro Reaberto Dois")
    banca = bancas_services.agendar_banca(
        tcc_i,
        data_hora=timezone.now(),
        local="Sala 1",
        membros=[{"professor": membro1}, {"professor": membro2}],
        por=tcc_i.orientador,
    )
    bancas_services.registrar_resultado(
        banca,
        nota=4.0,
        resultado=Projeto.REPROVADO,
        comentario="Não convenceu.",
        por=tcc_i.orientador,
    )
    services.reabrir_projeto(tcc_i, por=tcc_i.orientador)

    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()

    assert "Agendar banca" in html
    assert "Reabrir projeto" not in html
    assert "Cancelar definitivamente" not in html


@pytest.mark.django_db
def test_view_mostra_aprovar_quando_tcc_ii_esta_pronto(client, tcc_ii):
    """Mesmo padrão de `test_tcc_ii.py::projeto_tcc_ii_com_ressalvas`: a
    `Banca` `REALIZADA` é criada direto (não via `agendar_banca`, que
    exige `EM_ANDAMENTO` — `tcc_ii` já nasce `APROVADO_COM_RESSALVAS`),
    com `data_hora` no passado pra a submissão revisada (criada DEPOIS)
    ficar claramente depois dela."""
    from datetime import timedelta

    from apps.bancas import services as bancas_services
    from apps.bancas.models import Banca
    from apps.projetos.models import Submissao

    Banca.objects.create(
        projeto=tcc_ii,
        data_hora=timezone.now() - timedelta(hours=1),
        local="Sala Pronto",
        status=Banca.REALIZADA,
        nota=8.0,
        resultado=Projeto.APROVADO_COM_RESSALVAS,
    )
    item = bancas_services.criar_item_correcao(tcc_ii, descricao="Ajustar.", por=tcc_ii.orientador)
    bancas_services.concluir_item_correcao(item, por=tcc_ii.orientador)
    services.assinar_termo_publicacao(tcc_ii, por=tcc_ii.aluno)
    Submissao.objects.create(
        projeto=tcc_ii, pdf="submissoes/revisada.pdf", editavel="submissoes/revisada.docx"
    )

    client.force_login(tcc_ii.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_ii.pk])).content.decode()
    assert f"/orientacoes/{tcc_ii.pk}/aprovar/" in html


@pytest.mark.django_db
def test_view_mostra_aprovar_quando_tcc_ii_aprovado_direto_e_so_falta_o_termo(client, tcc_ii):
    """Pedido explícito do usuário (2026-09-23): um TCC II aprovado DIRETO
    na banca (sem ressalvas) não espera checklist nem versão revisada —
    só o termo de aceite de publicação (sempre obrigatório) e a nota/
    parecer finais."""
    from apps.bancas.models import Banca

    tcc_ii.status = Projeto.APROVADO
    tcc_ii.save(update_fields=["status"])
    Banca.objects.create(
        projeto=tcc_ii,
        data_hora=timezone.now(),
        local="Sala Direto",
        status=Banca.REALIZADA,
        nota=9.0,
        resultado=Projeto.APROVADO,
    )

    client.force_login(tcc_ii.orientador)
    html_antes = client.get(reverse("projetos:linha_do_tempo", args=[tcc_ii.pk])).content.decode()
    assert f"/orientacoes/{tcc_ii.pk}/aprovar/" not in html_antes
    assert "Aguardando o termo de aceite de publicação" in html_antes
    assert "Aguardando checklist, termo e versão revisada" not in html_antes

    services.assinar_termo_publicacao(tcc_ii, por=tcc_ii.aluno)
    html_depois = client.get(reverse("projetos:linha_do_tempo", args=[tcc_ii.pk])).content.decode()
    assert f"/orientacoes/{tcc_ii.pk}/aprovar/" in html_depois


@pytest.mark.django_db
def test_ajuda_do_titulo_trata_como_orientador_quem_orienta_so_o_tcc_i(client, tcc_i):
    """TCC I e TCC II com orientadores diferentes (`trocar_orientador`): o "?"
    do título da Linha do tempo cobre as duas etapas, então o orientador do
    TCC I também vê o texto de orientador (achado da revisão de código)."""
    tcc_i.status = Projeto.CONCLUIDO
    tcc_i.save(update_fields=["status"])
    outro = _professor(3, "Outro Orientador")
    Projeto.objects.create(
        aluno=tcc_i.aluno,
        orientador=outro.usuario,
        etapa=Projeto.TCC_II,
        status=Projeto.EM_ANDAMENTO,
        anterior=tcc_i,
        ano=2026,
        periodo=2,
    )
    client.force_login(tcc_i.orientador)
    html = client.get(reverse("projetos:linha_do_tempo", args=[tcc_i.pk])).content.decode()
    assert "Aja no passo destacado" in html
