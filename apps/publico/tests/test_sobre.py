"""Testes da página pública `/sobre/` — o que o sistema é, os quatro
fluxogramas de papel (Coordenação, Professor, Aluno, SUGRAD) e a ficha
técnica. Pública como o catálogo e o calendário: quem ainda não tem conta
precisa entender o sistema antes de ter uma, e a comunidade externa que só
consulta o catálogo pode nunca ter uma."""

import re

import django
import pytest
from django.urls import reverse


@pytest.mark.django_db
def test_a_pagina_e_publica(client):
    assert client.get(reverse("publico:sobre")).status_code == 200


@pytest.mark.django_db
def test_traz_os_quatro_fluxogramas(client):
    """Coordenação, Professor, Aluno e SUGRAD — os quatro papéis que o
    sistema conhece. O fluxograma da Coordenação não leva modificador de
    classe (é o acento padrão do componente); os outros três levam."""
    conteudo = client.get(reverse("publico:sobre")).content.decode()
    assert 'class="fluxograma"' in conteudo
    for papel in ("professor", "aluno", "sugrad"):
        assert f'class="fluxograma {papel}"' in conteudo


@pytest.mark.django_db
def test_o_link_esta_na_barra_de_navegacao(client):
    conteudo = client.get(reverse("publico:catalogo")).content.decode()
    assert reverse("publico:sobre") in conteudo


@pytest.mark.django_db
def test_a_stack_cita_a_versao_real_do_django(client):
    """Lida do próprio Django, e não de um número escrito à mão — uma
    página pública com a versão errada é pior que uma sem versão nenhuma,
    e ninguém lembra de voltar aqui no dia da atualização. Só maior.menor:
    o patch muda toda hora e não é o que a frase promete."""
    maior_menor = ".".join(django.get_version().split(".")[:2])
    conteudo = client.get(reverse("publico:sobre")).content.decode()
    assert f"Django {maior_menor}" in conteudo


@pytest.mark.django_db
def test_a_stack_cita_a_versao_real_do_python(client):
    """Mesmo motivo do teste do Django, do outro lado da mesma frase."""
    import sys

    conteudo = client.get(reverse("publico:sobre")).content.decode()
    assert f"Python {sys.version_info.major}.{sys.version_info.minor}" in conteudo


@pytest.mark.django_db
def test_a_pagina_credita_a_equipe(client):
    conteudo = client.get(reverse("publico:sobre")).content.decode()
    for nome in ("Cristiano Bertolini", "Evandro Preuss"):
        assert nome in conteudo, nome


@pytest.mark.django_db
def test_as_voltas_do_fluxograma_apontam_para_passos_que_existem(client):
    """ "volta ao passo N" é um número escrito à mão sobre uma lista
    numerada pelo `<ol>` — acrescentar ou remover um passo no meio desloca
    todos os seguintes, e a volta passa a apontar para o passo errado, em
    silêncio. Mesmo teste (e mesmo raciocínio) do sistema irmão IntegraSI,
    `apps/catalogo/tests/test_sobre.py`."""
    conteudo = client.get(reverse("publico:sobre")).content.decode()
    for fluxo in re.findall(r'<ol class="fluxograma[^"]*">(.*?)</ol>', conteudo, re.S):
        passos = re.findall(r"<h4>(.*?)</h4>", fluxo, re.S)
        for numero in re.findall(r"volta ao passo (\d+)", fluxo):
            assert (
                1 <= int(numero) <= len(passos)
            ), f"volta ao passo {numero}, mas o fluxo tem {len(passos)} passos"


@pytest.mark.django_db
def test_a_volta_do_professor_aponta_para_o_acompanhamento_do_envio(client):
    """Prova de conteúdo, não só de faixa: a volta do último passo do
    fluxo do Professor precisa apontar para "Acompanha o envio do
    trabalho" — não só para um número dentro do intervalo válido."""
    conteudo = client.get(reverse("publico:sobre")).content.decode()
    inicio = conteudo.index('<ol class="fluxograma professor">')
    fluxo = conteudo[inicio : conteudo.index("</ol>", inicio)]
    passos = re.findall(r"<h4>(.*?)</h4>", fluxo, re.S)
    voltas = re.findall(r"volta ao passo (\d+)", fluxo)
    assert voltas, "o fluxo do professor perdeu a volta"
    for numero in voltas:
        assert "envio do trabalho" in passos[int(numero) - 1].lower()


@pytest.mark.django_db
def test_a_volta_do_aluno_aponta_para_o_envio_do_texto(client):
    conteudo = client.get(reverse("publico:sobre")).content.decode()
    inicio = conteudo.index('<ol class="fluxograma aluno">')
    fluxo = conteudo[inicio : conteudo.index("</ol>", inicio)]
    passos = re.findall(r"<h4>(.*?)</h4>", fluxo, re.S)
    voltas = re.findall(r"volta ao passo (\d+)", fluxo)
    assert voltas, "o fluxo do aluno perdeu a volta"
    for numero in voltas:
        assert "trabalha e envia" in passos[int(numero) - 1].lower()


@pytest.mark.django_db
def test_o_fluxo_da_sugrad_nao_promete_um_tcc_iii(client):
    """CLAUDE.md, Bloco F: aprovar a ata de um TCC II termina o ciclo do
    aluno — nenhum "TCC III" é criado. A página pública não pode prometer
    o oposto."""
    conteudo = client.get(reverse("publico:sobre")).content.decode()
    inicio = conteudo.index('<ol class="fluxograma sugrad">')
    fluxo = conteudo[inicio : conteudo.index("</ol>", inicio)].lower()
    assert 'nenhum "tcc iii" é criado' in fluxo, fluxo


# --- Página em dia com o sistema (revisão do usuário, 2026-11-26) ------------
#
# A página descrevia o desenho de antes de 2026-09-24 (sem resultado
# "Aprovado" direto, sem revisão da versão antes da banca, termo "depois do
# checklist", candidatura com "orientação em aberto", HTMX que nenhuma tela
# usa). Cada teste abaixo trava um desses pontos.


def _pagina(client):
    return client.get(reverse("publico:sobre")).content.decode()


def _fluxo(conteudo, papel):
    inicio = conteudo.index(f'<ol class="fluxograma {papel}">')
    return conteudo[inicio : conteudo.index("</ol>", inicio)]


def _passos(fluxo):
    return [p.lower() for p in re.findall(r"<h4>(.*?)</h4>", fluxo, re.S)]


@pytest.mark.django_db
def test_professor_revisa_a_versao_antes_de_agendar_a_banca(client):
    fluxo = _fluxo(_pagina(client), "professor")
    passos = _passos(fluxo)
    revisa = next(i for i, p in enumerate(passos) if "revisa a versão" in p)
    agenda = next(i for i, p in enumerate(passos) if "agenda a banca" in p)
    assert revisa < agenda
    assert "Aprovar versão" in fluxo and "Pedir ajuste" in fluxo


@pytest.mark.django_db
@pytest.mark.parametrize("papel", ["professor", "aluno"])
def test_resultado_da_banca_tem_aprovado_direto(client, papel):
    fluxo = _fluxo(_pagina(client), papel)
    rotulos = re.findall(r'<span class="ramo-rotulo">(.*?)</span>', fluxo)
    assert {"Aprovado", "Aprovado com ressalvas", "Reprovado"} <= set(rotulos), rotulos


@pytest.mark.django_db
def test_confirmacao_da_correcao_e_so_do_tcc_ii(client):
    fluxo = _fluxo(_pagina(client), "professor").lower()
    assert "no tcc i, a ata sai na hora" in fluxo
    assert "confirma o tema" in fluxo


@pytest.mark.django_db
def test_candidatura_e_por_tema_um_por_professor(client):
    conteudo = _pagina(client)
    assert "orientação em aberto" not in conteudo
    assert "um tema por professor" in _fluxo(conteudo, "aluno")


@pytest.mark.django_db
def test_termo_nao_depende_do_checklist(client):
    fluxo = _fluxo(_pagina(client), "aluno").lower()
    assert "depois que o orientador concluir o checklist" not in fluxo
    assert "termo de publicação" in fluxo


@pytest.mark.django_db
def test_sugrad_recebe_ata_de_reprovado_sem_concluir_o_projeto(client):
    fluxo = _fluxo(_pagina(client), "sugrad").lower()
    assert "confirma o recebimento" in fluxo
    assert "continua reprovado" in fluxo


@pytest.mark.django_db
def test_textos_gerais_em_dia(client):
    conteudo = _pagina(client)
    assert "Toda defesa gera uma ata" in conteudo
    assert "Todo TCC II concluído" in conteudo
    assert "HTMX" not in conteudo
    assert "três abas" in conteudo
