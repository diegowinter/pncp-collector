"""Fase 2: a comparacao "capa igual a gravada" funciona com dado de verdade?

Busca um dia antigo pela data de atualizacao (registros que o banco ja tem e que nao
mudaram desde entao) e conta quantos chegam identicos ao `raw` gravado. Se quase tudo
desse "alterada", a coleta incremental reabriria o banco inteiro sem motivo. So leitura.

    uv run python avulsos/fase2/confere_igual.py 2026-09-22
"""

from __future__ import annotations

import sys
from collections import Counter
from datetime import date

from pncp_collector.client import PNCPClient
from pncp_collector.config import settings
from pncp_collector.db import build_engine, build_session_factory, stored_capas
from pncp_collector.filters import check_record
from pncp_collector.pipeline import DELTAS


def main(day: date, max_pages: int = 6) -> None:
    sessions = build_session_factory(build_engine(settings))
    with PNCPClient(settings) as client, sessions() as session:
        for spec in DELTAS.values():
            counts: Counter = Counter()
            keys: Counter = Counter()
            for page, total, raws in getattr(client, spec.fetch)(day, 1):
                records = {r[spec.fields.identifier]: r for r in map(spec.normalize, raws) if r.get(spec.fields.identifier)}
                stored = stored_capas(session, spec.model, list(records))
                for identifier, record in records.items():
                    discard, _ = check_record(record, spec.fields, settings, date.today())
                    if identifier not in stored:
                        counts[f"fora do banco ({discard or 'entraria'})"] += 1
                    elif stored[identifier] == record["raw"]:
                        counts["igual"] += 1
                    else:
                        counts["diferente"] += 1
                        old, new = stored[identifier], record["raw"]
                        for key in sorted(set(old) | set(new)):
                            if old.get(key) != new.get(key):
                                keys[key] += 1
                                if keys[key] <= 2:
                                    print(f"    {identifier} {key}: {old.get(key)!r} -> {new.get(key)!r}")
                if page >= max_pages:
                    break
            print(f"{spec.dataset} {day}: {dict(counts)} (paginas lidas: {min(page, max_pages)} de {total})")
            print(f"  campos que mudaram: {dict(keys.most_common(12))}")


if __name__ == "__main__":
    main(date.fromisoformat(sys.argv[1]))
