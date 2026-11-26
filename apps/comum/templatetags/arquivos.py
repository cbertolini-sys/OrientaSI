from pathlib import Path

from django import template

register = template.Library()


@register.filter
def extensao(nome):
    """Extensão de um arquivo em minúsculas, com o ponto (".odt").

    Existe porque `models.py` só guarda campos/Meta/__str__ (CLAUDE.md,
    regra 4) — o link "Ver editável (.odt)" da linha do tempo precisa da
    extensão do `Submissao.editavel` sem um método no model.
    """
    return Path(str(nome or "")).suffix.lower()
