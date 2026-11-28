from django import template

from apps.comum.ajuda import itens_de_ajuda
from apps.contas.models import Usuario

register = template.Library()

PERFIL_POR_PAPEL = {Usuario.ALUNO: "aluno", Usuario.SUGRAD: "sugrad"}


def _perfil(usuario, projeto):
    """Perfil do texto de ajuda. Com `projeto` (Linha do tempo), quem vê é o
    aluno ou o orientador DAQUELE projeto, ou ninguém em particular (cai no
    `padrao`, que é o texto da coordenação): coordenador também é professor,
    mas não orienta todo projeto. `projeto` também pode ser uma coleção
    qualquer (lista, tupla, queryset; o título da Linha do tempo cobre TCC I
    e TCC II, que podem ter orientadores diferentes): vale ser aluno ou
    orientador de qualquer um. Compara só ids, sem carregar `aluno` nem
    `orientador`. Sem projeto, vale o papel."""
    pk = getattr(usuario, "pk", None)
    um_so = projeto is None or hasattr(projeto, "aluno_id")
    projetos = [p for p in ([projeto] if um_so else projeto) if p]
    if projetos:
        if any(pk == p.aluno_id for p in projetos):
            return "aluno"
        return "orientador" if any(pk == p.orientador_id for p in projetos) else "padrao"
    return PERFIL_POR_PAPEL.get(getattr(usuario, "papel", None), "professor")


@register.inclusion_tag("comum/_ajuda.html", takes_context=True)
def ajuda(context, chave, projeto=None):
    """Botão "?" + balão com as regras do card `chave` (apps/comum/ajuda.py)."""
    titulo, itens = itens_de_ajuda(chave, _perfil(context.get("user"), projeto))
    return {"chave": chave, "titulo": titulo, "itens": itens}
