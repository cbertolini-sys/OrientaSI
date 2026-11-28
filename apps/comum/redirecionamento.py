from django.utils.http import url_has_allowed_host_and_scheme


def destino_seguro(request, destino, padrao, prefixo=None):
    """`destino` se for um endereço deste site (mesmo host, e https quando a
    requisição é https), senão `padrao`. Com `prefixo`, o caminho também
    precisa ser exatamente esse (ex.: só o próprio painel). Mesma checagem
    que o LoginView do Django faz no `next`; fonte única para os campos de
    "volta para onde estava" (`next` do seletor local, `voltar` do painel
    da coordenação), que antes tinham cada um a sua cópia."""
    if not url_has_allowed_host_and_scheme(
        destino, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return padrao
    if prefixo is not None and destino.split("?", 1)[0] != prefixo:
        return padrao
    return destino
