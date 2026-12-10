"""Fase 8, correcao 4 (fornecedor trocado; Diego: "pode seguir"): o casamento ganhou a
regra `fornecedor_outro+preco+numero+descricao|+troca` (`match_rules._contrary_supplier`).
Refaz as regras do casamento (sem custo; a resposta do modelo guardada e relida sem pagar,
como na etapa) nas compras do recorte com algum preco que nao esta `casado`. Depois,
`atualizar --so publicar` republica.

    uv run python avulsos/fase8/refaz_fornecedor_outro.py           # so conta
    uv run python avulsos/fase8/refaz_fornecedor_outro.py --gravar
    uv run python avulsos/fase8/refaz_fornecedor_outro.py --gravar --com-regra   # so as compras que ja tem a ligacao nova

Depois de `--gravar`, rodar `marca_pulados_casar.py` (sem custo) antes de publicar: refazer
as regras tira o registro de "pulado" e os precos aparecem esperando o modelo.
"""
import sys

from rich.console import Console
from sqlalchemy import text

from pncp_collector.stages import StageContext, build_scope
from pncp_collector.stages.base import StageResult
from pncp_collector.stages.casar import CasarStage

context = StageContext(console=Console())
scope = build_scope(context)
stage = CasarStage(context)
keys = set(stage.compra_keys(scope))
with context.repository_factory() as repo:
    if "--com-regra" in sys.argv:
        found = set(repo.session.scalars(text("select distinct compra_key from item_matches where method like 'fornecedor_outro%'")))
    else:
        found = set(repo.session.scalars(text("select distinct compra_key from item_match_status where status <> 'casado'")))
    before = repo.session.execute(text("select count(*) from item_matches where method like 'fornecedor_outro%'")).scalar()
todo = sorted(keys & found)
print(f"compras do recorte: {len(keys)}; com preco nao casado: {len(todo)}; ligacoes fornecedor_outro antes: {before}")
if "--gravar" in sys.argv:
    result = StageResult()
    stage.rules(scope, todo, result)
    print(result.processed, result.details)
    with context.repository_factory() as repo:
        rows = repo.session.execute(text(
            """select m.method, m.kind, count(*) from item_matches m
                where m.method like 'fornecedor_outro%' group by 1, 2 order by 1, 2""")).all()
    for row in rows:
        print("  ", row)
