"""Fase 8, entrega 7: copia de `avulsos/fase2/mede_atas.py` com pasta propria
(data/export/fase8/atas30), para repetir a medicao com 30 dias de amostra sem reaproveitar
as paginas de 05/12. Rodar com os 30 dias:

    uv run python avulsos/fase8/mede_atas_30d.py 2026-11-07 ... 2026-12-06

Original: quanto a busca por data de atualizacao perde, em tres dias de amostra.

Compara, para as atas e para os contratos, o que a busca por atualizacao devolve com o
que a varredura de hoje devolve na mesma janela:

- atas: varredura completa de UM dia de vigencia (todas as atas vigentes nesse dia, o
  que a varredura antiga faz 455 vezes). Dela saem as atas cuja `dataAtualizacaoGlobal`
  cai nos dias de amostra: e o que uma varredura completa enxergaria de novo nesses dias.
  A busca por atualizacao perde as que nao devolver.
- contratos: a busca por publicacao dos dias de amostra contra a busca por atualizacao.

A busca por atualizacao e feita duas vezes (antes e depois da varredura longa) e vai ate
hoje, porque um registro alterado de novo muda de dia: quem saiu de um dia de amostra tem
de aparecer num dia seguinte.

So leitura, API publica, sem custo. Retomavel: cada pagina vai para um arquivo em
data/export/fase2/ e o que ja esta la nao e buscado de novo.

    uv run python avulsos/fase2/mede_atas.py 2026-12-01 2026-12-02 2026-12-03
"""

from __future__ import annotations

import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from pncp_collector.client import ATAS_PATH, CONTRATOS_PATH, PNCPClient
from pncp_collector.config import Settings

OUT = Path("data/export/fase8/atas30")
KEEP = {
    "atas": ("numeroControlePNCPAta", "dataAtualizacaoGlobal", "dataAssinatura", "vigenciaInicio", "vigenciaFim", "cancelado"),
    "contratos": ("numeroControlePNCP", "dataAtualizacaoGlobal", "dataAssinatura", "dataPublicacaoPncp"),
}
WORKERS = 8
CALLS = {"n": 0}
PAGES: dict[str, int] = {}
LOCK = threading.Lock()


def get_page(client: PNCPClient, path: str, day: date, page: int) -> tuple[int, list[dict]]:
    """(total de paginas, registros) de uma pagina. A API leva uns 15 s por pagina de 500
    registros, entao as paginas de um dia sao pedidas em paralelo (WORKERS)."""
    stamp = day.strftime("%Y%m%d")
    response = client._get(path, {"dataInicial": stamp, "dataFinal": stamp, "pagina": page, "tamanhoPagina": 500})
    with LOCK:
        CALLS["n"] += 1
    if response is None:
        return 0, []
    payload = response.json()
    return payload.get("totalPaginas") or 1, payload.get("data") or []


def fetch(client: PNCPClient, name: str, kind: str, path: str, day: date) -> dict[str, dict]:
    """Todas as paginas de `path` no dia, guardadas em `<name>.jsonl` (uma linha por
    pagina: {"p": pagina, "r": registros}; as linhas antigas, so a lista, sao as
    primeiras paginas em ordem)."""
    target = OUT / f"{name}.jsonl"
    done_file = OUT / f"{name}.done"
    pages: dict[int, list[dict]] = {}
    if target.exists():
        for index, line in enumerate(line for line in target.read_text(encoding="utf-8").splitlines() if line.strip()):
            loaded = json.loads(line)
            if isinstance(loaded, list):
                pages[index + 1] = loaded
            else:
                pages[loaded["p"]] = loaded["r"]
    if not done_file.exists():
        with target.open("a", encoding="utf-8") as handle:

            def save(page: int) -> int:
                total, records = get_page(client, path, day, page)
                slim = [{key: record.get(key) for key in KEEP[kind]} for record in records]
                with LOCK:
                    handle.write(json.dumps({"p": page, "r": slim}, ensure_ascii=False) + "\n")
                    handle.flush()
                    pages[page] = slim
                    if len(pages) % 50 == 0:
                        print(f"  {name}: {len(pages)} paginas de {total}", flush=True)
                return total

            total = save(1)
            missing = [page for page in range(2, total + 1) if page not in pages]
            with ThreadPoolExecutor(max_workers=WORKERS) as pool:
                list(pool.map(save, missing))
        done_file.write_text(str(len(pages)), encoding="utf-8")
        print(f"  {name}: {len(pages)} paginas", flush=True)
    PAGES[name] = max(1, len(pages))
    identifier = KEEP[kind][0]
    return {record[identifier]: record for page in pages.values() for record in page}


def calls(prefix: str, suffix: str = "") -> int:
    """Chamadas (paginas) dos arquivos com esse comeco e esse fim de nome."""
    return sum(count for name, count in PAGES.items() if name.startswith(prefix) and name.endswith(suffix))


def day_of(value: object) -> str:
    return str(value or "")[:10]


def main(args: list[str]) -> None:
    sample = [date.fromisoformat(arg) for arg in args]
    today = date.today()
    update_days = [sample[0] + timedelta(days=offset) for offset in range((today - sample[0]).days + 1)]
    vigencia_day = sample[-1] + timedelta(days=1)
    OUT.mkdir(parents=True, exist_ok=True)
    # 300 s: as ultimas paginas de um dia de vigencia (perto da 970) nao respondem em 60 s
    config = Settings(page_size=500, timeout=300.0)
    report: dict[str, object] = {"sample": [d.isoformat() for d in sample], "vigencia_day": vigencia_day.isoformat()}

    with PNCPClient(config) as client:
        def updated(kind: str, path: str, round_name: str) -> dict[str, dict]:
            found: dict[str, dict] = {}
            for day in update_days:
                found.update(fetch(client, f"{kind}_atualizacao_{day:%Y%m%d}_{round_name}", kind, f"{path}/atualizacao", day))
            return found

        atas_updated = updated("atas", ATAS_PATH, "antes")
        contratos_updated = updated("contratos", CONTRATOS_PATH, "antes")

        published: dict[str, dict] = {}
        for day in sample:
            published.update(fetch(client, f"contratos_publicacao_{day:%Y%m%d}", "contratos", CONTRATOS_PATH, day))

        vigentes = fetch(client, f"atas_vigencia_{vigencia_day:%Y%m%d}", "atas", ATAS_PATH, vigencia_day)

        atas_updated.update(updated("atas", ATAS_PATH, "depois"))
        contratos_updated.update(updated("contratos", CONTRATOS_PATH, "depois"))

    report["chamadas"] = {
        "atas_por_atualizacao_dias_da_janela": calls("atas_atualizacao_", "_antes"),
        "contratos_por_atualizacao_dias_da_janela": calls("contratos_atualizacao_", "_antes"),
        "dias_da_janela": len(update_days),
        "contratos_por_publicacao_dias_de_amostra": calls("contratos_publicacao_"),
        "atas_um_dia_de_vigencia": calls("atas_vigencia_"),
    }

    wanted = {d.isoformat() for d in sample}
    for kind, complete, incremental in (("atas", vigentes, atas_updated), ("contratos", published, contratos_updated)):
        expected = {key: row for key, row in complete.items() if day_of(row["dataAtualizacaoGlobal"]) in wanted}
        lost = sorted(key for key in expected if key not in incremental)
        by_day: dict[str, list[int]] = {}
        for key, row in expected.items():
            counts = by_day.setdefault(day_of(row["dataAtualizacaoGlobal"]), [0, 0])
            counts[0] += 1
            counts[1] += key not in incremental
        report[kind] = {
            "varredura_completa_registros": len(complete),
            "esperados_nos_dias_de_amostra": len(expected),
            "perdidos": len(lost),
            "perda_pct": round(100.0 * len(lost) / len(expected), 3) if expected else None,
            "por_dia": {day: {"esperados": c[0], "perdidos": c[1]} for day, c in sorted(by_day.items())},
            "exemplos_perdidos": lost[:20],
            "atualizacao_registros": len(incremental),
            "so_na_atualizacao_nos_dias_de_amostra": sum(
                1 for key, row in incremental.items() if day_of(row["dataAtualizacaoGlobal"]) in wanted and key not in complete
            ),
        }
    (OUT / "medicao_atas.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main(sys.argv[1:])
