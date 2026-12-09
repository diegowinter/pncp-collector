"""Fase 8, item 7: o que o conferidor le de alcance e de tipo nas linhas de nao letal que
mudariam de codigo por alcance. So leitura.

    uv run python avulsos/fase8/olha_alcance.py
"""
from datetime import date

from rich.console import Console
from sqlalchemy import text

from pncp_collector import categories as category_files
from pncp_collector import code_rules
from pncp_collector.attribute_rules import plain
from pncp_collector.publish import load_families
from pncp_collector.stages import StageContext

context = StageContext(console=Console())
with context.repository_factory() as repo:
    family = load_families(repo, category_files.load(), ["arma_nao_letal"], date.today().year)["arma_nao_letal"]
    rows = repo.session.execute(text(
        """select distinct r.descricao_especifica, d.item_code, i.descricao from export_rows r
             join description_decisions d on d.description_key = r.description_key
             left join itens i on i.compra_key = r.compra_key and i.numero_item = r.numero_item
            where r.category = 'arma_nao_letal'""")).all()
seen = set()
for specific, code, pncp in rows:
    choice = family.choose(specific, code, (pncp,))
    if "alcance" not in choice.dropped or (specific, code) in seen:
        continue
    seen.add((specific, code))
    item = family.profiles[code].item
    print(f"\n{code} -> {choice.item.code if choice.item else None} ({choice.how}, tipo {choice.kind})")
    print("  CAT :", item.description[:200], "|", code_rules.ATTRIBUTES["alcance"].extract(plain(item.description)))
    t = plain(specific)
    print("  DESC:", code_rules.ATTRIBUTES["alcance"].extract(t), "|", [t[max(0, m.start() - 20): m.end() + 60] for m in __import__("re").finditer("alcance|energizad| m\\b", t)][:4])
    if choice.kind == "dispositivo_eletrico":
        print("  TEXTO:", specific[:600])
