"""Junta todas as decisoes do passo 1 (piloto, regra e lotes) num dicionario por id.
O piloto rodou antes das regras finais: aqui ele e ajustado a elas."""
import csv
import json
import re
from pathlib import Path

OUT = Path(__file__).parent
# regras fixadas depois do piloto (motivo/tipo que o piloto escreveu -> fora)
PILOT_OUT = re.compile(r"leil[aã]o|venda|usado com placa|PNCP .* mas PDF|airsoft|\bBB\b|descri\S+ vaga|descri\S+ gen[eé]rica", re.I)


def load() -> dict[str, dict]:
    out: dict[str, dict] = {}
    files = sorted(OUT.glob("decisoes_*.csv"))
    for path in files:
        if path.name.startswith("decisoes_rw_"):
            continue  # retrabalho: lido por retrabalho_aplica, por preco
        pilot = path.name in ("decisoes_viatura_001.csv", "decisoes_nao_letal_001.csv")
        for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"):
            r = {k: (v or "").strip() for k, v in r.items() if k}
            r["source"] = "regra" if path.name == "decisoes_regra.csv" else "subagente"
            if pilot and r["decisao"] != "fora" and PILOT_OUT.search(f"{r['tipo']} {r['motivo']}"):
                r.update(decisao="fora", codigo="", confianca="", motivo=f"regra final: {r['motivo']}"[:80])
            out[r["id"]] = r
    return out


def descriptions() -> dict[str, dict]:
    return {r["id"]: r for r in json.loads((OUT / "descricoes.json").read_text(encoding="utf-8"))}


if __name__ == "__main__":
    from collections import Counter

    dec, desc = load(), descriptions()
    print("descricoes:", len(desc), "| com decisao:", len(dec), "| sem decisao:", len(set(desc) - set(dec)))
    print(Counter((desc[i]["group"], d["decisao"], d["source"]) for i, d in dec.items() if i in desc))
    print("precos dentro:", sum(desc[i]["n"] for i, d in dec.items() if i in desc and d["decisao"] != "fora"))
