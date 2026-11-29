"""Fase 6: regras puras dos arquivos (quais ler, onde guardar, o que pedir ao LLM).

Nada aqui toca rede, disco ou banco: `files.py` executa e persiste.

Quais arquivos ler (decisao de 2026-11-19, medida em amostras de cada cenario; ver
README, fase 6). E uma cascata por documento: usa-se o melhor tipo que o documento
tiver, e os mais fracos so entram quando falta o melhor.

    ata       1. "Ata de Registro de Precos"
              2. "Outros Documentos"   (so quando nao ha o tipo 1: e a ata
                                        cadastrada no tipo errado)
    contrato  1. "Contrato"
              2. "Nota de Empenho"     (contrato-por-empenho: a nota e o instrumento)
              3. "Outros Documentos"   (autorizacao de fornecimento, contrato no
                                        tipo errado)

Ficam de fora: os "Outros Documentos" de ata que ja tem a ata (97% sao
"Manifestacao do Orgao Participante" de consorcio, uma pagina por municipio, sem
item nem preco), a nota de empenho de contrato que ja tem o contrato, e termo
aditivo, apostilamento, rescisao e relatorio final.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, TypeVar

T = TypeVar("T")

ATA = "ata"
CONTRATO = "contrato"

# O PNCP trocou "Preco" por "Precos" entre ago e set/2026; as duas grafias valem.
READ_TIERS: dict[str, tuple[frozenset[str], ...]] = {
    ATA: (
        frozenset({"Ata de Registro de Preços", "Ata de Registro de Preço"}),
        frozenset({"Outros Documentos"}),
    ),
    CONTRATO: (
        frozenset({"Contrato"}),
        frozenset({"Nota de Empenho"}),
        frozenset({"Outros Documentos"}),
    ),
}


def _nome(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def read_tier(documento_tipo: str, nomes: Sequence[Any]) -> frozenset[str]:
    """Tipos de arquivo a ler num documento que tem esses `tipo_documento_nome`.
    Vazio = nada a ler."""
    present = {_nome(n) for n in nomes}
    for tier in READ_TIERS[documento_tipo]:
        if tier & present:
            return tier
    return frozenset()


def has_file_to_read(documento_tipo: str, nomes: Sequence[Any]) -> bool:
    """O documento tem o que ler? E a regra do status `sem_arquivo` da fase 2: a mesma
    cascata que escolhe os arquivos da fase 6, para o status nao dizer "sem arquivo"
    de um contrato cujo unico arquivo veio como "Outros Documentos"."""
    return bool(read_tier(documento_tipo, nomes))


def select_files_to_read(
    documento_tipo: str,
    files: Sequence[T],
    nome: Callable[[T], Any] = lambda f: f.tipo_documento_nome,  # type: ignore[attr-defined]
) -> list[T]:
    """Dos arquivos de UM documento, os que a cascata manda ler (todos do degrau)."""
    tier = read_tier(documento_tipo, [nome(f) for f in files])
    return [f for f in files if _nome(nome(f)) in tier]


# --- onde guardar ---------------------------------------------------------------

_UNSAFE = re.compile(r"[^A-Za-z0-9._-]+")


def storage_key(documento_tipo: str, documento_id: str, sequencial_documento: int, ext: str) -> str:
    """Chave do arquivo no armazenamento, com `/` e sem raiz.

    Sai so da chave primaria de `arquivos`, entao e estavel e refazivel. No disco o
    arquivo fica em `PNCP_FILES_DIR/<chave>`; num bucket, a mesma chave vira o nome
    do objeto (`s3://bucket/<chave>`), sem mexer no banco.

        contrato/00394429000100/2-001074_2025/0001.pdf
    """
    cnpj, _, rest = documento_id.partition("-")
    rest = _UNSAFE.sub("_", rest).strip("_") or "_"
    cnpj = _UNSAFE.sub("_", cnpj) or "_"
    return f"{documento_tipo}/{cnpj}/{rest}/{sequencial_documento:04d}.{ext}"


_CONTENT_TYPES = {
    "application/pdf": "pdf",
    "application/zip": "zip",
    "application/x-zip-compressed": "zip",
    "application/msword": "doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.ms-excel": "xls",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
    "application/vnd.oasis.opendocument.text": "odt",
    "image/jpeg": "jpg",
    "image/png": "png",
    "text/html": "html",
}
_FILENAME = re.compile(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', re.IGNORECASE)
_KNOWN_EXT = set(_CONTENT_TYPES.values()) | {"rar", "7z", "txt", "rtf", "ods", "jpeg"}


def detect_extension(head: bytes, content_type: str | None, disposition: str | None) -> str:
    """Extensao do arquivo baixado. O conteudo manda (o PNCP serve tudo como
    octet-stream com frequencia); depois o nome do Content-Disposition; depois o
    Content-Type. Sem pista: `bin`."""
    if head.startswith(b"%PDF"):
        return "pdf"
    named = None
    match = _FILENAME.search(disposition or "")
    if match and "." in match.group(1):
        candidate = match.group(1).rsplit(".", 1)[1].strip().lower()
        if candidate in _KNOWN_EXT:
            named = "jpg" if candidate == "jpeg" else candidate
    if head.startswith(b"PK"):  # zip, docx, xlsx e odt sao todos zip
        return named if named in {"docx", "xlsx", "odt", "ods", "zip"} else "zip"
    if head.startswith(b"\xd0\xcf\x11\xe0"):
        return named if named in {"doc", "xls"} else "doc"
    if head.startswith(b"Rar!"):
        return "rar"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith(b"\x89PNG"):
        return "png"
    if named:
        return named
    ctype = (content_type or "").split(";")[0].strip().lower()
    return _CONTENT_TYPES.get(ctype, "bin")


# --- o que pedir ao LLM ---------------------------------------------------------

#: O PDF custa caro na entrada; a saida e so a lista de itens, com chaves curtas.
EXTRACTION_PROMPT = (
    "O documento anexo e uma ata de registro de precos, um contrato, uma nota de empenho "
    "ou uma autorizacao de fornecimento de um orgao publico brasileiro.\n"
    "Tarefa: listar os ITENS que o documento registra, contrata ou empenha.\n"
    "Regras:\n"
    "- Um objeto por item, na ordem em que aparecem. Nao invente nem agrupe itens.\n"
    "- `desc`: a descricao do item como esta no documento, completa (especificacao "
    "tecnica inclusive), sem resumir nem reescrever. Nao copie clausulas, cabecalhos "
    "ou texto que nao seja do item.\n"
    "- `n`: numero do item como aparece; `lote`: lote ou grupo, se houver.\n"
    "- `marca`: marca e modelo, se informados.\n"
    "- `un`: unidade de fornecimento; `qtd`: quantidade; `vu`: valor unitario; "
    "`vt`: valor total do item. Numeros em formato decimal com ponto (1234.56), sem "
    "simbolo de moeda.\n"
    "- `forn`: CNPJ ou CPF do fornecedor do item, so digitos, quando o documento tem "
    "mais de um fornecedor; senao null.\n"
    "- Campo ausente no documento: null.\n"
    "- `fornecedor`: CNPJ ou CPF (so digitos) do fornecedor do documento, se for unico.\n"
    "- Documento sem lista de itens: devolva `itens` vazio e diga por que em `sem_itens`: "
    "`so_valor_global` (e a ata, o contrato ou o empenho, mas so informa o objeto e o "
    "valor total, sem itens discriminados), `outro_documento` (nao e o instrumento: "
    "portaria, oficio, publicacao em diario oficial, extrato, termo de convocacao, "
    "manifestacao, folha de assinatura) ou `ilegivel` (nao foi possivel ler o conteudo). "
    "Nesse caso informe tambem `valor_global`, o valor total do documento, se houver.\n"
    "- Com itens na lista, nao envie `sem_itens` nem `valor_global`.\n"
    "Formato: JSON minificado, em uma unica linha, sem espacos nem quebras de linha "
    "entre os elementos. Omita as chaves cujo valor seria null.\n"
    "Responda so o JSON."
)

_NULLABLE_STRING = {"type": ["string", "null"]}
_NULLABLE_NUMBER = {"type": ["number", "null"]}
EXTRACTION_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "fornecedor": _NULLABLE_STRING,
        "sem_itens": _NULLABLE_STRING,
        "valor_global": _NULLABLE_NUMBER,
        "itens": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "n": _NULLABLE_STRING,
                    "lote": _NULLABLE_STRING,
                    "desc": {"type": "string"},
                    "marca": _NULLABLE_STRING,
                    "un": _NULLABLE_STRING,
                    "qtd": _NULLABLE_NUMBER,
                    "vu": _NULLABLE_NUMBER,
                    "vt": _NULLABLE_NUMBER,
                    "forn": _NULLABLE_STRING,
                },
                "required": ["desc"],
            },
        },
    },
    "required": ["itens"],
}
ITEM_KEYS = ("n", "lote", "desc", "marca", "un", "qtd", "vu", "vt", "forn")


#: Por que um documento voltou sem itens (`file_extractions.empty_reason`).
EMPTY_REASONS = ("so_valor_global", "outro_documento", "ilegivel")


@dataclass(frozen=True)
class Extraction:
    fornecedor: str | None
    itens: list[dict[str, Any]]
    #: so quando `itens` vem vazio: o motivo (EMPTY_REASONS) e o valor total citado
    empty_reason: str | None = None
    global_value: float | None = None


def _digits(value: Any) -> str | None:
    digits = re.sub(r"\D", "", str(value)) if value is not None else ""
    return digits or None


def _ni(value: Any) -> str | None:
    """CNPJ ou CPF: so digitos, no maximo 14. Mais que isso e resposta degenerada do
    modelo (ja veio um campo com milhares de zeros) e vira None."""
    digits = _digits(value)
    return digits if digits and len(digits) <= 14 else None


def _number(value: Any) -> float | None:
    """Numero finito ou None. O modelo ja devolveu preco com centenas de digitos, que
    o Python le como infinito e o Postgres recusa no JSONB."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        text = str(value).strip().replace("R$", "").replace(" ", "")
        if "," in text:  # 1.234,56
            text = text.replace(".", "").replace(",", ".")
        try:
            number = float(text)
        except ValueError:
            return None
    return number if math.isfinite(number) else None


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def parse_extraction(text: str) -> Extraction:
    """Resposta do modelo -> itens normalizados. ValueError se nao for o JSON pedido.
    Tolera cerca de ```json e numero em formato brasileiro; item sem `desc` cai."""
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*|\s*```$", "", cleaned)
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"resposta nao e JSON: {exc}") from exc
    if isinstance(data, list):
        data = {"itens": data}
    if not isinstance(data, dict) or not isinstance(data.get("itens"), list):
        raise ValueError("resposta sem a lista `itens`")
    itens: list[dict[str, Any]] = []
    for raw in data["itens"]:
        if not isinstance(raw, dict):
            continue
        desc = _text(raw.get("desc"))
        if not desc:
            continue
        itens.append(
            {
                "n": _text(raw.get("n")),
                "lote": _text(raw.get("lote")),
                "desc": desc,
                "marca": _text(raw.get("marca")),
                "un": _text(raw.get("un")),
                "qtd": _number(raw.get("qtd")),
                "vu": _number(raw.get("vu")),
                "vt": _number(raw.get("vt")),
                "forn": _ni(raw.get("forn")),
            }
        )
    reason = global_value = None
    if not itens:
        reason = (_text(data.get("sem_itens")) or "").lower()
        reason = reason if reason in EMPTY_REASONS else None
        global_value = _number(data.get("valor_global"))
    return Extraction(
        fornecedor=_ni(data.get("fornecedor")),
        itens=itens,
        empty_reason=reason,
        global_value=global_value,
    )


# --- custo ----------------------------------------------------------------------

#: Dolares por 1 milhao de tokens (entrada, saida), tabela padrao do Google em
#: 2026-11-19 (https://aistudio.google.com/docs/pricing). O "pensamento" e cobrado
#: como saida. O 3.8-flash dobra em 2027-01-01. Modelo fora daqui: custo desconhecido.
GEMINI_PRICES_USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash-lite": (0.10, 0.40),
    "gemini-3.1-flash-lite": (0.25, 1.50),
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3-flash-preview": (0.50, 3.00),
    "gemini-3.6-flash": (0.75, 3.75),
    "gemini-3.8-flash": (0.75, 3.75),
    "gemini-4-hydrogen": (1.50, 7.50),
}


#: O modo de lote do Gemini cobra metade do preco de tabela.
BATCH_PRICE_FACTOR = 0.5
#: Teto de saida maximo que as novas tentativas alcancam (ver `output_cap`).
MAX_OUTPUT_CAP = 64000


def extraction_cost_usd(
    model: str, input_tokens: int, output_tokens: int, thought_tokens: int = 0, *, batch: bool = False
) -> float | None:
    prices = GEMINI_PRICES_USD_PER_MTOK.get(model)
    if prices is None:
        return None
    cost = (input_tokens * prices[0] + (output_tokens + thought_tokens) * prices[1]) / 1_000_000
    return cost * BATCH_PRICE_FACTOR if batch else cost


def output_cap(base: int | None, attempts: int) -> int | None:
    """Teto de tokens de saida da tentativa: dobra a cada tentativa anterior (16 mil, 32
    mil, 64 mil). O teto baixo na primeira limita o prejuizo quando o modelo dispara a
    repetir texto; o documento grande de verdade, cortado na primeira, passa na seguinte."""
    if not base:
        return base
    return min(max(base, MAX_OUTPUT_CAP), base * 2 ** max(0, attempts))


# --- estatisticas ---------------------------------------------------------------


@dataclass
class DownloadStats:
    selected: int = 0
    downloaded: int = 0
    errors: int = 0
    bytes: int = 0
    by_ext: dict[str, int] = field(default_factory=dict)
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "selected": self.selected,
            "downloaded": self.downloaded,
            "errors": self.errors,
            "bytes": self.bytes,
            "by_ext": dict(self.by_ext),
            "seconds": round(self.seconds, 1),
        }


@dataclass
class ExtractionStats:
    model: str = ""
    selected: int = 0
    extracted: int = 0
    without_items: int = 0
    #: dos sem itens, quantos por motivo (EMPTY_REASONS; None = modelo nao disse)
    empty_reasons: dict[str, int] = field(default_factory=dict)
    errors: int = 0
    items: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    thought_tokens: int = 0
    cost_usd: float = 0.0
    cost_known: bool = True
    cost_cap_reached: bool = False
    seconds: float = 0.0
    batch: bool = False
    #: so no modo de lote: lotes ainda em processamento e arquivos neles
    pending_batches: int = 0
    pending_files: int = 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "model": self.model,
            "batch": self.batch,
            "pending_batches": self.pending_batches,
            "pending_files": self.pending_files,
            "selected": self.selected,
            "extracted": self.extracted,
            "without_items": self.without_items,
            "empty_reasons": dict(self.empty_reasons),
            "errors": self.errors,
            "items": self.items,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "thought_tokens": self.thought_tokens,
            "cost_usd": round(self.cost_usd, 4) if self.cost_known else None,
            "cost_cap_reached": self.cost_cap_reached,
            "seconds": round(self.seconds, 1),
        }
