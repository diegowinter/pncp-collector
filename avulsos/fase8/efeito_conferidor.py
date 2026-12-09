"""Fase 8, item 7: efeito das regras novas do conferidor de codigo (peso, motores e asa no
drone; alcance, efeito e generico bloqueado no nao letal) sobre as linhas publicadas de
agora, sem gravar. Refaz `Family.choose` como `publish_rules._checked_code` e compara com
o codigo publicado; cruza com os vereditos da conferencia (B2, B3, pilotos). So leitura.

    uv run python avulsos/fase8/efeito_conferidor.py [categoria ...]
"""
import sys
from collections import Counter
from dataclasses import replace
from datetime import date

from rich.console import Console
from sqlalchemy import text

from pncp_collector import categories as category_files
from pncp_collector import code_rules
from pncp_collector.publish import load_families
from pncp_collector.stages import StageContext

names = sys.argv[1:] or ["arma_nao_letal", "drone_rpas", "viatura", "camera_corporal"]
context = StageContext(console=Console())
cats = category_files.load()
with context.repository_factory() as repo:
    families = load_families(repo, cats, names, date.today().year)
    rows = repo.session.execute(text(
        """
        select r.category, r.compra_key, r.numero_item, r.sequencial_resultado, r.codigo_catalogo,
               r.descricao_especifica, i.descricao, d.item_code, r.codigo_atribuido_por,
               (select string_agg(v.audit || ':' || coalesce(v.codigo, ''), ' ') from audit_verdicts v
                 where v.compra_key = r.compra_key and v.numero_item = r.numero_item
                   and v.sequencial_resultado = r.sequencial_resultado
                   and (v.audit in ('B2', 'B3') or v.audit like 'piloto:%')) verdicts
          from export_rows r
          join description_decisions d on d.description_key = r.description_key
          left join itens i on i.compra_key = r.compra_key and i.numero_item = r.numero_item
         where r.category = any(:n)
        """), {"n": names}).all()

NEW_ATTRS = {"peso", "motores", "asa", "alcance", "efeito"}
olds = {
    cat: code_rules.Family(
        [p.item for p in family.profiles.values()],
        replace(family.rules, names=tuple(n for n in family.rules.names if n not in NEW_ATTRS), blocked=frozenset()),
    )
    for cat, family in families.items()
}


def code_of(family, specific, proposed, pncp):
    choice = family.choose(specific, proposed, (pncp,))
    return choice, (choice.item.code if choice.how in (code_rules.KEPT, code_rules.GENERIC) and choice.item else proposed)


changed = Counter()
by_verdict = Counter()
samples = []
for cat, ck, n, seq, published, specific, pncp, proposed, by, verdicts in rows:
    family = families.get(cat)
    if family is None or proposed is None:
        continue
    choice, new = code_of(family, specific, proposed, pncp)
    _, old = code_of(olds[cat], specific, proposed, pncp)
    if new == old:
        continue
    changed[(cat, ",".join(choice.dropped) or choice.how)] += 1
    verdict = (verdicts or "").split(":")[-1] if verdicts else "sem_veredito"
    by_verdict[(cat, verdict)] += 1
    if len(samples) < 400:
        samples.append((cat, verdict, old, new, choice.dropped, (specific or "")[:140]))

print("linhas lidas", len(rows))
print("mudam de codigo (categoria, motivo):", dict(changed.most_common()))
print("das que mudam, veredito da conferencia:", dict(by_verdict.most_common()))
for s in samples:
    if s[1] != "sem_veredito" or "--todas" in sys.argv:
        print(s)
print("\namostra sem veredito:")
for s in [s for s in samples if s[1] == "sem_veredito"][:40]:
    print(s)
