from django import forms
from django.core.exceptions import ValidationError

from apps.comum.validators import (
    valida_extensao_editavel,
    valida_extensao_pdf,
    valida_link_https,
    valida_tamanho_arquivo,
)
from apps.contas.forms import MisturaAcessibilidadeFormulario
from apps.contas.models import Area, PerfilAluno, PerfilProfessor
from apps.projetos.models import Projeto, Tema


class FormularioTema(MisturaAcessibilidadeFormulario, forms.Form):
    """Formulário de cadastro de tema (T6, painel `projetos:meus_temas`).

    `areas` (M2M — acréscimo posterior, pedido explícito do usuário: "o que
    deveria estar em área é selecionar uma ou várias subáreas") nasce com
    queryset vazio: a view passa `professor=` no construtor, e só então o
    campo é restrito às subáreas que ESSE professor declarou em
    `PerfilProfessor.areas` (T6, Tarefa 10 do Bloco A). Sem essa restrição
    por instância, o campo listaria toda `Area` do sistema, e o mural
    (Tarefa 7) anunciaria um tema numa área em que o professor não afirma
    atuar — `services.criar_tema`/`editar_tema` recusam isso de qualquer
    forma, mas o formulário já evita oferecer a opção errada.

    `CheckboxSelectMultiple`: mesmo widget de `FormularioPerfilProfessor.areas`
    (`apps/contas/forms.py`) — o parcial `contas/_campo.html` já sabe
    envolver um campo de múltipla escolha num `<fieldset>`/`<legend>`
    (`allow_multiple_selected`), sem precisar de nenhum ajuste de template
    aqui.

    Reusa `MisturaAcessibilidadeFormulario` (apps/contas/forms.py) para a
    mesma ligação de `aria-describedby`/`aria-invalid` que os demais
    formulários do projeto já têm, em vez de duplicá-la aqui.
    """

    titulo = forms.CharField(label="Título", max_length=200)
    descricao = forms.CharField(
        label="Descrição",
        widget=forms.Textarea(attrs={"class": "textarea w-full"}),
    )
    areas = forms.ModelMultipleChoiceField(
        label="Áreas",
        queryset=Area.objects.none(),
        # `attrs={"class": ...}`: sem isso, `contas/_campo.html` renderizava
        # cada opção como um checkbox NATIVO sem nenhum estilo do DaisyUI —
        # "muito grande e feio" (achado do usuário), porque a regra global
        # de alvo de toque (`min-height/min-width: 2.75rem`,
        # static/css/entrada.css) força 44px em QUALQUER `input`, e um
        # checkbox de navegador sem estilo nesse tamanho fica visualmente
        # bruto. `.checkbox` do DaisyUI desenha o mesmo tamanho de forma
        # bonita (caixa preenchida + marca de visto), em vez do quadrado
        # nu do navegador.
        widget=forms.CheckboxSelectMultiple(attrs={"class": "checkbox checkbox-primary"}),
    )

    def __init__(self, *args, professor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if professor is not None:
            self.fields["areas"].queryset = professor.areas.all()


class FormularioRecusaOpcao(MisturaAcessibilidadeFormulario, forms.Form):
    """Formulário de recusa de uma manifestação de interesse (T9). A
    justificativa é obrigatória (spec §6: "sem ela, a recusa é silêncio com
    outro nome, e o aluno não tem como decidir o próximo passo") — o
    `required=True` padrão de `CharField` já barra o campo vazio aqui; a
    checagem em `services.recusar_opcao` (que também recusa string em
    branco/só espaço) é quem protege qualquer chamador que não passe por
    este formulário.

    A tela de orientações (`templates/projetos/orientacoes.html`) instancia
    um formulário POR manifestação pendente, dentro de uma lista — o `id`
    padrão ("id_justificativa") colidiria entre as linhas, e um
    `<label for=...>` duplicado é ambíguo para leitor de tela. A view passa
    `auto_id=f"id_recusa_{opcao.pk}_%s"` (parâmetro já aceito por
    `forms.Form.__init__`, sem precisar de override aqui) para cada
    instância ganhar ids únicos.
    """

    justificativa = forms.CharField(
        label="Justificativa",
        widget=forms.Textarea(attrs={"class": "textarea w-full"}),
    )


class _CampoTema(forms.ModelChoiceField):
    """`ModelChoiceField` que rotula cada opção como "título — professor",
    em vez do `Tema.__str__` padrão (só o título, `apps/projetos/models.py`)
    — o aluno escolhe entre temas de professores diferentes em
    `FormularioCandidatura`, abaixo, e o título sozinho não deixa claro quem
    orienta cada um."""

    def label_from_instance(self, tema):
        return f"{tema.titulo} ({tema.professor.usuario.nome_completo})"


class _SelectDeTemaComProfessor(forms.Select):
    """`<select>` de `Tema` que marca cada `<option>` com `data-professor`.

    A tela de candidatura (`templates/projetos/candidatura.html`) lê esse
    atributo com Alpine.js para desabilitar, nas outras opções, os temas do
    professor já escolhido (relato do usuário, 2026-11-26: dava para escolher
    o mesmo tema nas três opções). Por professor, não só pelo tema idêntico:
    a regra é "cada professor uma vez só" (ver `FormularioCandidatura.clean`).
    """

    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        opcao = super().create_option(name, value, label, selected, index, subindex, attrs)
        tema = getattr(value, "instance", None)
        if tema is not None:
            opcao["attrs"]["data-professor"] = tema.professor_id
        return opcao


class FormularioCandidatura(MisturaAcessibilidadeFormulario, forms.Form):
    """Formulário de montagem da candidatura do aluno (T11, spec §6:
    "/candidatura/" — "montar, acompanhar e cancelar"): até três `Tema`s
    ativos, em ordem de preferência.

    ESCOPO DA ESCOLHA (decisão do controlador desta tarefa, não lacuna do
    spec): só oferece `Tema`, nunca "professor sem tema específico". O
    modelo permite `tema=None` em `OpcaoCandidatura`
    (`services.registrar_candidatura`, T8, continua aceitando esse caminho —
    não é removido nem proibido lá), mas não existe hoje nenhuma tela de
    navegação por professor no sistema: o mural inteiro (T7,
    `services.temas_do_mural`) é organizado por `Tema`. Construir um segundo
    mecanismo de busca só para o caso "professor sem tema" duplicaria a
    organização do mural sem que esta tarefa pedisse — a view
    (`apps/projetos/views.py::candidatura`) deriva `professor` de
    `tema.professor` ao montar `opcoes` para o serviço.

    TRÊS CAMPOS NOMEADOS, não um único campo de seleção múltipla: a ORDEM em
    que o aluno preenche `opcao_1`/`opcao_2`/`opcao_3` É a ordem da cascata
    (spec §5.2). Um único `<select multiple>` devolveria ao Django os valores
    marcados na ordem em que aparecem NO WIDGET, não na ordem em que a
    pessoa clicou — HTML não expõe essa segunda informação de volta ao
    servidor. Três campos evitam o problema por construção, ao custo de um
    formulário um pouco mais verboso.

    Só `opcao_1` é obrigatório (o `required=True` padrão de
    `ModelChoiceField`); `opcao_2`/`opcao_3` são opcionais. `clean()` recusa
    um "buraco" (`opcao_3` preenchido sem `opcao_2`): sem essa regra, o que a
    view faria da 3ª opção isolada seria ambíguo — comprimi-la para a 2ª
    posição reescreveria, em silêncio, a prioridade que o aluno declarou.

    A checagem de PROFESSOR REPETIDO aqui é só uma mensagem legível ANTES do
    POST — `services.registrar_candidatura` já recusa professor repetido
    com sua própria `ValidationError`, que continua sendo quem decide de
    fato (este formulário não a substitui, só evita o round-trip ao servidor
    para o caso mais comum). TEMA REPETIDO ganhou checagem própria (relato
    do usuário, 2026-11-26) só pela MENSAGEM: a regra continua sendo a de
    professor repetido (o mesmo Tema tem o mesmo professor), mas "cada
    professor só pode aparecer uma vez" confundia quem repetiu o tema.
    """

    opcao_1 = _CampoTema(
        label="1ª opção",
        queryset=Tema.objects.filter(ativo=True)
        .select_related("professor__usuario")
        .order_by("titulo", "pk"),
        widget=_SelectDeTemaComProfessor(attrs={"class": "select w-full"}),
    )
    opcao_2 = _CampoTema(
        label="2ª opção",
        queryset=Tema.objects.filter(ativo=True)
        .select_related("professor__usuario")
        .order_by("titulo", "pk"),
        required=False,
        widget=_SelectDeTemaComProfessor(attrs={"class": "select w-full"}),
    )
    opcao_3 = _CampoTema(
        label="3ª opção",
        queryset=Tema.objects.filter(ativo=True)
        .select_related("professor__usuario")
        .order_by("titulo", "pk"),
        required=False,
        widget=_SelectDeTemaComProfessor(attrs={"class": "select w-full"}),
    )

    def clean(self):
        cleaned = super().clean()
        if cleaned.get("opcao_3") and not cleaned.get("opcao_2"):
            raise ValidationError("Preencha a 2ª opção antes de escolher uma 3ª.")

        temas_escolhidos = [
            cleaned[nome]
            for nome in ("opcao_1", "opcao_2", "opcao_3")
            if cleaned.get(nome) is not None
        ]
        # Tema repetido ANTES de professor repetido: os dois casos caem na
        # mesma regra (o mesmo tema tem o mesmo professor), mas a mensagem de
        # professor confundia quem só repetiu o tema (relato do usuário,
        # 2026-11-26). Com JavaScript, a tela já desabilita esses temas; esta
        # checagem cobre o envio sem JavaScript.
        temas_ids = [tema.pk for tema in temas_escolhidos]
        if len(temas_ids) != len(set(temas_ids)):
            raise ValidationError(
                "Você escolheu o mesmo tema em mais de uma opção. Cada opção precisa ser "
                "um tema diferente."
            )
        professores_escolhidos = [tema.professor_id for tema in temas_escolhidos]
        if len(professores_escolhidos) != len(set(professores_escolhidos)):
            raise ValidationError(
                "Cada professor só pode aparecer uma vez na candidatura: escolha temas de "
                "professores diferentes."
            )
        return cleaned


class FormularioTrocarOrientador(MisturaAcessibilidadeFormulario, forms.Form):
    """Formulário de troca de orientador de um `Projeto` (T12, painel da
    coordenação — spec §6: "/painel/orientacoes/ | coordenação | visão
    geral, troca de orientador, limites").

    A view instancia um formulário POR projeto listado no painel, com
    `auto_id` próprio (mesmo padrão de `FormularioRecusaOpcao`, acima) —
    sem isso, o `id` do campo "novo_orientador" se repetiria a cada `<li>`
    da lista de projetos.

    `projeto=` no construtor exclui o ORIENTADOR ATUAL do `<select>`: a
    troca é sempre PARA outro professor. Oferecer o próprio orientador como
    opção levaria `services.trocar_orientador` a contar a vaga já ocupada
    por ESTE projeto contra o teto do próprio professor (ver a LACUNA
    REGISTRADA na docstring daquele serviço) — excluir a opção evita o caso
    aqui, na tela, sem exigir uma checagem nova no serviço para um cenário
    que esta tela nunca oferece.
    """

    novo_orientador = forms.ModelChoiceField(
        label="Novo orientador",
        queryset=PerfilProfessor.objects.select_related("usuario").order_by(
            "usuario__nome_completo"
        ),
        widget=forms.Select(attrs={"class": "select w-full"}),
    )

    def __init__(self, *args, projeto=None, **kwargs):
        super().__init__(*args, **kwargs)
        if projeto is not None:
            self.fields["novo_orientador"].queryset = self.fields[
                "novo_orientador"
            ].queryset.exclude(usuario=projeto.orientador)


class FormularioConcederLimite(MisturaAcessibilidadeFormulario, forms.Form):
    """Formulário de concessão de limite elevado de vagas a um professor
    (T12, painel da coordenação — spec §3.6).

    `limite` só recebe `min_value=1` aqui — a recusa de um limite menor ou
    igual a `LIMITE_PADRAO_VAGAS` é regra de NEGÓCIO
    (`services.conceder_limite`, que conhece a constante), não validação de
    formulário: `min_value=1` é só a primeira linha de defesa contra um
    valor obviamente errado (negativo ou zero), e a mensagem específica
    ("precisa ser maior que 3") vem do serviço.
    """

    professor = forms.ModelChoiceField(
        label="Professor",
        queryset=PerfilProfessor.objects.select_related("usuario").order_by(
            "usuario__nome_completo"
        ),
        widget=forms.Select(attrs={"class": "select w-full"}),
    )
    etapa = forms.ChoiceField(
        label="Etapa",
        choices=Projeto.ETAPAS,
        widget=forms.Select(attrs={"class": "select w-full"}),
    )
    limite = forms.IntegerField(
        label="Novo limite de vagas",
        min_value=1,
        widget=forms.NumberInput(attrs={"class": "input w-full"}),
    )
    justificativa = forms.CharField(
        label="Justificativa",
        widget=forms.Textarea(attrs={"class": "textarea w-full"}),
    )


class FormularioFiltroMural(MisturaAcessibilidadeFormulario, forms.Form):
    """Filtro de área do mural de temas (T7). Formulário de GET, não de POST:
    `area` é sempre opcional (`required=False`) — em branco, o mural mostra
    temas de todas as áreas, e não há "erro" possível de o aluno não
    escolher nenhuma.
    """

    area = forms.ModelChoiceField(
        label="Área",
        queryset=Area.objects.all(),
        required=False,
        empty_label="Todas as áreas",
        widget=forms.Select(attrs={"class": "select w-full"}),
    )


class FormularioSubmissao(MisturaAcessibilidadeFormulario, forms.Form):
    """Envio/reenvio do trabalho escrito (Bloco C). `MisturaAcessibilidadeFormulario`
    já detecta `ClearableFileInput` e aplica `.file-input w-full`
    (`apps/contas/forms.py::aplica_estilo`) — nenhum `widget=` explícito
    precisa ser passado aqui. Sem `autocomplete` nos dois campos: nenhum
    token da lista de "input purposes" do WHATWG/WCAG 2.1 (critério 1.3.5)
    serve para upload de arquivo (mesmo raciocínio de `FormularioConvidado.foto`,
    `apps/contas/forms.py`)."""

    pdf = forms.FileField(
        label="PDF",
        validators=[valida_extensao_pdf, valida_tamanho_arquivo],
    )
    # Arquivo OU link, exatamente um (acréscimo posterior, pedido explícito
    # do usuário, 2026-11-26): os dois `required=False`, e `clean()` abaixo
    # decide. Espelha a `CheckConstraint` `submissao_editavel_arquivo_xor_link`.
    editavel = forms.FileField(
        label="Arquivo editável",
        required=False,
        help_text="Formatos: .docx, .odt, .pages, .tex ou .zip (projeto LaTeX).",
        validators=[valida_extensao_editavel, valida_tamanho_arquivo],
    )
    link_editavel = forms.URLField(
        label="Ou link do editável",
        required=False,
        max_length=500,
        assume_scheme="https",
        help_text=(
            "Google Docs, Overleaf ou outro link https. "
            "Compartilhe o documento com seu orientador."
        ),
        validators=[valida_link_https],
    )

    def clean(self):
        dados = super().clean()
        # Erro já apontado no próprio campo (extensão, link sem https): não
        # somar um "envie um dos dois" que contradiria a mensagem do campo.
        if "editavel" in self.errors or "link_editavel" in self.errors:
            return dados
        arquivo, link = dados.get("editavel"), dados.get("link_editavel")
        if arquivo and link:
            raise forms.ValidationError("Envie o arquivo editável ou o link, não os dois.")
        if not arquivo and not link:
            raise forms.ValidationError("Envie o arquivo editável ou informe um link.")
        return dados


class FormularioCriarOrientacaoManual(MisturaAcessibilidadeFormulario, forms.Form):
    """Criação manual de uma orientação (TCC I ou TCC II), fora do fluxo
    normal de cada etapa (candidatura+aceite pro TCC I, `criar_projeto_sob_
    limite` continua sendo quem decide se há vaga nos dois casos) — pra
    quando o aluno já tem orientador definido por fora do sistema
    (equivalência, transferência). Era só TCC II (Bloco F, spec §7); a
    exceção nova à regra inegociável nº 8 (CLAUDE.md) estendeu o mesmo
    formulário pro TCC I, com o campo `etapa` abaixo escolhendo qual dos
    dois `views.criar_orientacao_manual_view` chama
    (`services.criar_tcc_i_manual`/`criar_tcc_ii_manual`).

    `aluno` lista TODO `PerfilAluno` — sem pré-filtrar quem já tem uma
    orientação ativa na etapa escolhida: `criar_projeto_sob_limite` já
    recusa com mensagem clara via `UniqueConstraint` (`IntegrityError`
    traduzido, Bloco B), então filtrar aqui seria duplicar essa proteção
    sem necessidade. `tema` nasce com queryset vazio, mesmo padrão de
    `FormularioTema.area`: a view passa `professor=` no construtor, e só
    então o campo lista os temas DESSE professor (Bloco G, spec §2) — sem
    essa restrição por instância, o professor poderia escolher o tema de
    outro (a checagem de posse em `services.criar_tcc_i_manual`/
    `criar_tcc_ii_manual` recusaria, mas o formulário já evita oferecer a
    opção errada)."""

    etapa = forms.ChoiceField(
        label="Etapa",
        choices=Projeto.ETAPAS,
        widget=forms.Select(attrs={"class": "select w-full"}),
    )
    aluno = forms.ModelChoiceField(
        label="Aluno",
        queryset=PerfilAluno.objects.select_related("usuario").order_by("usuario__nome_completo"),
        widget=forms.Select(attrs={"class": "select w-full"}),
    )
    tema = forms.ModelChoiceField(
        label="Tema",
        queryset=Tema.objects.none(),
        widget=forms.Select(attrs={"class": "select w-full"}),
    )

    def __init__(self, *args, professor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if professor is not None:
            self.fields["tema"].queryset = Tema.objects.filter(professor=professor)


class FormularioPedirAjuste(MisturaAcessibilidadeFormulario, forms.Form):
    """Comentário obrigatório ao pedir ajuste na submissão do aluno, antes
    de agendar a banca (pedido explícito do usuário, 2026-09-23) — mesmo
    raciocínio de `FormularioRecusaOpcao`: sem o comentário, o aluno não
    tem como saber o que corrigir."""

    comentario = forms.CharField(
        label="O que precisa ser ajustado",
        widget=forms.Textarea(attrs={"class": "textarea w-full"}),
    )


class FormularioConfirmacaoCorrecao(MisturaAcessibilidadeFormulario, forms.Form):
    """Nota final e parecer escrito, na confirmação da correção (pedido
    explícito do usuário, 2026-09-23) — substitui a nota/comentário
    registrados na banca no momento da defesa (`services.aprovar_projeto`
    grava os dois direto em `Banca.nota`/`Banca.comentario`)."""

    nota = forms.DecimalField(
        label="Nota final",
        max_digits=3,
        decimal_places=1,
        min_value=0,
        max_value=10,
        widget=forms.NumberInput(attrs={"class": "input w-full", "step": "0.1"}),
    )
    parecer = forms.CharField(
        label="Parecer final",
        widget=forms.Textarea(attrs={"class": "textarea w-full"}),
    )


class FormularioConfirmarTemaTccII(MisturaAcessibilidadeFormulario, forms.Form):
    """Confirmação (ou troca) do tema copiado automaticamente pro TCC II
    recém-criado (pedido explícito do usuário, 2026-09-23). `tema` NÃO é
    obrigatório — ao contrário de `FormularioCriarOrientacaoManual.tema` —
    porque confirmar "sem tema específico" é uma resposta válida aqui
    (mesmo vocabulário já usado na candidatura), e `tema=None` é só mais
    um valor que `services.confirmar_tema_tcc_ii` aceita, não um formulário
    inválido."""

    tema = forms.ModelChoiceField(
        label="Tema",
        queryset=Tema.objects.none(),
        required=False,
        widget=forms.Select(attrs={"class": "select w-full"}),
    )

    def __init__(self, *args, professor=None, **kwargs):
        super().__init__(*args, **kwargs)
        if professor is not None:
            self.fields["tema"].queryset = Tema.objects.filter(professor=professor)
