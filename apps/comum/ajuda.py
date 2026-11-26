"""Textos de ajuda dos cards (botão "?" ao lado de cada título).

Pedido do usuário (2026-11-26): todo card das telas logadas mostra um resumo
das regras da tela. Fonte única dos textos, revisados no spec
docs/superpowers/specs/2026-11-26-ajuda-nos-cards-design.md (§4). Números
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
    "candidatura": {
        "titulo": "Minha candidatura",
        "itens": [
            "Escolha até 3 temas do mural, em ordem de preferência. Só a 1ª "
            "opção é obrigatória.",
            "Cada orientador só pode aparecer uma vez: não dá para escolher "
            "dois temas do mesmo professor.",
            "A candidatura vai para um professor por vez. Se ele recusar ou "
            "não responder em {prazo_dias} dias, ela passa sozinha para a "
            "próxima opção.",
            "O primeiro professor que aceitar vira seu orientador. Vale a "
            "ordem de chegada, não o desempenho.",
            "Professor sem vaga no semestre ({limite_vagas} orientandos em TCC "
            "I) não pode ser escolhido.",
            "Enquanto a candidatura estiver em curso, você pode cancelá-la.",
        ],
    },
    "meu_tcc": {
        "titulo": "Meu TCC",
        "itens": [
            "Envie o PDF do trabalho e a versão editável: arquivo "
            "({formatos_editavel}) ou link https, como Google Docs ou Overleaf.",
            "Cada arquivo pode ter até {tamanho_mb} MB.",
            "Reenviar substitui a versão anterior, que não fica guardada.",
            "Cada versão nova precisa ser aprovada de novo pelo orientador. A "
            "banca só é agendada depois disso.",
            "No TCC II, o envio só abre depois que o orientador confirmar o tema.",
            "Se a banca aprovar com ressalvas, conclua as correções pedidas e "
            "envie a versão corrigida.",
            "No TCC II aprovado, assine aqui o termo de publicação. Sem ele, o "
            "trabalho não entra no catálogo público.",
        ],
    },
    "mural": {
        "titulo": "Mural de temas",
        "itens": {
            "aluno": [
                "Mostra os temas ativos de todos os professores. Use o filtro "
                "de área para encontrar temas do seu interesse.",
                "Para se candidatar, monte sua candidatura em Minha "
                "candidatura: até 3 temas, um por professor.",
                "O mesmo tema pode ser escolhido por mais de um aluno.",
            ],
            "padrao": [
                "Mostra os temas ativos de todos os professores, do jeito que " "os alunos veem.",
                "Para cadastrar, editar ou desativar os seus temas, use Meus " "temas.",
            ],
        },
    },
    "perfil": {
        "titulo": "Meu perfil",
        "itens": {
            "aluno": [
                "Mantenha nome, e-mail e telefone atualizados: é por eles que "
                "orientador e coordenação falam com você.",
                "Foto: .jpg, .jpeg, .png ou .webp, até {tamanho_mb} MB.",
            ],
            "professor": [
                "Mantenha nome, e-mail e telefone atualizados.",
                "Suas áreas de atuação definem em quais áreas você pode " "cadastrar temas.",
                "Foto: .jpg, .jpeg, .png ou .webp, até {tamanho_mb} MB.",
            ],
            "padrao": ["Mantenha nome e e-mail atualizados."],
        },
    },
    "linha_do_tempo": {
        "titulo": "Linha do tempo",
        "itens": {
            "aluno": [
                "Acompanhe cada passo do seu TCC I e TCC II. O passo "
                "atual fica destacado e os concluídos ficam "
                "marcados."
            ],
            "orientador": [
                "Acompanhe o orientando e aja no passo certo: "
                "revisar a versão, agendar a banca, registrar o "
                "resultado e gerenciar as correções."
            ],
            "padrao": ["Visão do andamento do aluno. As ações de cada passo " "são do orientador."],
        },
    },
    "linha_tcc_i": {
        "titulo": "TCC I",
        "itens": {
            "aluno": [
                "Passos: candidatura aceita, envio do trabalho, revisão "
                "do orientador, banca, resultado, ata e SUGRAD.",
                "No TCC I a banca dá Aprovado ou Reprovado. A ata sai na "
                "hora, sem etapa de correção.",
                "Quando a SUGRAD aprova a ata de um TCC I aprovado, seu "
                "TCC II é criado automaticamente, com o mesmo "
                "orientador.",
            ],
            "orientador": [
                "Revise a versão enviada (Aprovar versão ou Pedir "
                "ajuste) antes de agendar a banca.",
                "A banca tem você e mais dois membros. Membro " "externo entra só pelo nome.",
                "Resultado: Aprovado ou Reprovado, com uma nota "
                "única da banca. A ata é gerada na hora e vai para "
                "a SUGRAD.",
                "Se reprovado, você pode reabrir o projeto (volta "
                "para Em andamento) ou cancelá-lo definitivamente.",
            ],
            "padrao": [
                "Passos: candidatura aceita, envio do trabalho, revisão "
                "do orientador, banca, resultado, ata e SUGRAD.",
                "No TCC I a banca dá Aprovado ou Reprovado, e a ata sai " "na hora.",
            ],
        },
    },
    "linha_tcc_ii": {
        "titulo": "TCC II",
        "itens": {
            "aluno": [
                "O orientador precisa confirmar o tema antes de você " "enviar o trabalho.",
                "A banca pode dar Aprovado, Aprovado com ressalvas ou " "Reprovado.",
                "Com ressalvas: conclua o checklist de correções e " "envie a versão corrigida.",
                "Em qualquer aprovação, assine o termo de publicação em " "Meu TCC.",
                "Depois o orientador confirma a correção, a ata vai "
                "para a SUGRAD e, aprovada, o TCC é concluído e entra "
                "no catálogo público.",
            ],
            "orientador": [
                "Confirme ou troque o tema herdado do TCC I. Até "
                "lá, o aluno não consegue enviar.",
                "Aprovado e Aprovado com ressalvas esperam a sua "
                "Confirmação da correção, com nota final e "
                "parecer, que substituem os da banca.",
                "Para confirmar, o aluno precisa ter assinado o "
                "termo de publicação. Com ressalvas, também "
                "precisa ter concluído todas as correções e "
                "enviado a versão corrigida depois da banca.",
                "Reprovado gera a ata na hora, sem confirmação.",
            ],
            "padrao": [
                "A banca pode dar Aprovado, Aprovado com ressalvas ou " "Reprovado.",
                "As aprovações passam pela Confirmação da correção do "
                "orientador antes da ata. Reprovado gera a ata na "
                "hora.",
            ],
        },
    },
    "meus_temas": {
        "titulo": "Meus temas",
        "itens": [
            "Cadastre os temas que você oferece. Os temas ativos aparecem no "
            "mural para os alunos."
        ],
    },
    "temas_cadastrados": {
        "titulo": "Temas cadastrados",
        "itens": [
            "Desativar tira o tema do mural sem apagá-lo. Reativar " "devolve.",
            "Só dá para excluir um tema que nunca foi escolhido numa "
            "candidatura nem usado num projeto.",
            "O mesmo tema pode ser orientado para mais de um aluno.",
        ],
    },
    "novo_tema": {
        "titulo": "Novo tema",
        "itens": [
            "Informe título, descrição e áreas. Só aparecem as áreas que você "
            "declarou em Meu perfil.",
            "O tema nasce ativo e já aparece no mural.",
        ],
    },
    "editar_tema": {
        "titulo": "Editar tema",
        "itens": [
            "As alterações aparecem no mural na hora.",
            "Candidaturas e projetos já ligados ao tema continuam ligados a " "ele.",
        ],
    },
    "orientacoes": {
        "titulo": "Minhas orientações",
        "itens": [
            "Pedidos de candidatura para responder, seus orientandos atuais e "
            "criação manual de orientação, num lugar só."
        ],
    },
    "pendentes": {
        "titulo": "Pedidos pendentes",
        "itens": [
            "Cada pedido espera sua resposta por até {prazo_dias} dias. Sem "
            "resposta, a candidatura passa para a próxima opção do aluno.",
            "Para recusar, a justificativa é obrigatória, e o aluno a vê.",
            "Aceitar cria o projeto de TCC I, se você tiver vaga: {limite_vagas} "
            "em TCC I por semestre, salvo exceção da coordenação.",
        ],
    },
    "orientandos": {
        "titulo": "Orientandos atuais",
        "itens": [
            "Abra a Linha do tempo de cada orientando para revisar o trabalho, "
            "agendar a banca e registrar o resultado.",
            "O estado do envio mostra se o aluno já mandou o trabalho e se a "
            "versão atual já foi aprovada.",
        ],
    },
    "criar_orientacao": {
        "titulo": "Criar nova orientação",
        "itens": [
            "Use quando o aluno já tem orientador definido fora do "
            "sistema, como em equivalência ou transferência.",
            "Escolha a etapa (TCC I ou TCC II), o aluno e, se quiser, um " "dos seus temas.",
            "Vale o mesmo limite de {limite_vagas} vagas por etapa no " "semestre.",
            "O aluno não pode ter outra orientação ativa na mesma " "etapa.",
        ],
    },
    "orientacoes_finalizadas": {
        "titulo": "Orientações finalizadas",
        "itens": [
            "Orientações encerradas: concluídas, reprovadas ou "
            "canceladas. Esta tela é só de consulta."
        ],
    },
    "banca_formulario": {
        "titulo": "Agendar ou editar banca",
        "itens": [
            "Só dá para agendar com o trabalho enviado e a versão atual " "aprovada por você.",
            "Informe data, hora, local e dois membros além de você. "
            "Membro externo entra só pelo nome, sem acesso ao sistema.",
            "O aluno e os membros professores recebem o aviso por e-mail, "
            "e a banca aparece no calendário público.",
        ],
    },
    "banca_resultado": {
        "titulo": "Registrar resultado",
        "itens": [
            "Registre uma nota e um resultado únicos da banca, decididos " "na apresentação.",
            "TCC I: Aprovado ou Reprovado. A ata sai na hora.",
            "TCC II: Aprovado, Aprovado com ressalvas ou Reprovado. Só "
            "Reprovado gera a ata na hora. Os outros esperam a Confirmação "
            "da correção.",
        ],
    },
    "correcoes": {
        "titulo": "Correções",
        "itens": [
            "Liste as correções pedidas pela banca. O aluno recebe um e-mail a " "cada item novo.",
            "Marque cada item como concluído. Todos precisam estar concluídos "
            "para confirmar a correção.",
        ],
    },
    "aprovar_projeto": {
        "titulo": "Confirmar correção",
        "itens": [
            "Informe a nota final e o parecer. Eles substituem o que a " "banca registrou.",
            "Exige o termo de publicação assinado pelo aluno. Com "
            "ressalvas, exige também todas as correções concluídas e a "
            "versão corrigida enviada depois da banca.",
            "Ao confirmar, a ata é gerada e vai para a SUGRAD.",
        ],
    },
    "confirmar_tema_tcc_ii": {
        "titulo": "Confirmar tema do TCC II",
        "itens": [
            "O TCC II criado automaticamente herda o tema do TCC I. "
            "Confirme o mesmo tema, troque por outro seu ou siga sem "
            "tema específico.",
            "Enquanto você não confirmar, o aluno não consegue " "enviar o trabalho.",
        ],
    },
    "pedir_ajuste": {
        "titulo": "Pedir ajuste",
        "itens": [
            "O comentário é obrigatório, e o aluno o recebe por e-mail.",
            "O aluno envia uma versão nova, que volta para a sua revisão.",
        ],
    },
    "painel_coordenacao": {
        "titulo": "Painel da coordenação",
        "itens": ["Convites, professores, alunos e coordenadores, num lugar " "só."],
    },
    "professores": {
        "titulo": "Professores",
        "itens": [
            "Promova um professor a coordenador ou revogue a coordenação. O "
            "sistema admite no máximo {limite_coordenadores} coordenadores.",
            "O último coordenador não pode remover o próprio acesso sem antes " "nomear outro.",
        ],
    },
    "alunos": {"titulo": "Alunos", "itens": ["Lista os alunos que ainda não concluíram o TCC II."]},
    "convites": {
        "titulo": "Convites enviados",
        "itens": [
            "Cada convite vale {validade_convite} dias. Enquanto a pessoa não "
            "usar o convite, você pode reenviá-lo, e o link anterior deixa de "
            "valer."
        ],
    },
    "convidar": {
        "titulo": "Convidar",
        "itens": [
            "Convide alunos e professores pelo e-mail. A pessoa recebe um link "
            "para criar a própria conta.",
            "O link vale {validade_convite} dias.",
        ],
    },
    "painel_orientacoes": {
        "titulo": "Painel de orientações",
        "itens": [
            "Visão geral das orientações, troca de orientador e " "exceções ao limite de vagas."
        ],
    },
    "projetos": {
        "titulo": "Projetos",
        "itens": [
            "Troque o orientador de um projeto quando necessário. O novo "
            "orientador precisa ter vaga na etapa."
        ],
    },
    "limites": {
        "titulo": "Limites concedidos",
        "itens": [
            "Exceções ativas ao limite de {limite_vagas} vagas.",
            "Revogar não desfaz projetos já criados, só trava o próximo aceite.",
        ],
    },
    "conceder_limite": {
        "titulo": "Conceder limite",
        "itens": [
            "A exceção só aumenta o limite, nunca reduz, e vale para um "
            "professor, uma etapa e o semestre atual.",
            "A justificativa é obrigatória, e fica registrado quem " "concedeu.",
        ],
    },
    "painel_sugrad": {
        "titulo": "Painel SUGRAD",
        "itens": [
            "Aprove a ata para concluir o TCC. Se for de um TCC I aprovado, "
            "o TCC II do aluno é criado automaticamente.",
            "Devolva com comentário quando houver algo a corrigir. O "
            "orientador reenvia a mesma ata.",
            "Ata de projeto reprovado: aprovar só confirma o recebimento, e "
            "o projeto continua reprovado.",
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
