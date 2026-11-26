from django import template

from apps.comum.ajuda import itens_de_ajuda

register = template.Library()


def _perfil_do_usuario(usuario):
    papel = getattr(usuario, "papel", None)
    if papel == "ALUNO":
        return "aluno"
    if papel == "SUGRAD":
        return "sugrad"
    return "professor"


@register.inclusion_tag("comum/_ajuda.html", takes_context=True)
def ajuda(context, chave, perfil=None):
    """Botão "?" + balão com as regras do card `chave` (apps/comum/ajuda.py).

    `perfil` explícito vence o papel do usuário: a Linha do tempo passa
    "aluno"/"orientador", porque coordenador também é professor, mas não
    orienta todo projeto (sem perfil, cai no texto `padrao`)."""
    titulo, itens = itens_de_ajuda(chave, perfil or _perfil_do_usuario(context.get("user")))
    return {"chave": chave, "titulo": titulo, "itens": itens}
