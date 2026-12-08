"""Fase 5: o que a etapa `publicar` gravaria agora, sem gravar (so leitura)."""
from collections import Counter

from rich.console import Console

from pncp_collector.stages import StageContext, build_scope
from pncp_collector.stages.publicar import PublicarStage

context = StageContext(console=Console(quiet=True))
scope = build_scope(context)
stage = PublicarStage(context)
with context.repository_factory() as repo:
    outcomes = stage.outcomes(repo, scope)
    print(stage._sync(repo, outcomes, dry_run=True))
counts = Counter((o.stage, o.status, o.reason) for o in outcomes)
for key, count in counts.most_common(14):
    print(count, key)
