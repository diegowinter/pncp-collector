"""Fase 8, correcao 5: o casamento por lote passou a reconhecer o lote pelo numero "2.1"
e a ligar o lote de uma linha so a essa linha (`match_rules._match_lots`). Refaz as
regras do casamento (sem custo; a compra com resposta do modelo guardada e relida sem
pagar, como na etapa) nas compras do recorte cujos documentos tem linha com lote ou com
numero "N.M". Depois, `atualizar` republica.

    uv run python avulsos/fase8/refaz_lotes.py           # so conta
    uv run python avulsos/fase8/refaz_lotes.py --gravar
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
    found = set(repo.session.scalars(text(
        """
        select distinct coalesce(a.compra_key, c.compra_key)
          from file_extractions e
          left join atas a on e.documento_tipo = 'ata' and a.numero_controle_pncp_ata = e.documento_id
          left join contratos c on e.documento_tipo = 'contrato' and c.numero_controle_pncp = e.documento_id
         where e.status = 'ok' and exists (
               select 1 from jsonb_array_elements(e.items) i
                where nullif(i->>'lote', '') is not null or (i->>'n') ~ '^\\s*[0-9]{1,4}\\.[0-9]{1,3}\\s*$')
        """)))
todo = sorted(keys & found)
print(f"compras do recorte: {len(keys)}; com lote ou numero N.M: {len(todo)}")
if "--gravar" in sys.argv:
    result = StageResult()
    stage.rules(scope, todo, result)
    print(result.processed, result.details)
