"""O comando `categoria <nome> <passo>` (plano do pipeline, fase 7): leva uma categoria
do arquivo dela ate a tabela de exportacao em seis passos, sem editar codigo.

    criar     gera `categories/<nome>.toml` de um modelo; preenchido, mostra o que a
              peneira pega
    rotular   manda ao rotulador a vizinhanca da peneira (com estimativa antes) e grava
              os rotulos da categoria num CSV para leitura um a um; `--ler` le as correcoes
    treinar   decide entre modelo e regra de texto, treina um modelo candidato, compara
              com o atual e so troca se nada piorar; depois preve o banco
    catalogo  propoe as classes do catalogo federal, os atributos e os tipos de comparacao
              e os grava no arquivo; `--confirmar` fecha
    piloto    roda as etapas pagas em ate 200 compras da categoria (com estimativa antes)
              e grava o funil e 100 linhas para conferencia; `--ler` le a conferencia
    ativar    marca a categoria como ativa: o proximo `atualizar` leva a carga dela

As regras estao em `category_rules`; aqui se le o banco, se chamam as pecas que ja
existiam (`ItemLabeler`, `ItemClassifier`, as etapas) e se grava. O estado fica na tabela
`categories` (`status` e `progress`). Cada passo pode ser rodado de novo: faz so o que
falta e nunca volta o estado atras.
"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from rich.table import Table

from . import categories as category_files
from . import category_rules as rules
from . import code_rules
from .categories import CategoryError

DEFAULT_LABEL_COST = 0.00013  # dolares por descricao rotulada (camera corporal: US$ 0,17 por 1.330)
LABELS_FILE = "rotulos.csv"
SIEVE_FILE = "peneira_exemplos.csv"
TRAIN_FILE = "treino_exemplos.csv"
PILOT_FILE = "linhas_conferencia.csv"
PILOT_ALL_FILE = "linhas.csv"
FUNNEL_FILE = "funil.csv"
LABEL_COLUMNS = ("descricao_norm", "descricao", "objeto", "rotulo", "chance_da_categoria", "quem_rotulou", "correcao")
CANDIDATE_DIR = "candidato"
COMPARE_CHUNK = 20_000
#: quanto do banco entra na amostra que mede a previsao curta (so no retreino)
SAMPLE_PERCENT = 2.0


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class CategoryFlow:
    def __init__(self, name: str, context: Any, out_dir: Path | None = None, directory: Path | None = None) -> None:
        self.name = name
        self.context = context
        self.console = context.console
        self.config = context.config
        self.directory = Path(directory) if directory else category_files.default_dir()
        self.out_dir = out_dir or Path(self.config.export_dir) / "categorias" / name

    # --- o que todo passo usa -----------------------------------------------------

    @property
    def path(self) -> Path:
        return self.directory / f"{self.name}.toml"

    def category(self) -> Any:
        return category_files.load(self.directory).get(self.name)

    def repo(self) -> Any:
        return self.context.repository_factory()

    def say(self, text: str) -> None:
        self.console.print(text)

    def write(self, file_name: str, text: str) -> Path:
        self.out_dir.mkdir(parents=True, exist_ok=True)
        path = self.out_dir / file_name
        path.write_text(text, encoding="utf-8-sig")
        return path

    def run(self, step: str, **options: Any) -> int:
        """Roda um passo. Devolve o codigo de saida: 0 (feito, ou esperando voce), 1 (o
        passo parou por uma trava), 2 (uso errado)."""
        if step not in rules.STEPS:
            self.say(f"[red]Passo desconhecido: {step}. Use um de: {', '.join(rules.STEPS)}.[/red]")
            return 2
        try:
            category = self.category() if self.path.exists() else None
        except CategoryError as exc:
            self.say(f"[red]Arquivo de categoria invalido: {exc}[/red]")
            return 2
        with self.repo() as repo:
            row = repo.category_row(self.name)
            status, progress = (row.status, dict(row.progress or {})) if row is not None else (None, {})
        reason = rules.blocked(step, status, progress, has_file=category is not None)
        if reason:
            self.say(f"[red]{reason}.[/red]")
            return 1
        return getattr(self, step)(category, status, progress, **options)

    def _close(self, step: str, status: str | None, data: dict[str, Any], category: Any = None) -> str:
        new_status = rules.advanced(status, step)
        with self.repo() as repo:
            repo.save_category(self.name, status=new_status, step=step, data=data, config_hash=category.config_hash if category else None)
        return new_status

    def _sieve(self, category: Any) -> str:
        return "|".join(category.sieve)

    # --- criar --------------------------------------------------------------------

    def criar(self, category: Any, status: str | None, progress: dict[str, Any], grupo: str | None = None, ordem: int | None = None, **_: Any) -> int:
        if category is None:
            return self._new_file(grupo, ordem)
        missing = rules.unfilled(category.includes, category.sieve)
        if missing:
            self.say(f"[yellow]O arquivo {self.path} existe, mas falta preencher: {'; '.join(missing)}.[/yellow]")
            return 0
        with self.console.status("Passando a peneira nos itens do banco..."), self.repo() as repo:
            found = repo.sieve_descriptions(self._sieve(category))
        items = sum(row[2] for row in found)
        by_norm = {row[0]: row for row in found}
        examples = [by_norm[norm] for norm in rules.pick(by_norm, 50)]
        path = self.write(SIEVE_FILE, rules.write_csv([{"descricao": r[1], "itens": r[2], "ja_rotulada": "sim" if r[3] else ""} for r in examples], ("descricao", "itens", "ja_rotulada")))
        self.say(f"A peneira de `{self.name}` pega {items:,} itens ({len(found):,} descricoes distintas; {sum(1 for r in found if r[3]):,} ja rotuladas).".replace(",", "."))
        for row in examples[:15]:
            self.say(f"  - {_one_line(row[1])}")
        self.say(f"50 exemplos em {path}. Se a peneira pega o que devia, o proximo passo e `categoria {self.name} rotular`.")
        self._close("criar", status, {"closed_at": _now(), "sieve_items": items, "sieve_descriptions": len(found)}, category)
        return 0

    def _new_file(self, grupo: str | None, ordem: int | None) -> int:
        if not rules.valid_name(self.name):
            self.say("[red]Nome de categoria: letras minusculas, numeros e `_`, de 3 a 39 caracteres, comecando por letra.[/red]")
            return 2
        existing = category_files.load(self.directory)
        groups = category_files.cover_groups(self.directory)
        if grupo not in groups:
            self.say(f"[red]Diga o grupo da capa com --grupo. Opcoes: {', '.join(sorted(groups))}.[/red]")
            return 2
        orders = {name: c.order for name, c in existing.items()}
        order = ordem if ordem is not None else rules.next_order(orders)
        if order in {o for n, o in orders.items() if n != category_files.OUTROS}:
            self.say(f"[red]A posicao {order} ja e de outra categoria.[/red]")
            return 2
        outros_path = self.directory / f"{category_files.OUTROS}.toml"
        outros_before = outros_path.read_text(encoding="utf-8")
        if order >= orders[category_files.OUTROS]:
            # `outros` tem de ser o ultimo: anda uma posicao
            import re

            moved = re.sub(r"(?m)^order\s*=\s*\d+", f"order = {order + 1}", outros_before, count=1)
            outros_path.write_text(moved, encoding="utf-8")
        self.path.write_text(rules.template(self.name, order, grupo), encoding="utf-8")
        try:
            category = category_files.load(self.directory)[self.name]
        except CategoryError as exc:
            self.path.unlink()
            outros_path.write_text(outros_before, encoding="utf-8")
            self.say(f"[red]Nao deu para criar: {exc}[/red]")
            return 1
        with self.repo() as repo:
            repo.save_category(self.name, config_hash=category.config_hash)
        self.say(f"Arquivo criado: {self.path}")
        self.say("Preencha o criterio (`[criterion]`) e a peneira (`[sieve]`) e rode `criar` de novo.")
        self.say("[dim]Enquanto a categoria existir so no arquivo, o proximo `atualizar` refaz a previsao do banco (cerca de 1 h, sem custo): as regras mudaram.[/dim]")
        return 0

    # --- rotular ------------------------------------------------------------------

    def rotular(self, category: Any, status: str | None, progress: dict[str, Any], sim: bool = False, novas: bool = False, ler: bool = False, arquivo: Path | None = None, **_: Any) -> int:
        pattern = self._sieve(category)
        if ler:
            return self._read_labels(category, status, pattern, arquivo)
        first_time = rules.rank(status) == 0
        with self.console.status("Olhando a vizinhanca da peneira..."), self.repo() as repo:
            found = repo.sieve_descriptions(pattern)
            unlabeled = sum(1 for row in found if not row[3])
            old = repo.labels_without_category(pattern, self.name)
            pending = repo.pending_labels(pattern)
            unit = repo.label_unit_cost(DEFAULT_LABEL_COST)
        new = unlabeled if (first_time or novas) else 0
        to_send = new + old + pending
        self.say(
            f"Vizinhanca de `{self.name}`: {len(found):,} descricoes; sem rotulo {unlabeled:,}; rotuladas antes de a categoria existir {old:,}; pendentes {pending:,}.".replace(",", ".")
        )
        if unlabeled and not new:
            self.say(f"[dim]As {unlabeled} descricoes novas nao sao enviadas numa categoria ja rotulada; para rotula-las, use --novas (muda os rotulos e pede treino novo).[/dim]")
        if to_send:
            cost = to_send * unit
            self.say(f"A rotular: {to_send:,} descricoes, cerca de US$ {cost:.2f}.".replace(",", "."))
            if not sim:
                self.say("Nada foi enviado. Para enviar, rode de novo com --sim.")
                return 0
            if not self.config.openrouter_api_key:
                self.say("[red]Defina PNCP_OPENROUTER_API_KEY (.env) para chamar o rotulador.[/red]")
                return 2
            from .item_labeling import ItemLabeler, render_label_summary

            with self.repo() as repo:
                if new:
                    repo.seed_item_labels("ativo", pattern, None)
                if old:
                    repo.labels_without_category(pattern, self.name, count_only=False)
            stats = ItemLabeler(self.config, self.console).run(pattern=pattern, prepared=True)
            render_label_summary(self.console, stats)
        path = self._write_labels(pattern)
        self.say(f"Rotulos da categoria para ler um a um: {path}")
        self.say(f"Onde o rotulo estiver errado, escreva a categoria certa na coluna `correcao`. Depois: `categoria {self.name} rotular --ler`.")
        return 0

    def _write_labels(self, pattern: str) -> Path:
        with self.repo() as repo:
            labels = repo.category_labels(self.name, pattern)
        lines = [
            {
                "descricao_norm": norm,
                "descricao": descricao,
                "objeto": (objeto or "")[:300],
                "rotulo": label,
                "chance_da_categoria": "" if chance is None else f"{float(chance):.2f}",
                "quem_rotulou": who or "",
                "correcao": "",
            }
            for norm, descricao, objeto, label, chance, who in labels
        ]
        mine = sum(1 for line in lines if line["rotulo"] == self.name)
        self.say(f"{mine} descricoes rotuladas como `{self.name}` e {len(lines) - mine} da vizinhanca que o rotulador quase pos nela.")
        return self.write(LABELS_FILE, rules.write_csv(lines, LABEL_COLUMNS))

    def _read_labels(self, category: Any, status: str | None, pattern: str, arquivo: Path | None) -> int:
        path = arquivo or self.out_dir / LABELS_FILE
        if not path.exists():
            self.say(f"[red]Nao achei {path}: rode `rotular` antes.[/red]")
            return 1
        known = set(category_files.load(self.directory))
        corrections: dict[str, str] = {}
        for line in rules.read_csv(path.read_text(encoding="utf-8-sig")):
            fixed = (line.get("correcao") or "").strip().lower()
            if not fixed or fixed == (line.get("rotulo") or "").lower():
                continue
            if fixed not in known:
                self.say(f"[red]Correcao desconhecida: `{fixed}`. Use o nome de uma categoria (ou `outros`).[/red]")
                return 2
            corrections[line["descricao_norm"]] = fixed
        with self.repo() as repo:
            pending = repo.pending_labels(pattern)
            if pending:
                self.say(f"[red]Ainda ha {pending} descricoes da vizinhanca sem rotulo: rode `rotular --sim` antes de fechar.[/red]")
                return 1
            done = repo.correct_labels(corrections, f"manual-{datetime.now():%Y-%m-%d}") if corrections else 0
            total, _, by = repo.label_state()
        self.say(f"Correcoes gravadas: {done}. A categoria tem {by.get(self.name, 0)} descricoes rotuladas.")
        new_status = self._close("rotular", status, {"closed_at": _now(), "corrections": done, "labels": by.get(self.name, 0)}, category)
        self.say(f"Estado: `{new_status}`. Proximo passo: `categoria {self.name} treinar`.")
        return 0

    # --- treinar ------------------------------------------------------------------

    def treinar(self, category: Any, status: str | None, progress: dict[str, Any], ensaio: bool = False, forcar: bool = False, sem_prever: bool = False, **_: Any) -> int:
        from .item_classifier import ItemClassifier, render_predict_summary, render_train_summary
        from .item_rules import rule_category

        with self.repo() as repo:
            total, newest, by = repo.label_state()
            active = repo.active_categories()
            threshold = repo.interest_threshold(self.config.item_interest_threshold)
            label_rows = repo.training_rows() if category.rule else []
        who = rules.decider(by.get(self.name, 0), bool(category.rule))
        self.say(who.note[0].upper() + who.note[1:] + ".")
        if who.by == "falta_regra":
            return 1
        if category.rule:
            mine = [r for r in label_rows if r[2] == self.name]
            hits = sum(1 for d, o, _ in mine if rule_category(d, o) == self.name)
            false_hits = sum(1 for d, o, c in label_rows if c != self.name and rule_category(d, o) == self.name)
            self.say(f"A regra de texto pega {hits} de {len(mine)} descricoes da categoria e {false_hits} de {len(label_rows) - len(mine)} das outras.")
        current = ItemClassifier(self.config, self.console, repository_factory=self.context.repository_factory)
        meta = json.loads(current.meta_path.read_text(encoding="utf-8")) if current.meta_path.exists() else None
        trained_at = _trained_at(meta["model_id"]) if meta else None
        stale = meta is None or meta.get("rows_total") != total or (newest is not None and trained_at is not None and newest > trained_at)
        if not (stale or forcar or ensaio):
            self.say(f"O modelo em uso ({meta['model_id']}) ja foi treinado com os rotulos de agora ({total:,}): nada a treinar.".replace(",", "."))
            path = self._write_examples(None)
            self.say(f"Exemplos de itens que a previsao pos em `{self.name}`: {path}")
            new_status = self._close("treinar", status, {"closed_at": _now(), "model_id": meta["model_id"], "decides": who.by, "retrained": False}, category)
            self.say(f"Estado: `{new_status}`. Proximo passo: `categoria {self.name} catalogo`.")
            return 0

        candidate_dir = current.models_dir / CANDIDATE_DIR
        candidate = ItemClassifier(self.config, self.console, repository_factory=self.context.repository_factory, models_dir=candidate_dir)
        stats = candidate.train()
        render_train_summary(self.console, stats)
        with self.console.status("Comparando a previsao de agora com a do modelo candidato..."), self.repo() as repo:
            rows = repo.items_to_compare(threshold, self._sieve(category) or None, SAMPLE_PERCENT)
        before, after = self._compare(candidate, rows, threshold)
        near = [n for n, row in enumerate(rows) if row[6] != "amostra"]
        gate = rules.train_gate(
            [before[n] for n in near],
            [after[n] for n in near],
            active,
            ((meta or {}).get("validation") or {}).get("accuracy"),
            (stats.validation or {}).get("accuracy"),
        )
        self._show_moves(gate)
        sample = [n for n, row in enumerate(rows) if row[6] == "amostra"]
        outside = sum(1 for n in sample if before[n] != after[n])
        if sample:
            self.say(
                f"Previsao curta: fora do conjunto curto (itens de interesse e vizinhanca da peneira), {outside} de {len(sample):,} itens sorteados mudariam de categoria.".replace(",", ".")
            )
        entered = [rows[n] for n in near if after[n] == self.name]
        fresh = {(rows[n][0], rows[n][1]) for n in near if after[n] == self.name and before[n] != self.name}
        path = self._write_examples([(r[2], r[3], "novo" if (r[0], r[1]) in fresh else "") for r in entered])
        self.say(f"Itens que o modelo candidato poe em `{self.name}`: {len(entered)} ({len(fresh)} novos). Exemplos em {path}")
        report = {
            "candidate": stats.model_id,
            "gate_ok": gate.ok,
            "reasons": gate.reasons,
            "moves": {k: list(v) for k, v in gate.moves.items() if v[1] or v[2]},
            "sample": len(sample),
            "sample_changed": outside,
        }
        if not gate.ok:
            for reason in gate.reasons:
                self.say(f"[red]Modelo candidato recusado: {reason}.[/red]")
            self.say("O modelo anterior continua em uso. O candidato ficou em " + str(candidate_dir))
            with self.repo() as repo:
                repo.save_category(self.name, step="treinar", data={"last_try": _now(), **report})
            return 1
        if ensaio:
            self.say("[yellow]Ensaio: o modelo candidato passaria na trava, mas nada foi trocado nem previsto.[/yellow]")
            with self.repo() as repo:
                repo.save_category(self.name, step="treinar", data={"last_try": _now(), **report})
            return 0
        backup = current.models_dir / f"backup-{meta['model_id']}" if meta else None
        if backup is not None and not backup.exists():
            backup.mkdir(parents=True)
            for file in (current.model_path, current.meta_path):
                shutil.copy2(file, backup / file.name)
            self.say(f"Copia do modelo anterior em {backup}")
        for file in (candidate.model_path, candidate.meta_path):
            shutil.copy2(file, current.models_dir / file.name)
        shutil.rmtree(candidate_dir, ignore_errors=True)
        self.say(f"Modelo novo em uso: {stats.model_id}.")
        if sem_prever:
            self.say("[yellow]A previsao do banco nao foi refeita (--sem-prever): o proximo `atualizar` a refaz, cerca de 1 h.[/yellow]")
        else:
            summary = current.predict()
            render_predict_summary(self.console, summary)
        new_status = self._close("treinar", status, {"closed_at": _now(), "model_id": stats.model_id, "decides": who.by, "retrained": True, **report}, category)
        self.say(f"Estado: `{new_status}`. Proximo passo: `categoria {self.name} catalogo`.")
        return 0

    def _compare(self, candidate: Any, rows: Sequence[tuple[Any, ...]], threshold: float) -> tuple[list[str], list[str]]:
        """A categoria de cada item hoje e pelo modelo candidato (sem interesse = `outros`)."""
        from .item_classifier import decide_prediction
        from .item_rules import OUTROS, normalize_descricao

        model, _ = candidate.load()
        classes = list(model.named_steps["clf"].classes_)
        outros_idx = classes.index(OUTROS) if OUTROS in classes else None
        before = [row[4] if row[4] and row[4] != OUTROS and float(row[5] or 0) >= threshold else OUTROS for row in rows]
        after: list[str] = []
        for start in range(0, len(rows), COMPARE_CHUNK):
            chunk = rows[start : start + COMPARE_CHUNK]
            pairs = [(normalize_descricao(row[2]), row[3]) for row in chunk]
            for (norm, objeto), proba in zip(pairs, model.predict_proba(pairs)):
                category, _, interest = decide_prediction(norm, proba, classes, outros_idx, objeto)
                after.append(category if category != OUTROS and interest >= threshold else OUTROS)
        return before, after

    def _show_moves(self, gate: rules.TrainGate) -> None:
        table = Table(title="Antes e depois, por categoria (itens de interesse e vizinhanca da peneira)")
        for column in ("Categoria", "Antes", "Sairam", "Entraram"):
            table.add_column(column, justify="left" if column == "Categoria" else "right")
        for name, (had, left, entered) in sorted(gate.moves.items(), key=lambda kv: -kv[1][0]):
            table.add_row(name, str(had), str(left), str(entered))
        self.console.print(table)

    def _write_examples(self, rows: Sequence[tuple[Any, ...]] | None) -> Path:
        if rows is None:
            with self.repo() as repo:
                rows = [(d, o, "") for d, o, _, _ in repo.category_item_examples(self.name, 100)]
        chosen = [rows[n] for n in rules.pick(range(len(rows)), 100)]
        for row in chosen[:10]:
            self.say(f"  - {_one_line(row[0])}")
        return self.write(TRAIN_FILE, rules.write_csv([{"descricao": d, "objeto": (o or "")[:300], "novo": new} for d, o, new in chosen], ("descricao", "objeto", "novo")))

    # --- catalogo -----------------------------------------------------------------

    def catalogo(self, category: Any, status: str | None, progress: dict[str, Any], confirmar: bool = False, **_: Any) -> int:
        configured = bool(category.comparison_types or category.catalog.get("comparison_fallback"))
        if confirmar:
            if not configured:
                self.say("[red]O arquivo ainda nao tem tipos de comparacao: rode `catalogo` (sem --confirmar) antes.[/red]")
                return 1
            self._close("catalogo", status, {"confirmed_at": _now(), "confirmed_hash": category.config_hash}, category)
            self.say(f"Catalogo de `{self.name}` confirmado. Proximo passo: `categoria {self.name} piloto`.")
            return 0
        with self.console.status("Comparando as descricoes da categoria com o catalogo federal..."), self.repo() as repo:
            descriptions = repo.category_descriptions(self.name)
            items = repo.catalog_items()
            names = repo.catalog_class_names()
        tipos = {"servico"} if category.nature == "servico" else ({"material", "servico"} if category.nature == "ambos" else {"material"})
        votes, examples = class_votes(descriptions, items, tipos)
        ranked = rules.rank_classes(votes, names, examples)
        existing = [(r["tipo"], int(r["class_code"])) for r in category.catalog.get("classes") or ()]
        table = Table(title=f"Classes do catalogo para `{self.name}` ({len(descriptions)} descricoes)")
        for column in ("Classe", "Nome", "De cada 100 descricoes", "No arquivo"):
            table.add_column(column)
        for vote in ranked:
            table.add_row(f"{vote.tipo} {vote.class_code}", vote.name, f"{100 * vote.share:.0f}", "sim" if (vote.tipo, vote.class_code) in existing else "proposta")
        for key in existing:
            if key not in {(v.tipo, v.class_code) for v in ranked}:
                table.add_row(f"{key[0]} {key[1]}", names.get(key, ""), "menos de 5", "sim")
        self.console.print(table)
        family = existing or [(v.tipo, v.class_code) for v in ranked]
        family_set = set(family)
        family_items = [text for tipo, _, class_code, text in items if (tipo, int(class_code)) in family_set]
        desc_share, item_share = attribute_shares(descriptions, family_items)
        attributes = rules.propose_attributes(desc_share, item_share)
        for name in desc_share:
            if desc_share[name] >= 0.05 or item_share.get(name, 0) >= 0.05:
                mark = "proposto" if name in attributes else ""
                self.say(f"  atributo {name}: em {100 * desc_share[name]:.0f}% das descricoes e {100 * item_share.get(name, 0):.0f}% dos itens da familia {mark}")
        types, fallback = rules.propose_types(self.name, [(code, names.get((tipo, code), "")) for tipo, code in family])
        data = {"proposed_at": _now(), "classes": [[v.tipo, v.class_code, round(v.share, 3)] for v in ranked], "attributes": attributes}
        if configured:
            self.say("O arquivo ja tem tipos de comparacao: nada foi gravado nele. As classes marcadas `proposta` sao so sugestao.")
        else:
            before = self.path.read_text(encoding="utf-8")
            proposal = [] if existing else [{"tipo": v.tipo, "class_code": v.class_code, "name": v.name} for v in ranked]
            try:
                self.path.write_text(rules.catalog_toml(before, proposal, attributes, types, fallback, f"{datetime.now():%Y-%m-%d}"), encoding="utf-8")
                category = category_files.load(self.directory)[self.name]
            except (ValueError, CategoryError) as exc:
                self.path.write_text(before, encoding="utf-8")
                self.say(f"[red]Nao deu para gravar a proposta: {exc}[/red]")
                return 1
            self.say(f"Proposta gravada em {self.path}: {len(types)} tipos de comparacao" + (f", atributos {', '.join(attributes)}" if attributes else "") + ".")
            data["confirmed_at"] = None
        with self.repo() as repo:
            repo.save_category(self.name, step="catalogo", data=data, config_hash=category.config_hash)
        self.say(f"Confira a lista no arquivo e rode `categoria {self.name} catalogo --confirmar`.")
        return 0

    # --- piloto -------------------------------------------------------------------

    def piloto(self, category: Any, status: str | None, progress: dict[str, Any], sim: bool = False, compras: int = rules.PILOT_COMPRAS, ler: bool = False, arquivo: Path | None = None, **_: Any) -> int:
        if ler:
            return self._read_pilot(status, arquivo)
        from .models import FileExtraction, ItemCatalogMatch, ItemMatchRequest
        from .stage_db import STAGE_RUN_PREFIX
        from .stages import Scope, build_budget
        from .stages.casar import DEFAULT_REQUEST_COST, CasarStage
        from .stages.codificar import DEFAULT_DESCRIPTION_COST, CodificarStage
        from .stages.pdfs import DEFAULT_FILE_COST, PdfsStage, route_weight
        from .stages.publicar import PublicarStage

        pilot = dict(progress.get("piloto") or {})
        with self.repo() as repo:
            threshold = repo.interest_threshold(self.config.item_interest_threshold)
        whole = Scope((self.name,), threshold)
        keys = pilot.get("compra_keys")
        if not keys:
            with self.console.status("Escolhendo as compras do piloto..."):
                every = self.context.targets.compra_keys(whole)
            keys = rules.pick(every, compras)
            pilot.update(compra_keys=keys, total_compras=len(every), started_at=_now())
            with self.repo() as repo:
                repo.save_category(self.name, step="piloto", data=pilot)
        if not keys:
            self.say(f"[red]Nenhuma compra com preco valido de `{self.name}` dentro do escopo: nao ha o que testar.[/red]")
            return 1
        scope = Scope((self.name,), threshold, tuple(keys))
        self.context.targets.reset()
        prices = self.context.targets.prices(scope)
        self.say(f"Piloto de `{self.name}`: {len(keys)} compras (de {pilot.get('total_compras', len(keys))} com preco valido no escopo), {len(prices)} precos.")
        pdfs, casar, codificar = PdfsStage(self.context), CasarStage(self.context), CodificarStage(self.context)

        def state() -> dict[str, Any]:
            with self.repo() as repo:
                wanted, _ = pdfs._work(repo, scope)
                plan = pdfs._to_extract(repo, wanted)
                sent = sum(1 for files in repo.pending_batches().values() for key in files if tuple(key) in wanted)
                match = casar._state(repo, scope)
                decisions, to_classify = codificar._plan(repo, scope)
                return {
                    "download": pdfs._to_download(repo, scope, wanted),
                    "extract": len(plan),
                    "extract_weight": sum(route_weight(route) for _, route in plan),
                    "sent_files": sent,
                    "rules": len(match["rules"]),
                    "open": match["open"],
                    "waiting_requests": match["waiting"],
                    "decisions": len(decisions),
                    "classify": len(to_classify),
                    "waiting_catalog": repo.count_waiting_catalog(),
                    "unit_file": repo.average_cost(FileExtraction, DEFAULT_FILE_COST),
                    "unit_request": repo.average_cost(ItemMatchRequest, DEFAULT_REQUEST_COST),
                    "unit_description": repo.average_cost(ItemCatalogMatch, DEFAULT_DESCRIPTION_COST),
                }

        with self.console.status("Vendo o que falta e quanto custa..."):
            now = state()
        estimate = pilot_estimate(now, len(keys), len({p.descricao for p in prices}))
        budget = build_budget(self.context)
        paid = now["download"] + now["extract"] + now["open"] + now["classify"]
        self.say(
            f"Falta: baixar {now['download']} arquivos, ler {now['extract']}, {now['open']} compras com preco em aberto para o modelo, "
            f"{now['classify']} descricoes sem classe do catalogo. Esperando resposta: {now['sent_files']} arquivos, "
            f"{now['waiting_requests']} pedidos de casamento, {now['waiting_catalog']} do catalogo."
        )
        if paid:
            self.say(f"Estimativa do que falta pagar no piloto: cerca de US$ {estimate:.2f} (teto: sobra US$ {budget.remaining:.2f} hoje).")
            pilot.setdefault("estimated_usd", round(estimate, 2))
            if not sim:
                with self.repo() as repo:
                    repo.save_category(self.name, step="piloto", data=pilot)
                self.say("Nada foi enviado. Para rodar, use --sim (as etapas respeitam o teto de gasto).")
                return 0
        spent = 0.0
        stopped: list[str] = []
        for stage in (pdfs, casar, codificar):
            self.context.targets.reset()
            pending = stage.pending(scope)
            if not pending:
                continue
            with self.repo() as repo:
                stage.run_id = repo.start_run(f"{STAGE_RUN_PREFIX}{stage.name}")
            try:
                result = stage.run(scope, budget)
            except BaseException as exc:
                with self.repo() as repo:
                    repo.finish_run(stage.run_id, {"stopped": f"piloto:{self.name}", "pilot": self.name, "error": type(exc).__name__})
                raise
            # `stopped` leva o nome do piloto: a rodada conta no teto de gasto, mas nao e
            # "a ultima rodada de casamento" das categorias ativas (`last_match_start`)
            with self.repo() as repo:
                repo.finish_run(stage.run_id, result.as_dict() | {"pending_before": pending, "pilot": self.name, "pilot_stopped": result.stopped, "stopped": f"piloto:{self.name}"})
            spent += result.cost_usd
            if result.stopped:
                stopped.append(f"{stage.name}: {result.stopped}")
            parts = [f"feito {result.processed}"] + ([f"esperando lote {result.waiting}"] if result.waiting else []) + ([f"US$ {result.cost_usd:.2f}"] if result.cost_usd else [])
            self.say(f"  {stage.name}: " + ", ".join(parts) + (f", parou: {result.stopped}" if result.stopped else ""))
        self.context.targets.reset()
        pilot["cost_usd"] = round(float(pilot.get("cost_usd") or 0) + spent, 4)
        with self.console.status("Conferindo se o piloto fechou..."):
            now = state()
        waiting = {k: now[k] for k in ("download", "extract", "sent_files", "open", "waiting_requests", "classify", "waiting_catalog", "decisions") if now[k]}
        if waiting or stopped:
            with self.repo() as repo:
                repo.save_category(self.name, step="piloto", data=pilot | {"waiting": waiting, "stopped": stopped})
            self.say(f"[yellow]O piloto ainda nao fechou: {_waiting_text(waiting, stopped)}.[/yellow]")
            self.say(f"O que foi enviado ao Gemini volta em ate 24 h. Rode `categoria {self.name} piloto --sim` de novo para continuar.")
            return 0
        with self.console.status("Decidindo o destino de cada preco do piloto..."), self.repo() as repo:
            outcomes = PublicarStage(self.context).outcomes(repo, scope)
        return self._close_pilot(category, status, pilot, outcomes)

    def _close_pilot(self, category: Any, status: str | None, pilot: dict[str, Any], outcomes: Sequence[Any]) -> int:
        from .plaseg_export import CONTROL_COLUMNS, DELIVERY_COLUMNS, export_file_row

        funnel = rules.funnel(outcomes)
        published = [dict(o.row) | {"descricao_pncp": o.price.descricao} for o in outcomes if o.row is not None and o.status == "publicado"]
        table = Table(title=f"Funil do piloto de `{self.name}`")
        for column in ("Etapa", "Situacao", "Motivo", "Precos"):
            table.add_column(column, justify="right" if column == "Precos" else "left")
        for stage, state, reason, count in funnel:
            table.add_row(stage, state, reason, str(count))
        self.console.print(table)
        columns = DELIVERY_COLUMNS + CONTROL_COLUMNS
        titles = [title for title, _ in columns]
        files = {
            "funnel": self.write(FUNNEL_FILE, rules.write_csv([{"etapa": s, "situacao": st, "motivo": r, "precos": n} for s, st, r, n in funnel], ("etapa", "situacao", "motivo", "precos"))),
            "all": self.write(PILOT_ALL_FILE, rules.write_csv([export_file_row(row, columns) for row in published], titles)),
            "lines": self.write(PILOT_FILE, rules.write_csv(rules.pilot_lines(published), rules.PILOT_COLUMNS)),
        }
        compras = len(pilot.get("compra_keys") or ())
        total = int(pilot.get("total_compras") or compras)
        cost = float(pilot.get("cost_usd") or 0)
        load = cost / compras * max(0, total - compras) if compras else 0.0
        pilot.update(
            closed_at=_now(),
            waiting={},
            stopped=[],
            prices=len(outcomes),
            published=len(published),
            funnel=[list(row) for row in funnel],
            files={k: str(v) for k, v in files.items()},
            load_estimate_usd=round(load, 2),
        )
        new_status = rules.advanced(status, "piloto")
        with self.repo() as repo:
            repo.save_category(self.name, status=new_status, step="piloto", data=pilot, config_hash=category.config_hash)
        self.say(f"Piloto fechado: {len(published)} linhas publicadas de {len(outcomes)} precos, em {compras} compras. Gasto do piloto: US$ {cost:.2f}.")
        self.say(f"Linhas para conferir ({min(len(published), rules.PILOT_LINES)}): {files['lines']}")
        self.say(f"Todas as linhas: {files['all']}. Funil: {files['funnel']}")
        if total > compras:
            self.say(f"A carga inteira da categoria tem {total} compras: pelo custo do piloto, cerca de US$ {load:.2f} a mais.")
        self.say(f"Estado: `{new_status}`. Preencha escopo, casamento e preco (`ok` ou o problema) e rode `categoria {self.name} piloto --ler`; depois, `ativar`.")
        return 0

    def _read_pilot(self, status: str | None, arquivo: Path | None) -> int:
        path = arquivo or self.out_dir / PILOT_FILE
        if not path.exists():
            self.say(f"[red]Nao achei {path}: o piloto ainda nao gravou as linhas.[/red]")
            return 1
        verdicts, problems = rules.read_verdicts(path.read_text(encoding="utf-8-sig"), self.name)
        for problem in problems[:20]:
            self.say(f"[yellow]{problem}[/yellow]")
        if not verdicts:
            self.say("[red]Nenhuma linha conferida no arquivo (escopo, casamento e preco preenchidos).[/red]")
            return 1
        with self.repo() as repo:
            repo.save_pilot_verdicts(verdicts)
            rates = rules.pilot_rates(repo.pilot_verdicts(self.name))
            repo.save_category(self.name, step="piloto", data={"verdicts": rates["total"], "essential": round(rates["essential"], 4), "verdicts_at": _now()})
        self.say(
            f"{rates['total']} linhas conferidas de `{self.name}`: {100 * rates['essential']:.0f}% certas em escopo, casamento e preco "
            f"(meta {100 * rules.PILOT_GOAL:.0f}%)."
        )
        return 0

    # --- ativar -------------------------------------------------------------------

    def ativar(self, category: Any, status: str | None, progress: dict[str, Any], sem_conferencia: bool = False, **_: Any) -> int:
        if rules.rank(status) >= rules.rank(rules.ATIVA) and status != rules.PAUSADA:
            self.say(f"`{self.name}` ja esta ativa: nada muda.")
            return 0
        with self.repo() as repo:
            rates = rules.pilot_rates(repo.pilot_verdicts(self.name))
        reason = rules.activation_block(status, progress, rates, unchecked=sem_conferencia)
        if reason:
            self.say(f"[red]Nao ativada: {reason}.[/red]")
            return 1
        with self.repo() as repo:
            repo.save_category(self.name, status=rules.ATIVA, step="ativar", data={"closed_at": _now(), "unchecked": bool(sem_conferencia), "essential": rates.get("essential")})
        pilot = progress.get("piloto") or {}
        self.say(f"`{self.name}` esta ativa. O proximo `atualizar` leva a carga inteira dela ({pilot.get('total_compras', '?')} compras; pelo piloto, cerca de US$ {pilot.get('load_estimate_usd', 0):.2f}), dentro do teto de gasto.")
        return 0


# --- pecas sem estado ----------------------------------------------------------------


def _one_line(text: Any, size: int = 150) -> str:
    return " ".join(str(text or "").split())[:size]


def _trained_at(model_id: str) -> datetime | None:
    try:
        return datetime.strptime(model_id, "itens-%Y%m%d-%H%M%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _waiting_text(waiting: dict[str, int], stopped: Sequence[str]) -> str:
    names = {
        "download": "arquivos por baixar",
        "extract": "arquivos por enviar",
        "sent_files": "arquivos esperando o Gemini",
        "open": "compras com preco em aberto para o modelo",
        "waiting_requests": "pedidos de casamento esperando o Gemini",
        "classify": "descricoes por classificar no catalogo",
        "waiting_catalog": "descricoes do catalogo esperando o Gemini",
        "decisions": "decisoes por gravar",
    }
    parts = [f"{count} {names[key]}" for key, count in waiting.items()]
    if stopped:
        parts.append("parou (" + "; ".join(stopped) + ")")
    return ", ".join(parts)


def pilot_estimate(state: dict[str, Any], compras: int, descriptions: int) -> float:
    """Quanto ainda falta pagar no piloto, por alto: os arquivos por ler pelo custo medio
    de um arquivo (com o peso do caminho), mais os pedidos de casamento e as descricoes
    do catalogo. Antes de os PDFs voltarem nao se sabe quantos precos ficam em aberto:
    conta-se um pedido para uma em cada quatro compras e metade das descricoes."""
    files = state["unit_file"] * (state["download"] + state["extract_weight"])
    unread = state["download"] + state["extract"] + state["sent_files"] > 0
    requests = state["unit_request"] * (state["open"] + (0.25 * compras if unread else 0))
    codes = state["unit_description"] * (state["classify"] + (0.5 * descriptions if unread else 0))
    return files + requests + codes


def class_votes(descriptions: Sequence[str], items: Sequence[Any], tipos: set[str], minimum: float = 0.15, chunk: int = 200) -> tuple[list[tuple[str, int] | None], dict[tuple[str, int], list[str]]]:
    """Para cada descricao, a classe do item do catalogo mais parecido por palavras
    (TF-IDF, como a busca da etapa do catalogo); None se nada chega a `minimum`. Devolve
    tambem exemplos de descricao por classe."""
    import numpy as np
    from sklearn.feature_extraction.text import TfidfVectorizer

    from .catalog_rules import plain

    pool = [(tipo, int(class_code), text) for tipo, _, class_code, text in items if tipo in tipos]
    votes: list[tuple[str, int] | None] = []
    examples: dict[tuple[str, int], list[str]] = {}
    if not pool or not descriptions:
        return [None] * len(descriptions), examples
    words = TfidfVectorizer(sublinear_tf=True, dtype=np.float32, token_pattern=r"[a-z0-9]{2,}")
    matrix = words.fit_transform(plain(text) for _, _, text in pool)
    for start in range(0, len(descriptions), chunk):
        part = descriptions[start : start + chunk]
        scores = (words.transform(plain(d) for d in part) @ matrix.T).toarray()
        best = scores.argmax(axis=1)
        for description, index, row in zip(part, best, scores):
            if row[index] < minimum:
                votes.append(None)
                continue
            key = (pool[index][0], pool[index][1])
            votes.append(key)
            examples.setdefault(key, []).append(description)
    return votes, examples


def attribute_shares(descriptions: Sequence[str], family_items: Sequence[str]) -> tuple[dict[str, float], dict[str, float]]:
    """De cada atributo que o conferidor de codigo sabe ler: em quanto das descricoes da
    categoria e em quanto dos itens da familia no catalogo ele aparece."""
    names = list(code_rules.ATTRIBUTES)
    in_descriptions: Counter[str] = Counter()
    for description in descriptions:
        text = code_rules.plain(description)
        for name in names:
            if code_rules.ATTRIBUTES[name].extract(text):
                in_descriptions[name] += 1
    in_items: Counter[str] = Counter()
    for item in family_items:
        for name, values in code_rules.item_claims(item, names).items():
            if values:
                in_items[name] += 1
    d, i = max(1, len(descriptions)), max(1, len(family_items))
    return {n: in_descriptions[n] / d for n in names}, {n: in_items[n] / i for n in names}


__all__ = ["CategoryFlow", "attribute_shares", "class_votes", "pilot_estimate"]
