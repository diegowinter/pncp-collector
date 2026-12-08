"""Fase 6, entrega 8: mede a escolha do codigo por modelo (Gemini em lote, com o catalogo
da familia na frente) nas descricoes das linhas da auditoria B, contra o piso (o codigo
que a linha tinha) e o conferidor de atributos.

  python avulsos/fase6/mede_modelo.py --montar     monta os pedidos e estima o custo (sem rede)
  python avulsos/fase6/mede_modelo.py --enviar     PAGO: envia o lote, se couber no teto do dia
  python avulsos/fase6/mede_modelo.py --recolher   baixa a resposta (se voltou) e mede

Respeita o teto de gasto de `settings`: o envio registra uma rodada `etapa:codificar` em
`collection_runs` com o custo estimado, como as etapas fazem. Arquivos em
data/export/fase6/medicao/. Rode antes `avulsos/fase6/despeja.py`.
"""
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console

from pncp_collector import categories as category_files
from pncp_collector import code_prompt, code_rules
from pncp_collector.file_rules import GEMINI_PRICES_USD_PER_MTOK, BATCH_PRICE_FACTOR, extraction_cost_usd
from pncp_collector.item_rules import normalize_descricao

SOURCE = Path("data/export/fase6")
OUT = SOURCE / "medicao"
OUT.mkdir(parents=True, exist_ok=True)
STOP_USD = 1.0  # combinado com o Diego em 2026-12-08: cerca de US$ 0,40; nao envia acima de 1
#: segunda medicao (modelo mais forte), combinada no mesmo dia: cerca de US$ 1,50
STOP_BY_MODEL = {"gemini-3.6-flash": 1.8}
CATEGORIES = ("viatura", "arma_nao_letal")
load = lambda name: [json.loads(line) for line in (SOURCE / name).open(encoding="utf-8")]


def families():
    cats = category_files.load()
    catalog = load("catalogo.jsonl")
    out = {}
    for name in CATEGORIES:
        classes = set(category_files.family_classes(cats[name]))
        items = {c["codigo"]: code_rules.CatalogItem(c["codigo"], c["class_code"], c["class_name"], c["descricao"], c["tipo"]) for c in catalog if (c["tipo"], c["class_code"]) in classes}
        out[name] = code_rules.Family(items.values(), category_files.code_rules_for(cats[name], 2026))
    return out


def sample():
    """Uma linha por descricao especifica distinta das linhas de B com texto e codigo
    julgado: (categoria, descricao, [linhas de B])."""
    groups = {}
    for row in load("b.jsonl"):
        if row["category"] in CATEGORIES and row["descricao_especifica"] and row["cat_desc"]:
            groups.setdefault((row["category"], normalize_descricao(row["descricao_especifica"])), []).append(row)
    return [(category, rows[0]["descricao_especifica"], rows) for (category, _), rows in sorted(groups.items())]


def build():
    fams = families()
    requests, keymap = [], {}
    for category in CATEGORIES:
        family = fams[category]
        catalog = code_prompt.catalog_text([p.item for p in family.profiles.values()], family.rules.blocked)
        rows = [s for s in sample() if s[0] == category]
        for number, chunk in enumerate(code_prompt.chunks(rows)):
            key = f"{category}-{number}"
            requests.append((key, code_prompt.build_prompt(catalog, [(n, text) for n, (_, text, _) in enumerate(chunk)]), len(chunk)))
            keymap[key] = [{"category": category, "descricao": text, "rows": [r["row_id"] for r in rows_b]} for _, text, rows_b in chunk]
    return requests, keymap


def estimate(requests, model):
    prices = GEMINI_PRICES_USD_PER_MTOK[model]
    tokens_in = sum(len(prompt) for _, prompt, _ in requests) / 2.35  # medido em 2026-12-08: 2,35 caracteres por token (a conta com 3,2 deu US$ 0,45 e o real foi 0,60)
    tokens_out = sum(n for _, _, n in requests) * code_prompt.OUTPUT_TOKENS_EACH
    return tokens_in, tokens_out, (tokens_in * prices[0] + tokens_out * prices[1]) / 1e6 * BATCH_PRICE_FACTOR


def context():
    from pncp_collector.stages import StageContext

    return StageContext(console=Console(quiet=True))


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--montar"
    ctx = context()
    model = ctx.config.gemini_model
    if "--modelo" in sys.argv:
        model = sys.argv[sys.argv.index("--modelo") + 1]
        ctx.config = ctx.config.model_copy(update={"gemini_model": model})
    suffix = "" if "--modelo" not in sys.argv else "_" + model
    stop = STOP_BY_MODEL.get(model, STOP_USD)
    requests, keymap = build()
    tokens_in, tokens_out, cost = estimate(requests, model)
    print(f"descricoes: {sum(n for _, _, n in requests)}; pedidos: {len(requests)}; modelo: {model}")
    print(f"tokens estimados: {tokens_in / 1e6:.2f} milhao de entrada, {tokens_out / 1e3:.0f} mil de saida; custo estimado em lote: US$ {cost:.2f}")
    (OUT / "chaves.json").write_text(json.dumps(keymap, ensure_ascii=False), encoding="utf-8")
    (OUT / "exemplo_pedido.txt").write_text(requests[-1][1], encoding="utf-8")
    if mode == "--montar":
        return
    state_path = OUT / f"lote{suffix}.json"
    if mode == "--enviar":
        if state_path.exists():
            sys.exit(f"ja ha um lote enviado ({state_path}): use --recolher")
        if cost > stop:
            sys.exit(f"estimativa de US$ {cost:.2f} acima do combinado (US$ {stop:.2f}): nao enviado")
        from pncp_collector.files import ItemExtractor
        from pncp_collector.stage_db import STAGE_RUN_PREFIX

        with ctx.repository_factory() as repo:
            day_limit, month_limit = repo.budget_limits(ctx.config.budget_usd_day, ctx.config.budget_usd_month)
            now = datetime.now(timezone.utc).astimezone()
            spent_day = repo.spent_usd(now.replace(hour=0, minute=0, second=0, microsecond=0))
            spent_month = repo.spent_usd(now.replace(day=1, hour=0, minute=0, second=0, microsecond=0))
            room = min(day_limit - spent_day, month_limit - spent_month)
            print(f"teto: US$ {day_limit:g} por dia (gasto {spent_day:.2f}), US$ {month_limit:g} por mes (gasto {spent_month:.2f})")
            if cost > room:
                sys.exit(f"nao cabe no teto (sobra US$ {max(room, 0):.2f}): nao enviado")
            jsonl = OUT / f"pedidos{suffix}.jsonl"
            with ItemExtractor._default_client(ctx.config) as client:
                with jsonl.open("w", encoding="utf-8") as fh:
                    for key, prompt, n in requests:
                        body = client.batch_text_request(prompt, code_prompt.SCHEMA, max(512, n * code_prompt.OUTPUT_TOKENS_EACH * 4))
                        fh.write(json.dumps({"key": key, "request": body}) + "\n")
                display = f"pncp-fase6-medicao-{now:%Y%m%dT%H%M%S}"
                name = client.create_batch(client.upload_jsonl(jsonl, display), display)
            run_id = repo.start_run(f"{STAGE_RUN_PREFIX}codificar")
            repo.finish_run(run_id, {"cost_usd": round(cost, 4), "processed": 0, "details": {"medicao_fase6": name, "requests": len(requests)}})
        state_path.write_text(json.dumps({"batch": name, "model": model, "estimated_usd": cost, "sent_at": now.isoformat()}), encoding="utf-8")
        print("enviado:", name)
        return
    if mode == "--recolher":
        from pncp_collector.files import ItemExtractor

        state = json.loads(state_path.read_text(encoding="utf-8"))
        with ItemExtractor._default_client(ctx.config) as client:
            batch = client.get_batch(state["batch"])
            print("lote:", batch.state)
            if not batch.succeeded:
                sys.exit(batch.error or "ainda nao voltou")
            results = list(client.batch_results(batch.responses_file))
        answers, real = {}, 0.0
        fams = families()
        for key, result, error in results:
            if result is None:
                print("erro no pedido", key, str(error)[:200])
                continue
            real += extraction_cost_usd(state["model"], result.input_tokens, result.output_tokens, result.thought_tokens, batch=True) or 0
            entries = keymap[key]
            try:
                parsed = code_prompt.parse_answer(result.text, range(len(entries)), fams[entries[0]["category"]].profiles)
            except ValueError as exc:
                print("resposta invalida", key, exc)
                continue
            for number, answer in parsed.items():
                answers[(key, number)] = answer
        (OUT / f"respostas{suffix}.json").write_text(json.dumps({f"{k}|{n}": [a.code, a.confidence, a.rejected] for (k, n), a in answers.items()}), encoding="utf-8")
        print(f"custo real: US$ {real:.3f} (estimado US$ {state['estimated_usd']:.2f})")
        measure(keymap, answers, fams)


def measure(keymap, answers, fams):
    b = {row["row_id"]: row for row in load("b.jsonl")}
    table, floor = Counter(), Counter()
    total = 0
    for key, entries in keymap.items():
        for number, entry in enumerate(entries):
            total += 1
            family = fams[entry["category"]]
            rows = [b[row_id] for row_id in entry["rows"]]
            verdict, old = rows[0]["codigo"], rows[0]["codigo_julgado"]
            # piso: o codigo que a linha tinha, depois do conferidor
            before = family.choose(entry["descricao"], old)
            floor[(verdict, before.how)] += 1
            answer = answers.get((key, number))
            if answer is None:
                table[(verdict, "sem resposta")] += 1
                continue
            if answer.code is None:
                table[(verdict, "modelo: sem codigo" + (" (recusado)" if answer.rejected else ""))] += 1
                continue
            after = family.choose(entry["descricao"], answer.code)
            profile = family.profiles[answer.code]
            if after.how != code_rules.KEPT:
                state = "modelo: contradiz -> generico"
            elif profile.generic:
                state = "modelo: generico"
            elif answer.code == old:
                state = "modelo: especifico, o MESMO codigo"
            else:
                state = "modelo: especifico, OUTRO codigo"
            table[(verdict, state)] += 1
    print(f"\ndescricoes: {total}")
    print("\nPISO (codigo de antes + conferidor): veredito de B x desfecho")
    for (verdict, how), n in sorted(floor.items()):
        print(f"  {n:4}  {verdict:24} {how}")
    print("\nMODELO + conferidor: veredito de B (do codigo de antes) x desfecho")
    for (verdict, state), n in sorted(table.items()):
        print(f"  {n:4}  {verdict:24} {state}")
    specific = sum(n for (_, state), n in table.items() if "especifico" in state)
    kept_before = sum(n for (_, how), n in floor.items() if how == code_rules.KEPT)
    print(f"\ncodigo especifico sem contradicao: piso {kept_before} -> modelo {specific} de {total}")
    ok_same = table[("ok", "modelo: especifico, o MESMO codigo")]
    ok_total = sum(n for (verdict, _), n in table.items() if verdict == "ok")
    print(f"nas linhas com codigo `ok` em B, o modelo repete o codigo em {ok_same} de {ok_total}")


if __name__ == "__main__":
    main()
