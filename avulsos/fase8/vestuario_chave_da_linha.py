"""Fase 8, vestuario: para algumas linhas do piloto (ids P...), mostra a chave da decisao que
a linha usa e a decisao gravada nessa chave. So leitura.

    uv run python avulsos/fase8/vestuario_chave_da_linha.py P026 P027 P031 P007
"""
import sys
from pathlib import Path

from rich.console import Console
from sqlalchemy import text

from pncp_collector.category_rules import read_csv
from pncp_collector.stages import Scope, StageContext
from pncp_collector.stages.publicar import PublicarStage

NAME = "vestuario_operacional"
wanted = set(sys.argv[1:])
lines = [line for line in read_csv(Path(f"data/export/categorias/{NAME}/linhas_conferencia.csv").read_text(encoding="utf-8"))
         if line["id"] in wanted]
context = StageContext(console=Console(quiet=True))
with context.repository_factory() as repo:
    row = repo.category_row(NAME)
    keys = tuple(row.progress["piloto"]["compra_keys"])
    threshold = repo.interest_threshold(context.config.item_interest_threshold)
    outcomes = PublicarStage(context).outcomes(repo, Scope((NAME,), threshold, keys))
    by_key = {o.price.key: o for o in outcomes if o.row}
    for line in lines:
        o = by_key[(line["compra_key"], int(line["numero_item"]), int(line["sequencial_resultado"]))]
        dk = o.row.get("description_key")
        print(f"\n{line['id']} chave={dk}")
        for r in repo.session.execute(text(
                "select category, decided_by, scope_final, source_text, note, left(descricao, 60), left(descricao_especifica, 100) "
                "from description_decisions where description_key = :k"), {"k": dk}).all():
            print("  ", r)
