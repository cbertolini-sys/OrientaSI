from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db.models import Count, Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.comum.semestre import semestre_vigente
from apps.projetos import permissions, services
from apps.projetos.forms import (
    FormularioCandidatura,
    FormularioConcederLimite,
    FormularioConfirmacaoCorrecao,
    FormularioConfirmarTemaTccII,
    FormularioCriarOrientacaoManual,
    FormularioFiltroMural,
    FormularioPedirAjuste,
    FormularioRecusaOpcao,
    FormularioSubmissao,
    FormularioTema,
    FormularioTrocarOrientador,
)
from apps.projetos.models import Candidatura, LimiteOrientacao, OpcaoCandidatura, Projeto, Tema


@login_required
def mural(request):
    """Mural de temas (T7): o aluno navega os temas `ativo` de todos os
    professores antes de se candidatar (candidatura em si é a T8).

    Autenticada mas SEM portão de papel — ao contrário de `meus_temas`
    (exclusiva de quem tem `PerfilProfessor`), qualquer usuário logado pode
    abrir esta tela: um professor navegando o mural para ver a oferta dos
    colegas não é um cenário que o spec proíba, e não há nenhuma ação nesta
    tela (só listagem) que dependa do papel de quem olha.

    O filtro de área é lido do próprio `request.GET` — `request.GET or None`
    devolve `None` para um `QueryDict` vazio (usuário ainda não filtrou
    nada), o que deixa o formulário DESLIGADO (sem erros, sem
    `aria-invalid`) na primeira visita, em vez de "vinculado e válido com
    tudo em branco".
    """
    formulario = FormularioFiltroMural(request.GET or None)
    area = formulario.cleaned_data["area"] if formulario.is_valid() else None
    # Filtro continua de UMA área por vez (FormularioFiltroMural.area é
    # ModelChoiceField, não múltiplo escolha): `temas_do_mural` aceita esse
    # único valor e casa contra `Tema.areas` (M2M) — mostra qualquer tema
    # que INCLUA a área escolhida entre as suas, mesmo que tenha outras.
    temas = services.temas_do_mural(area=area)
    return render(request, "projetos/mural.html", {"formulario": formulario, "temas": temas})


@login_required
def meus_temas(request):
    """Painel do professor para cadastrar os temas que oferece (T6). O mural
    público que os alunos veem (Tarefa 7) só lista os temas `ativo` deste
    professor.

    A permissão é conferida ANTES de acessar `request.user.perfil_professor`
    (achado herdado de `apps/contas/views.py::perfil`, Fase 1): o papel
    PROFESSOR é o padrão de `create_user`/`create_superuser`, mas nada cria
    `PerfilProfessor` automaticamente, e acessar o perfil sem essa checagem
    levantaria `RelatedObjectDoesNotExist` (500) para quem tem o papel mas
    não o perfil.
    """
    permissions.garante(
        permissions.pode_criar_tema(request.user), "Somente professores cadastram temas."
    )
    professor = request.user.perfil_professor

    if request.method == "POST":
        formulario = FormularioTema(request.POST, professor=professor)
        if formulario.is_valid():
            try:
                services.criar_tema(
                    professor=professor,
                    areas=formulario.cleaned_data["areas"],
                    titulo=formulario.cleaned_data["titulo"],
                    descricao=formulario.cleaned_data["descricao"],
                    por=request.user,
                )
            except ValidationError as erro:
                # Não alcançável por ESTA tela hoje: `FormularioTema.areas` já
                # restringe o grupo de checkboxes às áreas do professor
                # (`professor.areas.all()`), então uma área fora dessa lista
                # é recusada antes, em `ModelMultipleChoiceField.clean`, com a
                # mensagem genérica do Django — nunca chega aqui (verificado
                # rodando o teste, não só lendo o código; ver preocupação nº3
                # do relatório da T6). Este `except` continua sendo a única
                # reação correta se o queryset do widget for afrouxado depois
                # (ex.: um bug que volte a `Area.objects.all()`), então fica.
                formulario.add_error("areas", erro.messages[0])
            else:
                messages.success(request, "Tema cadastrado.")
                return redirect("projetos:meus_temas")
    else:
        formulario = FormularioTema(professor=professor)

    # `num_opcoes`/`num_projetos`: contagem de quem já cita este tema
    # (`OpcaoCandidatura`/`Projeto`), pra template decidir se mostra o botão
    # "Excluir" — pedido explícito do usuário ("um botão para deletar
    # temas, só habilitado se o tema não está associado a nenhuma
    # pessoa"). `distinct=True` nos DOIS `Count`: contar duas relações
    # reversas diferentes na MESMA query faz um "fan-out" (join cruzado
    # entre elas), inflando as contagens sem `distinct` — armadilha
    # conhecida do Django com `annotate` múltiplo.
    temas = professor.temas.prefetch_related("areas").annotate(
        num_opcoes=Count("opcoes", distinct=True),
        num_projetos=Count("projetos", distinct=True),
    )
    return render(
        request,
        "projetos/meus_temas.html",
        {"formulario": formulario, "temas": temas},
    )


@login_required
@require_POST
def desativar_tema(request, tema_id):
    """Desativa um tema do professor autenticado.

    Portão de PAPEL primeiro (`pode_criar_tema`, sem tocar
    `perfil_professor` antes dele — mesma cautela de `meus_temas` para não
    repetir o 500 de professor sem perfil), depois um lookup JÁ ESCOPADO ao
    professor autenticado (`professor=request.user.perfil_professor`): tema
    alheio e tema inexistente respondem os DOIS com 404, uniformemente
    (rodada de correção 2 da T6).

    A versão anterior buscava o tema por pk primeiro (sem escopo) e só então
    checava posse via `services.desativar_tema` — que levanta
    `PermissionDenied`/403 para tema alheio e 404 para pk inexistente. Essa
    diferença é um ORÁCULO: com pk sequencial, dá para descobrir que uma
    linha existe (403) sem descobrir de quem é ou qual o título, tentando
    ids em sequência (medido pelo revisor: tema ativo alheio → 403, tema
    inativo alheio → 403, id inexistente → 404). Como o mural da Tarefa 7
    só lista temas ATIVOS, o que esse oráculo entregava a mais era
    exatamente a contagem dos temas DESATIVADOS de outros professores —
    pouco, sem PII, mas mensurável, o que basta para não ser "nada".

    `services.desativar_tema` continua com sua própria checagem de posse
    (`permissions.pode_desativar_tema`) — redundante quando chamada por
    AQUI, porque o `get_object_or_404` já garante posse antes de chegar lá,
    mas é o que protege qualquer outro chamador do serviço que não escope o
    lookup do mesmo jeito."""
    permissions.garante(
        permissions.pode_criar_tema(request.user), "Somente professores cadastram temas."
    )
    tema = get_object_or_404(Tema, pk=tema_id, professor=request.user.perfil_professor)
    services.desativar_tema(tema, por=request.user)
    messages.success(request, "Tema desativado.")
    return redirect("projetos:meus_temas")


@login_required
@require_POST
def reativar_tema(request, tema_id):
    """Reativa um tema do professor autenticado — espelha `desativar_tema`
    acima, mesma ordem (portão de papel, depois lookup escopado ao
    professor autenticado, tema alheio e inexistente indistinguíveis, os
    dois 404)."""
    permissions.garante(
        permissions.pode_criar_tema(request.user), "Somente professores cadastram temas."
    )
    tema = get_object_or_404(Tema, pk=tema_id, professor=request.user.perfil_professor)
    services.reativar_tema(tema, por=request.user)
    messages.success(request, "Tema reativado.")
    return redirect("projetos:meus_temas")


@login_required
@require_POST
def deletar_tema(request, tema_id):
    """Exclui definitivamente um tema do professor autenticado — mesma
    ordem de `desativar_tema`/`reativar_tema`. `services.deletar_tema`
    recusa (com `ValidationError`, convertida aqui numa mensagem de erro em
    vez de deixar propagar) um tema que já tenha candidatura ou orientação
    associada; a tela (`templates/projetos/meus_temas.html`) já esconde o
    botão nesse caso, mas a recusa do serviço é a garantia de verdade — o
    botão escondido é só uma conveniência de interface."""
    permissions.garante(
        permissions.pode_criar_tema(request.user), "Somente professores cadastram temas."
    )
    tema = get_object_or_404(Tema, pk=tema_id, professor=request.user.perfil_professor)
    try:
        services.deletar_tema(tema, por=request.user)
    except ValidationError as erro:
        messages.error(request, erro.messages[0])
    else:
        messages.success(request, "Tema excluído.")
    return redirect("projetos:meus_temas")


@login_required
def editar_tema(request, tema_id):
    """Edita um tema do professor autenticado (acréscimo de escopo da
    rodada de correção 1 da T6: o spec exige edição em §2 e §6, e nenhuma
    tarefa do plano original a implementava).

    Mesma ordem de `desativar_tema` (rodada de correção 2 da T6): portão de
    papel (`pode_criar_tema`) antes de tocar `perfil_professor`, depois um
    lookup já escopado ao professor autenticado — tema alheio e tema
    inexistente respondem os DOIS com 404, sem o oráculo que a versão
    anterior (buscar por pk cru, checar posse com `permissions.pode_editar_tema`
    depois) deixava passar: 403 para tema alheio existente, 404 para pk
    inexistente, distinguíveis por tentativa.

    Reaproveita o mesmo formulário (`FormularioTema`) do cadastro, com
    `initial=` para pré-preencher os valores atuais — não duplica o
    formulário.
    """
    permissions.garante(
        permissions.pode_criar_tema(request.user), "Somente professores cadastram temas."
    )
    tema = get_object_or_404(Tema, pk=tema_id, professor=request.user.perfil_professor)
    professor = tema.professor

    if request.method == "POST":
        formulario = FormularioTema(request.POST, professor=professor)
        if formulario.is_valid():
            try:
                services.editar_tema(
                    tema,
                    areas=formulario.cleaned_data["areas"],
                    titulo=formulario.cleaned_data["titulo"],
                    descricao=formulario.cleaned_data["descricao"],
                    por=request.user,
                )
            except ValidationError as erro:
                # Mesma ressalva de `meus_temas`: não alcançável por esta
                # tela hoje, porque `FormularioTema.areas` já restringe o
                # grupo de checkboxes às áreas do professor — fica como a
                # reação correta se essa restrição for afrouxada depois.
                formulario.add_error("areas", erro.messages[0])
            else:
                messages.success(request, "Tema atualizado.")
                return redirect("projetos:meus_temas")
    else:
        formulario = FormularioTema(
            initial={
                "titulo": tema.titulo,
                "descricao": tema.descricao,
                "areas": tema.areas.all(),
            },
            professor=professor,
        )

    return render(request, "projetos/editar_tema.html", {"formulario": formulario, "tema": tema})


@login_required
def orientacoes(request):
    """Fila do professor: manifestações de interesse pendentes de resposta,
    e os orientandos que ele já tem no semestre vigente (T9, spec §6 —
    "/orientacoes/ | professor | fila de manifestações **e orientandos
    atuais**").

    A segunda metade (orientandos atuais) foi acrescentada na rodada de
    correção 1: nenhuma das treze tarefas do plano original a implementava
    — defeito do plano, fechado aqui em vez de numa tarefa futura, pelo
    mesmo motivo citado em `tarefa-9-fix-1-brief.md:62-63` para a edição de
    tema na T6: é a mesma tela, os mesmos arquivos, e reabri-la depois custa
    resubmetê-la às cinco suítes de acessibilidade de novo. Sem ela,
    a tela mentia por omissão logo depois de um aceite: a manifestação
    aceita some da fila, e "Nenhuma manifestação aguardando sua resposta no
    momento" ficava como se fosse a única informação da página — um
    professor com três orientandos e zero pendências via uma tela que,
    pelo título, parecia dizer que ele não tem nada.

    Portão de PAPEL antes de tocar `perfil_professor` — mesma cautela de
    `meus_temas`, acima, para não repetir o 500 de professor sem perfil
    (Fase 1, `apps/contas/views.py::perfil`). Reusa `pode_criar_tema` como
    portão de papel: apesar do nome, ela responde exatamente "`usuario` é um
    professor com perfil?" (ver a docstring dela em `permissions.py`), a
    mesma pergunta que esta tela precisa fazer antes de listar a fila —
    `pode_responder_opcao` é checagem de POSSE de uma opção específica, não
    serve como portão de entrada da tela.

    As duas consultas moram em `services.py`
    (`manifestacoes_pendentes`/`orientandos_atuais`, Menor 8 da rodada de
    correção 1) — simétrico com `mural` (T7), que já usa
    `services.temas_do_mural` em vez de montar o queryset aqui.

    Um `FormularioRecusaOpcao` por opção pendente, cada um com `auto_id`
    próprio (`FormularioRecusaOpcao`, em `forms.py`): sem isso, o `id` do
    campo "justificativa" se repetiria a cada `<li>` da lista, e o
    `<label for=...>` do parcial `contas/_campo.html` apontaria para mais de
    um controle.

    `formulario_orientacao` (acréscimo posterior, pedido explícito do
    usuário — "mesmo padrão... lista à esquerda, adicionar à direita"):
    instancia vazio aqui só pra desenhar o formulário embutido na coluna da
    direita do template; o POST de verdade continua batendo em
    `criar_orientacao_manual_view` (`action="{% url
    'projetos:criar_orientacao_manual' %}"`), que já existe e já redireciona
    de volta pra cá no sucesso — nenhuma lógica nova de submissão aqui,
    só o GET que monta a tela.
    """
    permissions.garante(
        permissions.pode_criar_tema(request.user),
        "Somente professores acessam a fila de orientações.",
    )
    professor = request.user.perfil_professor
    itens = [
        {
            "opcao": opcao,
            "formulario_recusa": FormularioRecusaOpcao(auto_id=f"id_recusa_{opcao.pk}_%s"),
        }
        for opcao in services.manifestacoes_pendentes(professor)
    ]
    orientandos = list(services.orientandos_atuais(professor))
    return render(
        request,
        "projetos/orientacoes.html",
        {
            "itens": itens,
            "orientandos": orientandos,
            "formulario_orientacao": FormularioCriarOrientacaoManual(professor=professor),
        },
    )


@login_required
def orientacoes_finalizadas(request):
    """Orientações `CONCLUÍDO` do professor autenticado — card de
    quantidade + lista (aluno, ano/período em que finalizou, tema), pedido
    explícito do usuário (2026-09-23). Complemento de `orientacoes`
    (`/orientacoes/`), que exclui justamente os projetos terminais.

    "Ano/período em que finalizou" não é `Projeto.ano`/`Projeto.periodo`
    (o semestre em que o projeto NASCEU, congelado na criação — spec
    §3.4): é derivado de `RevisaoSUGRAD.decidida_em`, o timestamp real de
    quando a SUGRAD aprovou a ata e o projeto virou `CONCLUIDO`
    (`apps.documentos.services.aprovar_ata`), passado por
    `semestre_vigente()` pra reaproveitar a MESMA lógica de corte de
    semestre do resto do sistema, em vez de reinventar a conta."""
    permissions.garante(
        permissions.pode_criar_tema(request.user),
        "Somente professores acessam orientações finalizadas.",
    )
    professor = request.user.perfil_professor
    projetos = list(services.orientacoes_finalizadas(professor))
    for projeto in projetos:
        atas = list(projeto.atas.all())
        revisao = atas[0].revisao if atas and hasattr(atas[0], "revisao") else None
        if revisao and revisao.decidida_em:
            ano, periodo = semestre_vigente(timezone.localtime(revisao.decidida_em).date())
            projeto.ano_finalizado = ano
            projeto.periodo_finalizado = periodo
        else:
            projeto.ano_finalizado = None
            projeto.periodo_finalizado = None
    return render(
        request,
        "projetos/orientacoes_finalizadas.html",
        {"projetos": projetos, "quantidade": len(projetos)},
    )


@login_required
@require_POST
def aceitar_opcao_view(request, opcao_id):
    """Aceita uma manifestação da fila do professor autenticado (T9).

    Portão de papel primeiro, depois lookup JÁ ESCOPADO ao professor
    autenticado (`get_object_or_404(OpcaoCandidatura, pk=..., professor=...)`)
    — mesmo padrão de `desativar_tema`/`editar_tema`, acima: manifestação
    alheia e manifestação inexistente respondem os DOIS com 404, sem abrir
    um oráculo de existência sobre a fila de outros professores.
    `services.aceitar_opcao` mantém sua própria checagem de posse
    (`permissions.pode_responder_opcao`) — redundante aqui, mas protege
    qualquer outro chamador que não escope o lookup do mesmo jeito.
    """
    permissions.garante(
        permissions.pode_criar_tema(request.user),
        "Somente professores acessam a fila de orientações.",
    )
    opcao = get_object_or_404(
        OpcaoCandidatura, pk=opcao_id, professor=request.user.perfil_professor
    )
    try:
        services.aceitar_opcao(opcao, por=request.user)
    except ValidationError as erro:
        messages.error(request, erro.messages[0])
    else:
        messages.success(request, "Manifestação aceita. O projeto de orientação foi criado.")
    return redirect("projetos:orientacoes")


@login_required
@require_POST
def recusar_opcao_view(request, opcao_id):
    """Recusa uma manifestação da fila do professor autenticado, com
    justificativa obrigatória (T9). Mesmo padrão de posse via lookup
    escopado de `aceitar_opcao_view`, acima.

    Um formulário inválido (justificativa em branco) não impede que a lista
    inteira seja perdida: a resposta é sempre um redirect para
    `projetos:orientacoes` (padrão redirect-after-POST já usado por
    `desativar_tema`), com o erro relatado via `messages` — não há estado de
    formulário parcial para preservar entre POST e a nova renderização,
    porque a página lista várias manifestações, não uma edição de registro
    único.
    """
    permissions.garante(
        permissions.pode_criar_tema(request.user),
        "Somente professores acessam a fila de orientações.",
    )
    opcao = get_object_or_404(
        OpcaoCandidatura, pk=opcao_id, professor=request.user.perfil_professor
    )
    formulario = FormularioRecusaOpcao(request.POST)
    if not formulario.is_valid():
        messages.error(request, "Informe uma justificativa para recusar.")
        return redirect("projetos:orientacoes")

    try:
        services.recusar_opcao(
            opcao, por=request.user, justificativa=formulario.cleaned_data["justificativa"]
        )
    except ValidationError as erro:
        messages.error(request, erro.messages[0])
    else:
        messages.success(request, "Manifestação recusada. O aluno foi avisado.")
    return redirect("projetos:orientacoes")


@login_required
def candidatura(request):
    """Tela do aluno para montar, acompanhar e cancelar sua candidatura de
    orientação (T11, spec §6: "/candidatura/ | aluno | montar, acompanhar e
    cancelar").

    Portão de PAPEL antes de tocar `perfil_aluno` — mesma cautela de
    `meus_temas`/`orientacoes`, acima, para não repetir o 500 de usuário com
    papel mas sem perfil correspondente (Fase 1, `apps/contas/views.py::perfil`).

    TRÊS TELAS NA MESMA ROTA (a terceira acrescentada na rodada de correção 1
    da T11 — achado real da revisão, não hipotético: ver a docstring de
    `services.criar_projeto_sob_limite`, `apps/projetos/services.py`, para o
    caminho completo do defeito que ela fecha). Nesta ordem de prioridade:

    1. Aluno já tem `Projeto` ATIVO (`EM_ANDAMENTO`, ou qualquer status que
       não esteja em `Projeto.STATUS_TERMINAIS`) em TCC_I: mostra a ORIENTAÇÃO
       VIGENTE (orientador, tema se houver) — nunca o formulário de montar.
       Checado ANTES da `Candidatura` `EM_CURSO` (item 2), de propósito: as
       duas checagens não são mutuamente exclusivas por construção — o
       defeito que esta rodada fecha é justamente um aluno que tinha as duas
       ao mesmo tempo (uma candidatura antiga, aceita, que virou este
       `Projeto`, e uma segunda candidatura, separada, ainda `EM_CURSO` sem
       que nada a tivesse impedido de existir). `registrar_candidatura`
       (T8) ganhou uma checagem amigável que fecha esse caminho para
       candidaturas NOVAS, mas não apaga uma `Candidatura` `EM_CURSO` que já
       existisse de antes da correção — priorizar o `Projeto` aqui garante
       que a tela nunca minta sobre o fato mais importante (o aluno já tem
       orientador), mesmo com dado desse jeito.
    2. Sem `Projeto` ativo, mas com `Candidatura` `EM_CURSO` (nunca mais de
       uma ao mesmo tempo — `Candidatura.Meta.constraints`,
       `apps/projetos/models.py`): mostra o ACOMPANHAMENTO (as até três
       opções, qual delas a cascata está processando agora — `opcao_atual`
       — e a justificativa de qualquer recusa já recebida) e o formulário de
       CANCELAR.
    3. Nem um nem outro (aluno nunca se candidatou, ou a candidatura anterior
       já terminou sem virar `Projeto` — `ESGOTADA`/`CANCELADA`): mostra o
       formulário de MONTAR uma candidatura nova.

    Os três verbos do spec ("montar, acompanhar e cancelar") descrevem os
    itens 3 e 2 — o item 1 não é lacuna do spec, é o mesmo `Importante` que
    esta rodada de correção fecha: mostrar "Escolha até três temas..." a
    quem já tem orientador seria a própria tela reabrindo o caminho que a
    revisão reproduziu.

    ESCOPO da escolha (ver a docstring de `FormularioCandidatura`,
    `apps/projetos/forms.py`): só `Tema`, nunca "professor sem tema
    específico" — decisão do controlador desta tarefa. `professor` é
    derivado de `tema.professor` ao montar `opcoes` para
    `services.registrar_candidatura` (T8); o caminho `tema=None` do serviço
    continua existindo, só não é alcançável por este formulário.
    """
    permissions.garante(
        permissions.pode_montar_candidatura(request.user),
        "Somente alunos montam candidatura de orientação.",
    )
    aluno = request.user.perfil_aluno

    projeto_atual = services.projeto_ativo_do_aluno(request.user, Projeto.TCC_I)
    if projeto_atual is not None:
        return render(request, "projetos/candidatura.html", {"projeto_atual": projeto_atual})

    candidatura_atual = (
        aluno.candidaturas.filter(status=Candidatura.EM_CURSO)
        .prefetch_related(
            Prefetch(
                "opcoes",
                queryset=OpcaoCandidatura.objects.select_related("professor__usuario", "tema"),
            )
        )
        .first()
    )

    if candidatura_atual is not None:
        return render(
            request, "projetos/candidatura.html", {"candidatura_atual": candidatura_atual}
        )

    if request.method == "POST":
        formulario = FormularioCandidatura(request.POST)
        if formulario.is_valid():
            opcoes = [
                (tema.professor, tema)
                for tema in (
                    formulario.cleaned_data["opcao_1"],
                    formulario.cleaned_data.get("opcao_2"),
                    formulario.cleaned_data.get("opcao_3"),
                )
                if tema is not None
            ]
            try:
                services.registrar_candidatura(aluno, opcoes)
            except ValidationError as erro:
                formulario.add_error(None, erro.messages[0])
            else:
                messages.success(request, "Candidatura registrada.")
                return redirect("projetos:candidatura")
    else:
        formulario = FormularioCandidatura()

    return render(
        request,
        "projetos/candidatura.html",
        {"formulario": formulario, "candidatura_atual": None},
    )


@login_required
@require_POST
def cancelar_candidatura_view(request, candidatura_id):
    """Cancela a candidatura em curso do aluno autenticado (T11).

    Portão de papel primeiro, depois lookup JÁ ESCOPADO ao aluno autenticado
    (`get_object_or_404(Candidatura, pk=..., aluno=...)`) — mesmo padrão de
    `desativar_tema`/`aceitar_opcao_view`, acima: candidatura alheia e
    candidatura inexistente respondem os DOIS com 404, sem abrir um oráculo
    de existência sobre candidaturas de outros alunos.
    `services.cancelar_candidatura` mantém sua própria checagem de posse
    (`por == candidatura.aluno.usuario`) — redundante aqui, mas protege
    qualquer outro chamador que não escope o lookup do mesmo jeito.
    """
    permissions.garante(
        permissions.pode_montar_candidatura(request.user),
        "Somente alunos montam candidatura de orientação.",
    )
    candidatura_obj = get_object_or_404(
        Candidatura, pk=candidatura_id, aluno=request.user.perfil_aluno
    )
    try:
        services.cancelar_candidatura(candidatura_obj, por=request.user)
    except ValidationError as erro:
        messages.error(request, erro.messages[0])
    else:
        messages.success(request, "Candidatura cancelada.")
    return redirect("projetos:candidatura")


@login_required
def meu_tcc(request):
    """Tela do aluno para enviar/reenviar a submissão do TCC I (Bloco C,
    spec §6).

    Portão de PAPEL antes de tocar `perfil_aluno` — reaproveita
    `pode_montar_candidatura` (T11, Bloco B): apesar do nome, ela responde
    exatamente "`usuario` é um aluno com perfil?", a mesma pergunta que esta
    tela precisa fazer antes de qualquer coisa (mesma cautela de
    `candidatura`/`orientacoes`, acima, contra o 500 de usuário com papel
    mas sem perfil — Fase 1, `apps/contas/views.py::perfil`).

    Sem `Projeto` ativo: estado vazio, sem formulário — não há para onde
    enviar. Com `Projeto` ativo: formulário de envio/reenvio
    (`FormularioSubmissao`), pré-carregando a `Submissao` atual se houver
    (`hasattr(projeto, "submissao")` — acesso reverso de `OneToOneField` que
    levanta `RelatedObjectDoesNotExist`, subclasse de `ObjectDoesNotExist`,
    para quem ainda não enviou nada; usar `hasattr` aqui, do lado do Python,
    em vez de depender do `silent_variable_failure` do template, porque o
    valor é usado em lógica de view, não só de exibição).
    """
    permissions.garante(
        permissions.pode_montar_candidatura(request.user),
        "Somente alunos acessam esta tela.",
    )
    projeto = services.projeto_ativo_do_aluno(
        request.user, Projeto.TCC_II
    ) or services.projeto_ativo_do_aluno(request.user, Projeto.TCC_I)
    if projeto is None:
        return render(request, "projetos/meu_tcc.html", {"projeto": None})

    submissao_atual = projeto.submissao if hasattr(projeto, "submissao") else None

    itens_correcao_pendentes = []
    pode_assinar = False
    ja_assinou = False
    if projeto.etapa == Projeto.TCC_II:
        itens_correcao_pendentes = projeto.itens_correcao.filter(concluido=False)
        ja_assinou = hasattr(projeto, "termo_publicacao")
        # `APROVADO` entrou ao lado de `APROVADO_COM_RESSALVAS` (acréscimo
        # posterior, pedido explícito do usuário, 2026-09-23): o termo
        # continua obrigatório mesmo quando a banca aprovou direto, sem
        # ressalva nenhuma (ver `services.assinar_termo_publicacao`).
        pode_assinar = (
            projeto.status in (Projeto.APROVADO_COM_RESSALVAS, Projeto.APROVADO) and not ja_assinou
        )

    if request.method == "POST" and request.POST.get("acao") == "assinar_termo":
        # `try/except` (achado H6/H7 da auditoria, 2026-09-22): a checagem
        # de etapa/status/duplicidade agora mora no serviço (ver
        # `services.assinar_termo_publicacao`) — um reenvio do formulário,
        # ou um POST fora da janela certa, levanta `ValidationError` em vez
        # de deixar o `IntegrityError` do `OneToOneField` subir cru.
        try:
            services.assinar_termo_publicacao(projeto, por=request.user)
        except ValidationError as erro:
            messages.error(request, erro.messages[0])
        else:
            messages.success(request, "Termo de publicação assinado.")
        return redirect("projetos:meu_tcc")

    if request.method == "POST":
        formulario = FormularioSubmissao(request.POST, request.FILES)
        if formulario.is_valid():
            try:
                services.enviar_submissao(
                    projeto,
                    por=request.user,
                    pdf=formulario.cleaned_data["pdf"],
                    editavel=formulario.cleaned_data["editavel"],
                    link_editavel=formulario.cleaned_data["link_editavel"],
                )
            except ValidationError as erro:
                formulario.add_error(None, erro.messages[0])
            else:
                messages.success(request, "Submissão enviada com sucesso.")
                return redirect("projetos:meu_tcc")
    else:
        formulario = FormularioSubmissao()

    return render(
        request,
        "projetos/meu_tcc.html",
        {
            "projeto": projeto,
            "formulario": formulario,
            "submissao_atual": submissao_atual,
            "itens_correcao_pendentes": itens_correcao_pendentes,
            "pode_assinar": pode_assinar,
            "ja_assinou": ja_assinou,
        },
    )


@login_required
def painel_orientacoes(request):
    """Painel da coordenação para trocar orientador e ajustar limites de
    vaga (T12, spec §6: "/painel/orientacoes/ | coordenação | visão geral,
    troca de orientador, limites").

    Portão de PAPEL via `pode_ajustar_orientacao` — checagem direta de
    `is_coordenador`, um campo booleano de `Usuario`, não um perfil
    separado: ao contrário de `meus_temas`/`orientacoes`/`candidatura`
    (acima), não há `RelatedObjectDoesNotExist` a evitar aqui.

    A tela combina DUAS ações independentes (spec §6): trocar orientador
    (um `FormularioTrocarOrientador` POR projeto listado, cada POST
    endereçado à sua própria rota — `trocar_orientador_view`, abaixo) e
    conceder limite (um único `FormularioConcederLimite`, tratado aqui
    mesmo, no mesmo padrão de `apps/contas/views.py::painel`, que trata o
    formulário de convite na própria rota do painel e delega
    promover/revogar a rotas à parte).
    """
    permissions.garante(
        permissions.pode_ajustar_orientacao(request.user),
        "Esta área é exclusiva da coordenação.",
    )

    if request.method == "POST":
        formulario_limite = FormularioConcederLimite(request.POST)
        if formulario_limite.is_valid():
            try:
                services.conceder_limite(
                    professor=formulario_limite.cleaned_data["professor"],
                    etapa=formulario_limite.cleaned_data["etapa"],
                    limite=formulario_limite.cleaned_data["limite"],
                    justificativa=formulario_limite.cleaned_data["justificativa"],
                    por=request.user,
                )
            except ValidationError as erro:
                formulario_limite.add_error(None, erro.messages[0])
            else:
                messages.success(request, "Limite concedido.")
                return redirect("projetos:painel_orientacoes")
    else:
        formulario_limite = FormularioConcederLimite()

    projetos = Projeto.objects.select_related("aluno", "orientador", "tema").order_by(
        "orientador__nome_completo", "aluno__nome_completo"
    )
    itens_projeto = [
        {
            "projeto": projeto,
            "formulario_troca": FormularioTrocarOrientador(
                projeto=projeto, auto_id=f"id_troca_{projeto.pk}_%s"
            ),
        }
        for projeto in projetos
    ]
    limites = LimiteOrientacao.objects.select_related(
        "professor__usuario", "autorizado_por"
    ).order_by("-criado_em")

    return render(
        request,
        "projetos/painel_orientacoes.html",
        {
            "itens_projeto": itens_projeto,
            "limites": limites,
            "formulario_limite": formulario_limite,
            "limite_padrao": services.LIMITE_PADRAO_VAGAS,
        },
    )


@login_required
@require_POST
def trocar_orientador_view(request, projeto_id):
    """Troca o orientador do projeto indicado pelo formulário do painel da
    coordenação (T12).

    Portão de papel ANTES do lookup do projeto — mesmo motivo de
    `apps/contas/views.py::promover`/`revogar`: checar quem pede antes de
    buscar o alvo evita que a ordem das respostas (403 vs. 404) revele a
    existência de um projeto a quem não tem acesso a esta tela. Sem escopo
    no lookup (ao contrário de `desativar_tema`/`aceitar_opcao_view`,
    acima): a coordenação tem "visão geral" (spec §6) sobre TODO projeto,
    não só os de um professor ou aluno específico.
    """
    permissions.garante(
        permissions.pode_ajustar_orientacao(request.user),
        "Esta área é exclusiva da coordenação.",
    )
    projeto = get_object_or_404(Projeto, pk=projeto_id)
    formulario = FormularioTrocarOrientador(request.POST, projeto=projeto)
    if not formulario.is_valid():
        messages.error(request, "Selecione um novo orientador válido.")
        return redirect("projetos:painel_orientacoes")

    try:
        services.trocar_orientador(
            projeto, formulario.cleaned_data["novo_orientador"], por=request.user
        )
    except ValidationError as erro:
        messages.error(request, erro.messages[0])
    else:
        messages.success(request, "Orientador do projeto atualizado.")
    return redirect("projetos:painel_orientacoes")


@login_required
@require_POST
def revogar_limite_view(request, limite_id):
    """Revoga um limite elevado de vagas (T12). Mesmo padrão de portão de
    papel antes do lookup, sem escopo (visão geral da coordenação), de
    `trocar_orientador_view`, acima."""
    permissions.garante(
        permissions.pode_conceder_limite(request.user),
        "Esta área é exclusiva da coordenação.",
    )
    limite = get_object_or_404(LimiteOrientacao, pk=limite_id)
    services.revogar_limite(limite, por=request.user)
    messages.success(request, "Limite revogado.")
    return redirect("projetos:painel_orientacoes")


@login_required
@require_POST
def aprovar_versao_view(request, projeto_id):
    """Orientador aprova a versão ATUAL da submissão, liberando o
    agendamento da banca (pedido explícito do usuário, 2026-09-23). Lookup
    escopado ao orientador autenticado, mesmo padrão de
    `desativar_tema`/`reabrir_projeto_view`."""
    projeto = get_object_or_404(Projeto, pk=projeto_id, orientador=request.user)
    try:
        services.revisar_submissao(projeto, por=request.user, aprovado=True)
    except ValidationError as erro:
        messages.error(request, erro.messages[0])
    else:
        messages.success(request, "Versão aprovada. Já é possível agendar a banca.")
    return redirect("projetos:linha_do_tempo", projeto_id=projeto.pk)


@login_required
def pedir_ajuste_view(request, projeto_id):
    """Orientador pede um ajuste na submissão ATUAL, com um comentário
    (pedido explícito do usuário, 2026-09-23) — o aluno vê o motivo em
    Meu TCC e reenvia. Formulário de verdade (não só POST), mesmo padrão
    de `recusar_opcao_view`: o comentário é obrigatório."""
    projeto = get_object_or_404(Projeto, pk=projeto_id, orientador=request.user)
    if request.method == "POST":
        formulario = FormularioPedirAjuste(request.POST)
        if formulario.is_valid():
            try:
                services.revisar_submissao(
                    projeto,
                    por=request.user,
                    aprovado=False,
                    comentario=formulario.cleaned_data["comentario"],
                )
            except ValidationError as erro:
                formulario.add_error(None, erro.messages[0])
            else:
                messages.success(request, "Ajuste solicitado ao aluno.")
                return redirect("projetos:linha_do_tempo", projeto_id=projeto.pk)
    else:
        formulario = FormularioPedirAjuste()

    return render(
        request,
        "projetos/pedir_ajuste.html",
        {"formulario": formulario, "projeto": projeto},
    )


@login_required
def confirmar_tema_tcc_ii_view(request, projeto_id):
    """Orientador confirma (ou troca) o tema copiado automaticamente pro
    TCC II recém-criado (pedido explícito do usuário, 2026-09-23) — passo
    obrigatório: `services.enviar_submissao` recusa o aluno enquanto
    `tema_confirmado` continuar `False`."""
    projeto = get_object_or_404(Projeto, pk=projeto_id, orientador=request.user)
    professor = request.user.perfil_professor

    if request.method == "POST":
        formulario = FormularioConfirmarTemaTccII(request.POST, professor=professor)
        if formulario.is_valid():
            try:
                services.confirmar_tema_tcc_ii(
                    projeto, tema=formulario.cleaned_data["tema"], por=request.user
                )
            except ValidationError as erro:
                formulario.add_error(None, erro.messages[0])
            else:
                messages.success(request, "Tema do TCC II confirmado.")
                return redirect("projetos:linha_do_tempo", projeto_id=projeto.pk)
    else:
        formulario = FormularioConfirmarTemaTccII(
            professor=professor, initial={"tema": projeto.tema}
        )

    return render(
        request,
        "projetos/confirmar_tema_tcc_ii.html",
        {"formulario": formulario, "projeto": projeto},
    )


@login_required
@require_POST
def reabrir_projeto_view(request, projeto_id):
    """Reabre um `Projeto` `REPROVADO` — volta a `EM_ANDAMENTO` (Bloco D,
    spec §7). Lookup escopado ao orientador autenticado, mesmo padrão de
    `desativar_tema`: projeto alheio e inexistente respondem os dois com
    404.

    `try/except` (achado H7 da auditoria, 2026-09-22): um duplo clique
    chegava a um `ValidationError` (projeto que já não está mais
    `REPROVADO`) sem tratamento — 500 numa ação que, da primeira vez, já
    tinha funcionado."""
    projeto = get_object_or_404(Projeto, pk=projeto_id, orientador=request.user)
    try:
        services.reabrir_projeto(projeto, por=request.user)
    except ValidationError as erro:
        messages.error(request, erro.messages[0])
    else:
        messages.success(request, "Projeto reaberto.")
    return redirect("projetos:orientacoes")


@login_required
@require_POST
def cancelar_projeto_view(request, projeto_id):
    """Cancela definitivamente um `Projeto` `REPROVADO` (Bloco D, spec §7).
    Mesmo padrão de lookup escopado de `reabrir_projeto_view`.

    `try/except` (achado H7): mesma razão de `reabrir_projeto_view`."""
    projeto = get_object_or_404(Projeto, pk=projeto_id, orientador=request.user)
    try:
        services.cancelar_projeto(projeto, por=request.user)
    except ValidationError as erro:
        messages.error(request, erro.messages[0])
    else:
        messages.success(request, "Projeto cancelado.")
    return redirect("projetos:orientacoes")


@login_required
def aprovar_projeto_view(request, projeto_id):
    """Aprova um `Projeto` `Aprovado com Ressalvas` — gera a ata e notifica
    a SUGRAD (Bloco E, spec §7). Lookup escopado ao orientador autenticado,
    mesmo padrão de `desativar_tema`.

    Ganhou um formulário de verdade (nota final + parecer, pedido
    explícito do usuário, 2026-09-23) — antes era só um botão de POST sem
    corpo nenhum; `services.aprovar_projeto` agora exige `nota`/`parecer`
    e grava os dois na banca."""
    from apps.bancas.models import Banca

    projeto = get_object_or_404(Projeto, pk=projeto_id, orientador=request.user)
    banca_realizada = projeto.bancas.filter(status=Banca.REALIZADA).order_by("-data_hora").first()

    if request.method == "POST":
        formulario = FormularioConfirmacaoCorrecao(request.POST)
        if formulario.is_valid():
            try:
                services.aprovar_projeto(
                    projeto,
                    por=request.user,
                    nota=formulario.cleaned_data["nota"],
                    parecer=formulario.cleaned_data["parecer"],
                )
            except ValidationError as erro:
                formulario.add_error(None, erro.messages[0])
            else:
                messages.success(request, "Projeto aprovado. A ata foi gerada e enviada à SUGRAD.")
                return redirect("projetos:linha_do_tempo", projeto_id=projeto.pk)
    else:
        # Pré-carrega com a nota/comentário já registrados na banca (o
        # orientador normalmente só confirma o que já disse na defesa,
        # não digita do zero) — `initial`, não `instance`: o formulário é
        # `forms.Form` solto, não um `ModelForm` da `Banca`.
        formulario = FormularioConfirmacaoCorrecao(
            initial={
                "nota": banca_realizada.nota if banca_realizada else None,
                "parecer": banca_realizada.comentario if banca_realizada else "",
            }
        )

    return render(
        request,
        "projetos/aprovar_projeto.html",
        {"formulario": formulario, "projeto": projeto},
    )


@login_required
@require_POST
def reenviar_ata_view(request, ata_id):
    """Reenvia à SUGRAD uma ata devolvida (Bloco E, spec §7). Lookup
    escopado via `projeto__orientador`, mesmo raciocínio de
    `aprovar_projeto_view`.

    `try/except` (achado H7 da auditoria, 2026-09-22): um duplo clique numa
    ata que já não está mais `DEVOLVIDA` levantava `ValidationError` sem
    tratamento — 500 numa ação que, da primeira vez, já tinha funcionado."""
    from apps.documentos.models import Ata
    from apps.documentos.services import reenviar_a_sugrad

    ata = get_object_or_404(Ata, pk=ata_id, projeto__orientador=request.user)
    try:
        reenviar_a_sugrad(ata, por=request.user)
    except ValidationError as erro:
        messages.error(request, erro.messages[0])
    else:
        messages.success(request, "Ata reenviada à SUGRAD.")
    return redirect("projetos:orientacoes")


@login_required
def criar_orientacao_manual_view(request):
    """Professor cria uma orientação manualmente — TCC I ou TCC II, a
    escolha do formulário (`FormularioCriarOrientacaoManual.etapa`). Era só
    TCC II (Bloco F, spec §7); a exceção nova à regra inegociável nº 8
    (CLAUDE.md, "Alocação Contínua, Não por Desempenho") abriu o mesmo
    caminho pro TCC I — pra quando o aluno já tem orientador definido por
    fora da cascata de candidatura (equivalência, transferência). Portão de
    PAPEL primeiro (`pode_criar_tema`, mesmo reaproveitamento de
    `orientacoes`/`meus_temas` — ela só pergunta "é professor?"), antes de
    tocar `perfil_professor`. `tema` (Bloco G) vem do formulário, já
    restrito aos temas do próprio `professor`
    (`FormularioCriarOrientacaoManual`).

    O dicionário `_CRIA_POR_ETAPA` despacha pro serviço certo
    (`services.criar_tcc_i_manual`/`criar_tcc_ii_manual`) — as duas funções
    têm a MESMA assinatura (`aluno, professor, tema, por`) de propósito,
    então o dispatch não precisa de nenhum `if`/`elif` por etapa aqui."""
    permissions.garante(
        permissions.pode_criar_tema(request.user), "Somente professores criam uma orientação."
    )
    professor = request.user.perfil_professor
    cria_por_etapa = {
        Projeto.TCC_I: services.criar_tcc_i_manual,
        Projeto.TCC_II: services.criar_tcc_ii_manual,
    }

    if request.method == "POST":
        formulario = FormularioCriarOrientacaoManual(request.POST, professor=professor)
        if formulario.is_valid():
            criar = cria_por_etapa[formulario.cleaned_data["etapa"]]
            try:
                criar(
                    formulario.cleaned_data["aluno"],
                    professor,
                    formulario.cleaned_data["tema"],
                    por=request.user,
                )
            except ValidationError as erro:
                formulario.add_error(None, erro.messages[0])
            else:
                messages.success(request, "Orientação criada.")
                return redirect("projetos:orientacoes")
    else:
        formulario = FormularioCriarOrientacaoManual(professor=professor)

    return render(request, "projetos/criar_orientacao.html", {"formulario": formulario})


@login_required
def linha_do_tempo(request, projeto_id):
    """Acompanhamento do aluno em TCC I e TCC II, numa tela só, comum ao
    aluno, ao orientador e à coordenação (pedido explícito do usuário,
    2026-09-23): "visualização + ações" — os botões que hoje ficam soltos
    em Orientandos atuais (agendar banca, aprovar, gerenciar correções,
    reenviar à SUGRAD, reabrir/cancelar) migram pra dentro do passo certo
    do fluxograma aqui, e Orientandos atuais/Painel de orientações/Meu TCC
    passam só a linkar pra cá.

    Sem escopar o lookup do `Projeto` a um usuário (ao contrário do resto
    do app, ex. `aprovar_projeto_view`): os três papéis alcançam o MESMO
    projeto por razões diferentes (posse ou papel), então a checagem vem
    DEPOIS, explícita (`pode_ver_linha_do_tempo`), não embutida no
    queryset — um `get_object_or_404` escopado esconderia "projeto de
    outro professor" atrás do mesmo 404 de "projeto inexistente" pro
    aluno/coordenação, que têm posse/papel diferentes do professor.

    `pode_agir` fica em CADA projeto (`tcc_i`/`tcc_ii`), não uma flag só
    pra página inteira: `trocar_orientador` (Bloco C) pode dar ao TCC I e
    ao TCC II do mesmo aluno orientadores DIFERENTES, então "este usuário
    pode agir" precisa ser respondido por projeto, não pelo aluno como um
    todo."""
    projeto = get_object_or_404(Projeto, pk=projeto_id)
    permissions.garante(
        permissions.pode_ver_linha_do_tempo(request.user, projeto),
        "Você não tem acesso a esta orientação.",
    )
    tcc_i, tcc_ii = services.linha_do_tempo_do_aluno(projeto)

    from apps.bancas.models import Banca
    from apps.bancas.services import anexar_banca_ativa

    existentes = [p for p in (tcc_i, tcc_ii) if p is not None]
    anexar_banca_ativa(existentes)
    for p in existentes:
        p.ata_ativa = p.atas.select_related("revisao").order_by("-gerada_em").first()
        p.pode_agir = request.user == p.orientador
        # Texto da ajuda do card (botão "?", apps/comum/ajuda.py) por projeto:
        # TCC I e TCC II podem ter orientadores diferentes (`trocar_orientador`).
        # Coordenação (nem aluno nem orientador) cai no texto `padrao`.
        p.perfil_ajuda = (
            "aluno"
            if request.user == p.aluno
            else "orientador" if request.user == p.orientador else None
        )
        p.enviou_trabalho = hasattr(p, "submissao")
        p.pronto_para_aprovar = True
    if tcc_ii is not None:
        # Anotações só do TCC II (achado H4/H6 da auditoria: checklist e
        # termo são exclusivos do TCC II — replicar aqui a MESMA leitura
        # que `services.aprovar_projeto` já faz, não uma checagem nova).
        tcc_ii.itens_correcao_lista = list(tcc_ii.itens_correcao.all())
        tcc_ii.checklist_pendentes = sum(
            1 for item in tcc_ii.itens_correcao_lista if not item.concluido
        )
        tcc_ii.termo_assinado = hasattr(tcc_ii, "termo_publicacao")
        banca_realizada = (
            tcc_ii.bancas.filter(status=Banca.REALIZADA).order_by("-data_hora").first()
        )
        tcc_ii.versao_revisada_enviada = bool(
            tcc_ii.enviou_trabalho
            and banca_realizada is not None
            and tcc_ii.submissao.atualizada_em > banca_realizada.data_hora
        )
        # `veio_de_ressalvas` (acréscimo posterior, pedido explícito do
        # usuário, 2026-09-23): só um TCC II "Aprovado com Ressalvas" na
        # banca passa pelo checklist/termo/versão revisada — um "Aprovado"
        # direto não tem nada para corrigir. Sem banca realizada ainda
        # (`None`), assume `True`: a defesa ainda não aconteceu, então o
        # roadmap completo (checklist/termo/versão revisada) continua
        # válido até se provar desnecessário.
        tcc_ii.veio_de_ressalvas = (
            banca_realizada is None or banca_realizada.resultado == Projeto.APROVADO_COM_RESSALVAS
        )
        # Botão "Aprovar" só aparece pronto pra funcionar (achado do
        # pedido do usuário, migrando de orientacoes.html: TCC II em
        # Aprovado com Ressalvas mostrava "Gerenciar correções", NUNCA
        # "Aprovar" direto — mostrar aqui um botão que ia falhar contra os
        # três gates de `services.aprovar_projeto` seria pior UX que não
        # mostrar nada). Sem ressalvas, os três gates não se aplicam
        # (mesma leitura de `services.aprovar_projeto`) — só falta a
        # nota/parecer.
        # `termo_assinado` é obrigatório nos dois caminhos (achado desta
        # rodada, 2026-09-23: sem ele, um TCC II aprovado direto concluiria
        # sem nunca poder aparecer no catálogo público — ver o comentário
        # equivalente em `services.aprovar_projeto`); checklist/versão
        # revisada só entram quando `veio_de_ressalvas`.
        if tcc_ii.veio_de_ressalvas:
            tcc_ii.pronto_para_aprovar = (
                tcc_ii.checklist_pendentes == 0
                and tcc_ii.termo_assinado
                and tcc_ii.versao_revisada_enviada
            )
        else:
            tcc_ii.pronto_para_aprovar = tcc_ii.termo_assinado

    return render(
        request,
        "projetos/linha_do_tempo.html",
        {
            "aluno": projeto.aluno,
            "tcc_i": tcc_i,
            "tcc_ii": tcc_ii,
            "eh_aluno": request.user == projeto.aluno,
            "perfil_ajuda": (
                "aluno"
                if request.user == projeto.aluno
                else (
                    "orientador" if any(request.user == p.orientador for p in existentes) else None
                )
            ),
            # Só usado pelo template quando `tcc_i` existe, `tcc_ii` ainda
            # não, e `tcc_i.status != "CANCELADO"` — a mesma sequência de
            # títulos de `templates/projetos/_linha_do_tempo_etapas.html`,
            # pro roadmap pendente do TCC II ("linha completa", pedido do
            # usuário, 2026-09-23). Título só, sem estado nenhum: não há
            # `Projeto` de verdade ainda pra ler status de banca/checklist.
            "tcc_ii_passos_futuros": [
                "Tema e orientador",
                "Envio do trabalho",
                "Banca e resultado",
                "Checklist de correções",
                "Termo de aceite de publicação",
                "Versão final revisada",
                "Confirmação da correção",
                "Ata e revisão da SUGRAD",
                "TCC II concluído",
            ],
        },
    )
