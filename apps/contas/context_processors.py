from apps.contas import permissions, services


def seletor_usuario_local(request):
    """Entrega à faixa "Ambiente local" (base.html) os usuários do seletor.

    Desligado (produção, ou `SELETOR_USUARIO_LOCAL = False`), devolve vazio
    sem tocar no banco: o template só desenha a faixa quando a chave existe.
    """
    if not permissions.seletor_usuario_local_ativo():
        return {}
    return {"seletor_usuario_local": services.usuarios_para_seletor_local()}
