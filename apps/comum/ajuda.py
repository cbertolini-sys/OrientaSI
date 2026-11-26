"""Textos de ajuda dos cards (botão "?" ao lado de cada título).

Pedido do usuário (2026-11-26): todo card das telas logadas mostra um resumo
das regras da tela. Fonte única dos textos (versão resumida, pedido do
usuário em 2026-11-26; a primeira versão ficou no spec
docs/superpowers/specs/2026-11-26-ajuda-nos-cards-design.md, §4). Números
das regras entram por `{marcador}`, preenchidos por `valores_das_regras()`
a partir das constantes do código, para a ajuda nunca divergir da regra.

`itens` é uma lista (mesmo texto para todos) ou um dicionário por perfil
(`aluno`, `professor`, `orientador`, `sugrad`), sempre com `padrao`, que
cobre quem não está listado (na Linha do tempo, a coordenação).
Nenhum texto usa travessão (regra de UI do CLAUDE.md).
"""

from django.conf import settings


def valores_das_regras():
    from apps.comum.validators import EXTENSAO_EDITAVEL
    from apps.contas.services import LIMITE_COORDENADORES
    from apps.projetos.services import LIMITE_PADRAO_VAGAS

    return {
        "limite_vagas": LIMITE_PADRAO_VAGAS,
        "prazo_dias": settings.PRAZO_RESPOSTA_DIAS,
        "tamanho_mb": settings.TAMANHO_MAXIMO_UPLOAD_MB,
        "limite_coordenadores": LIMITE_COORDENADORES,
        "validade_convite": settings.CONVITE_VALIDADE_DIAS,
        "formatos_editavel": ", ".join(sorted(EXTENSAO_EDITAVEL)),
    }


AJUDA = {
    # Bem resumido (pedido do usuário, 2026-11-26): no máximo 3 itens por
    # card, cada um com cerca de uma linha (tests/test_ajuda.py confere).
    "candidatura": {
        "titulo": "Minha candidatura",
        "itens": [
            "Até 3 temas, em ordem de preferência. Só a 1ª é obrigatória.",
            "Um tema por orientador: nada de dois temas do mesmo professor.",
            "Sem resposta em {prazo_dias} dias, passa para a próxima opção.",
        ],
    },
    "meu_tcc": {
        "titulo": "Meu TCC",
        "itens": [
            "Envie o PDF e o editável (arquivo ou link), até {tamanho_mb} MB.",
            "Reenviar substitui a versão e exige nova aprovação do orientador.",
            "TCC II aprovado: assine aqui o termo de publicação.",
        ],
    },
    "mural": {
        "titulo": "Mural de temas",
        "itens": {
            "aluno": [
                "Temas ativos de todos os professores. Filtre por área.",
                "Para se candidatar, use Minha candidatura.",
            ],
            "padrao": [
                "Temas ativos de todos os professores, como os alunos veem.",
                "Seus temas ficam em Meus temas.",
            ],
        },
    },
    "perfil": {
        "titulo": "Meu perfil",
        "itens": {
            "aluno": [
                "Mantenha e-mail e telefone em dia: é por eles que falam com você.",
                "Foto: .jpg, .png ou .webp, até {tamanho_mb} MB.",
            ],
            "professor": [
                "Mantenha e-mail e telefone em dia.",
                "Suas áreas definem onde você pode cadastrar temas.",
            ],
            "padrao": ["Mantenha nome e e-mail em dia."],
        },
    },
    "linha_do_tempo": {
        "titulo": "Linha do tempo",
        "itens": {
            "aluno": ["O passo atual fica destacado, e os concluídos, marcados."],
            "orientador": ["Aja no passo destacado: revisar, agendar banca, registrar resultado."],
            "padrao": ["Andamento do aluno. As ações são do orientador."],
        },
    },
    "linha_tcc_i": {
        "titulo": "TCC I",
        "itens": {
            "aluno": [
                "A banca dá Aprovado ou Reprovado, e a ata sai na hora.",
                "Ata aprovada pela SUGRAD cria seu TCC II automaticamente.",
            ],
            "orientador": [
                "Aprove a versão antes de agendar a banca.",
                "Aprovado ou Reprovado: a ata sai na hora.",
                "Se reprovado, reabra ou cancele o projeto.",
            ],
            "padrao": ["A banca dá Aprovado ou Reprovado, e a ata sai na hora."],
        },
    },
    "linha_tcc_ii": {
        "titulo": "TCC II",
        "itens": {
            "aluno": [
                "O envio abre depois que o orientador confirmar o tema.",
                "Com ressalvas: conclua as correções e reenvie.",
                "Aprovado: assine o termo de publicação em Meu TCC.",
            ],
            "orientador": [
                "Confirme o tema para liberar o envio do aluno.",
                "Aprovações esperam sua confirmação, com nota final e parecer.",
                "Exige termo assinado; com ressalvas, correções e nova versão.",
            ],
            "padrao": ["Aprovações passam pela confirmação do orientador antes da ata."],
        },
    },
    "meus_temas": {
        "titulo": "Meus temas",
        "itens": ["Temas ativos aparecem no mural para os alunos."],
    },
    "temas_cadastrados": {
        "titulo": "Temas cadastrados",
        "itens": [
            "Desativar tira do mural. Se já teve aluno, vai para o histórico.",
            "Só dá para excluir tema nunca usado em candidatura ou projeto.",
        ],
    },
    "temas_historico": {
        "titulo": "Histórico de temas",
        "itens": [
            "Temas desativados que já tiveram aluno, só para consulta.",
            "Reativar devolve o tema ao mural.",
        ],
    },
    "novo_tema": {
        "titulo": "Novo tema",
        "itens": [
            "Só aparecem as áreas declaradas em Meu perfil.",
            "O tema já nasce ativo no mural.",
        ],
    },
    "editar_tema": {
        "titulo": "Editar tema",
        "itens": ["As mudanças aparecem no mural na hora."],
    },
    "orientacoes": {
        "titulo": "Minhas orientações",
        "itens": ["Pedidos para responder, orientandos atuais e criação manual."],
    },
    "pendentes": {
        "titulo": "Pedidos pendentes",
        "itens": [
            "Responda em até {prazo_dias} dias, senão o pedido passa adiante.",
            "Recusar exige justificativa, que o aluno vê.",
            "Aceitar exige vaga: {limite_vagas} em TCC I por semestre.",
        ],
    },
    "orientandos": {
        "titulo": "Orientandos atuais",
        "itens": ["Abra a Linha do tempo para revisar, agendar banca e dar o resultado."],
    },
    "criar_orientacao": {
        "titulo": "Criar nova orientação",
        "itens": [
            "Para aluno com orientador definido fora do sistema.",
            "Vale o limite de {limite_vagas} vagas por etapa no semestre.",
        ],
    },
    "orientacoes_finalizadas": {
        "titulo": "Orientações finalizadas",
        "itens": ["Concluídas, reprovadas ou canceladas. Só consulta."],
    },
    "banca_formulario": {
        "titulo": "Agendar ou editar banca",
        "itens": [
            "Exige trabalho enviado e versão aprovada por você.",
            "Você e mais dois membros. Externo entra só pelo nome.",
        ],
    },
    "banca_resultado": {
        "titulo": "Registrar resultado",
        "itens": [
            "Uma nota e um resultado para a banca toda.",
            "TCC I e Reprovado geram a ata na hora.",
            "TCC II aprovado espera a Confirmação da correção.",
        ],
    },
    "correcoes": {
        "titulo": "Correções",
        "itens": [
            "O aluno recebe e-mail a cada item novo.",
            "Todos concluídos liberam a Confirmação da correção.",
        ],
    },
    "aprovar_projeto": {
        "titulo": "Confirmar correção",
        "itens": [
            "Nota final e parecer substituem os da banca.",
            "Exige termo assinado; com ressalvas, correções e nova versão.",
            "Ao confirmar, a ata vai para a SUGRAD.",
        ],
    },
    "confirmar_tema_tcc_ii": {
        "titulo": "Confirmar tema do TCC II",
        "itens": [
            "Confirme, troque ou siga sem tema específico.",
            "Até confirmar, o aluno não consegue enviar.",
        ],
    },
    "pedir_ajuste": {
        "titulo": "Pedir ajuste",
        "itens": [
            "Comentário obrigatório, enviado ao aluno por e-mail.",
            "A nova versão volta para a sua revisão.",
        ],
    },
    "painel_coordenacao": {
        "titulo": "Painel da coordenação",
        "itens": ["Convites, professores, alunos e coordenadores."],
    },
    "professores": {
        "titulo": "Professores",
        "itens": [
            "No máximo {limite_coordenadores} coordenadores.",
            "O último coordenador só sai depois de nomear outro.",
        ],
    },
    "alunos": {
        "titulo": "Alunos",
        "itens": ["Alunos que ainda não concluíram o TCC II."],
    },
    "convites": {
        "titulo": "Convites enviados",
        "itens": ["Valem {validade_convite} dias. Reenviar anula o link anterior."],
    },
    "convidar": {
        "titulo": "Convidar",
        "itens": [
            "A pessoa recebe um link para criar a conta, válido por {validade_convite} dias."
        ],
    },
    "painel_orientacoes": {
        "titulo": "Painel de orientações",
        "itens": ["Orientações, troca de orientador e exceções de vagas."],
    },
    "projetos": {
        "titulo": "Projetos",
        "itens": ["O novo orientador precisa ter vaga na etapa."],
    },
    "limites": {
        "titulo": "Limites concedidos",
        "itens": [
            "Exceções ao limite de {limite_vagas} vagas.",
            "Revogar não desfaz projetos, só trava o próximo aceite.",
        ],
    },
    "conceder_limite": {
        "titulo": "Conceder limite",
        "itens": [
            "Só aumenta o limite, para um professor, etapa e semestre.",
            "Justificativa obrigatória.",
        ],
    },
    "painel_sugrad": {
        "titulo": "Painel SUGRAD",
        "itens": [
            "Aprovar conclui o TCC. TCC I aprovado gera o TCC II.",
            "Devolver exige comentário, e o orientador reenvia.",
            "Ata de reprovado: aprovar só confirma o recebimento.",
        ],
    },
}


def itens_de_ajuda(chave, perfil):
    """Título e itens (já com os números das regras) do card `chave` para
    `perfil`. Perfil sem texto próprio cai no `padrao`."""
    entrada = AJUDA[chave]
    itens = entrada["itens"]
    if isinstance(itens, dict):
        itens = itens.get(perfil) or itens["padrao"]
    valores = valores_das_regras()
    return entrada["titulo"], [item.format(**valores) for item in itens]
