import os

from django import template
from django.conf import settings
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def estatico_versionado(caminho):
    """URL de um arquivo estático com `?v=<data de modificação>` em
    desenvolvimento.

    O servidor de desenvolvimento entrega os estáticos sem `Cache-Control`
    (só `Last-Modified`), e o navegador reaproveitava o `orientasi.css`
    antigo depois de o Tailwind recompilar — o "?" da ajuda apareceu sem cor
    e embaixo do título (relato do usuário, 2026-11-26). Com a data na URL,
    cada recompilação muda o endereço. Fora de DEBUG devolve a URL comum: em
    produção o `collectstatic` já gera nomes com hash."""
    url = static(caminho)
    if not settings.DEBUG:
        return url
    arquivo = finders.find(caminho)
    if not arquivo:
        return url
    return f"{url}?v={int(os.path.getmtime(arquivo))}"
