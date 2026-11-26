from django.conf import settings
from django.core.exceptions import PermissionDenied

from apps.contas.models import Usuario


def garante(condicao, mensagem):
    if not condicao:
        raise PermissionDenied(mensagem)


def pode_convidar(usuario):
    return bool(usuario and usuario.is_authenticated and usuario.is_coordenador)


def pode_promover(usuario):
    return pode_convidar(usuario)


def e_sugrad(usuario):
    return bool(usuario and usuario.is_authenticated and usuario.papel == Usuario.SUGRAD)


def seletor_usuario_local_ativo():
    """O seletor de usuário do ambiente local (login sem senha) só vale com a
    opção ligada E fora de produção — duas travas independentes, para que
    ligar `SELETOR_USUARIO_LOCAL` por engano em produção não abra nada."""
    return bool(getattr(settings, "SELETOR_USUARIO_LOCAL", False)) and (
        settings.AMBIENTE != "producao"
    )
