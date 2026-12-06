"""Fase 2, entrega 2: a API de consulta tem busca por data de atualizacao?

Uma chamada pequena por caminho e por dia; imprime status, total de registros, total de
paginas e os campos de data do primeiro registro. So leitura, API publica, sem custo.

    uv run python avulsos/fase2/sonda_api.py 20261201 20261202 20261203
"""

import sys
import time

import httpx

BASE = "https://pncp.gov.br/api/consulta/v1"
PATHS = ("/atas", "/atas/atualizacao", "/contratos", "/contratos/atualizacao")


def main(days: list[str]) -> None:
    with httpx.Client(timeout=120, headers={"accept": "*/*", "User-Agent": "pncp-collector/0.1"}) as client:
        for path in PATHS:
            for day in days:
                params = {"dataInicial": day, "dataFinal": day, "pagina": 1, "tamanhoPagina": 10}
                for attempt in range(6):
                    response = client.get(BASE + path, params=params)
                    if response.status_code not in (429, 500, 502, 503, 504):
                        break
                    time.sleep(5 * (attempt + 1))
                line = f"{path:24} {day} http={response.status_code}"
                if response.status_code == 200:
                    body = response.json()
                    first = (body.get("data") or [{}])[0]
                    dates = {k: str(v)[:19] for k, v in first.items() if k.lower().startswith(("data", "vigencia"))}
                    line += f" registros={body.get('totalRegistros')} paginas={body.get('totalPaginas')} {dates}"
                else:
                    line += f" {response.text[:200]!r}"
                print(line, flush=True)
                time.sleep(1)


if __name__ == "__main__":
    main(sys.argv[1:])
