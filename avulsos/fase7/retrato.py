"""Fase 7: retrato do banco antes de mexer (so leitura).

    uv run python avulsos/fase7/retrato.py
"""
import json
from pathlib import Path

from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

QUERIES = {
    "categories": "select name, status, activated_at from categories order by name",
    "previsao por categoria": "select predicted_category, count(*), count(*) filter (where predicted_interest >= 0.5) from itens group by 1 order by 2 desc",
    "modelos em itens": "select predicted_model, count(*) from itens group by 1 order by 2 desc",
    "rotulos por categoria": "select label_category, label_status, count(*) from item_labels group by 1, 2 order by 3 desc",
    "rotulos por modelo": "select label_model, count(*), max(labeled_at) from item_labels group by 1 order by 2 desc",
    "export_rows por categoria": "select category, count(*) from export_rows group by 1 order by 2 desc",
    "audit": "select audit, count(*) from audit_verdicts group by 1",
    "precos validos por categoria prevista": """
        select i.predicted_category, i.predicted_scope, count(distinct i.compra_key) compras, count(*) precos
          from itens i join itens_resultados r on r.compra_key = i.compra_key and r.numero_item = i.numero_item and r.is_valid
         where i.predicted_interest >= 0.5 and i.predicted_category in ('drone_rpas', 'protecao_balistica', 'camera_corporal', 'bicicleta', 'arma_fogo', 'municao')
         group by 1, 2 order by 1, 4 desc""",
    "settings": "select * from settings",
    "ultimos treinos": "select id, dataset, started_at, stats->>'model_id' from collection_runs where dataset in ('treino_itens', 'treino_escopo', 'previsao_itens') order by id desc limit 8",
}


def main():
    out = {}
    with build_engine(settings).connect() as conn:
        for name, sql in QUERIES.items():
            rows = [[str(v) for v in row] for row in conn.execute(text(sql))]
            out[name] = rows
            print(f"\n== {name}")
            for row in rows:
                print("  ", " | ".join(row))
    folder = Path("data/export/fase7")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "retrato_antes.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for name in ("item_classifier.json", "scope_classifier.json"):
        path = Path(settings.models_dir) / name
        if path.exists():
            meta = json.loads(path.read_text(encoding="utf-8"))
            print(f"\n== {name}:", {k: meta.get(k) for k in ("model_id", "rows_total", "rows_train")}, (meta.get("validation") or {}).get("accuracy"))


if __name__ == "__main__":
    main()
