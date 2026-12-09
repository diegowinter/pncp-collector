"""Fase 8, item 7: os itens que o conferidor trata como "generico da classe" em cada
categoria ativa, e se o NOME e o da classe. So leitura.

    uv run python avulsos/fase8/genericos_familia.py
"""
from datetime import date

from rich.console import Console

from pncp_collector import categories as category_files
from pncp_collector import code_rules
from pncp_collector.attribute_rules import plain
from pncp_collector.publish import load_families
from pncp_collector.stages import StageContext

context = StageContext(console=Console())
cats = category_files.load()
with context.repository_factory() as repo:
    families = load_families(repo, cats, ["viatura", "arma_nao_letal", "drone_rpas", "camera_corporal"], date.today().year)
for name, family in families.items():
    print(f"\n== {name}: {len(family.profiles)} itens; atributos {family.rules.names}")
    for cls, p in sorted(family._generic.items()):
        nome = code_rules.item_fields(p.item.description).get("nome", "")
        same = plain(nome) in plain(p.item.class_name) or plain(p.item.class_name) in plain(nome)
        print(f"  {cls} {p.item.class_name!r}: {p.item.code} {p.item.description[:80]!r}{'' if same else '  <-- NOME diferente da classe'}")
    print("  tipos:", [(t.name, t.classes) for t in family.rules.types][:40])
