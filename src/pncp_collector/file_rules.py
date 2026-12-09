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
#: O PNCP as vezes serve o PDF em base64 (o arquivo comeca por "%PDF-" codificado). O
#: Gemini recusa ("invalid argument"); `pdf_bytes` devolve o PDF de verdade.
BASE64_PDF_HEAD = b"JVBERi0"
_FILENAME = re.compile(r'filename\*?=(?:UTF-8\'\')?"?([^";]+)"?', re.IGNORECASE)
_KNOWN_EXT = set(_CONTENT_TYPES.values()) | {"rar", "7z", "txt", "rtf", "ods", "jpeg"}


def detect_extension(head: bytes, content_type: str | None, disposition: str | None) -> str:
    """Extensao do arquivo baixado. O conteudo manda (o PNCP serve tudo como
    octet-stream com frequencia); depois o nome do Content-Disposition; depois o
    Content-Type. Sem pista: `bin`."""
    if head.startswith(b"%PDF") or head.startswith(BASE64_PDF_HEAD):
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

def pdf_bytes(content: bytes) -> bytes:
    """O PDF como o Gemini aceita: o arquivo que veio em base64 e decodificado."""
    if content[:16].lstrip().startswith(BASE64_PDF_HEAD):
        import base64
        import binascii

        try:
            return base64.b64decode(content, validate=False)
        except (binascii.Error, ValueError):
            return content
    return content


#: Versao do pedido. Muda quando o texto ou o esquema mudam; fica gravada em
#: `file_extractions.checks.prompt`. So o documento lido com versao anterior pode voltar
#: ao Gemini por reprovacao do conferidor (`extraction_rules.reread_reason`).
#: 1 = pedido de 2026-11-19; 2 = fase 4 do plano (2026-12-07).
PROMPT_VERSION = 2

#: Tipo real do documento, que o modelo informa em `tipo` (`checks.real_type`).
REAL_TYPES = ("ata", "contrato", "nota_empenho", "termo_aditivo", "autorizacao_fornecimento", "outro")

#: O PDF custa caro na entrada; a saida e so a lista de itens, com chaves curtas.
EXTRACTION_PROMPT = (
    "O documento anexo e uma ata de registro de precos, um contrato, uma nota de empenho "
    "ou uma autorizacao de fornecimento de um orgao publico brasileiro.\n"
    "Tarefa: listar os ITENS que o documento registra, contrata ou empenha.\n"
    "Regras:\n"
    "- Um objeto por item, na ordem em que aparecem. Nao invente nem agrupe itens.\n"
    "- So entram linhas da tabela de itens. Nao sao itens: tabela de orgaos ou secretarias "
    "participantes, dotacao orcamentaria, historico do empenho (\"valor que se empenha "
    "para...\"), linha de total ou subtotal, numero de processo.\n"
    "- `desc`: a descricao do item como esta no documento, completa (especificacao "
    "tecnica inclusive), sem resumir nem reescrever. Nao copie clausulas, cabecalhos "
    "ou texto que nao seja do item.\n"
    "- `n`: numero do item como aparece; `lote`: lote ou grupo, se houver.\n"
    "- `marca`: marca e modelo do item, sempre neste campo quando o documento informa "
    "(coluna propria ou dentro do texto do item).\n"
    "- `un`: unidade de fornecimento; `qtd`: quantidade; `vu`: valor unitario; "
    "`vt`: valor total do item. Numeros em formato decimal com ponto (1234.56), sem "
    "simbolo de moeda.\n"
    "- Tabela com mais de uma coluna de preco: `vu` e o preco REGISTRADO, CONTRATADO ou "
    "ADJUDICADO, nunca o estimado, o de referencia, o de mercado nem o maximo aceitavel.\n"
    "- Copie os valores da propria linha do item. Nao calcule: se o documento nao traz o "
    "total (ou o unitario, ou a quantidade) do item, o campo fica null. Tabela com valor "
    "mensal e valor anual: `vu` e o valor da unidade de fornecimento informada.\n"
    "- `forn`: CNPJ ou CPF do fornecedor do item, so digitos, quando o documento tem "
    "mais de um fornecedor; senao null.\n"
    "- Campo ausente no documento: null.\n"
    "- `fornecedor`: CNPJ ou CPF (so digitos) do fornecedor do documento: a contratada, a "
    "detentora da ata, a credora do empenho. Informe SEMPRE que o documento tiver um so "
    "fornecedor, mesmo que ele apareca so no preambulo ou na assinatura. Nunca o CNPJ do "
    "orgao publico. Com mais de um fornecedor, null aqui e `forn` em cada item.\n"
    "- `tipo`: o que o documento E de verdade, pelo conteudo e nao pelo nome do arquivo: "
    "`ata`, `contrato`, `nota_empenho`, `termo_aditivo` (aditivo, apostilamento ou "
    "prorrogacao de ata ou contrato), `autorizacao_fornecimento` (ordem de compra ou de "
    "fornecimento) ou `outro`.\n"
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
        "tipo": _NULLABLE_STRING,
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
    #: o que o documento e de verdade (REAL_TYPES); None = o modelo nao disse
    real_type: str | None = None


def part_prompt(part: int, parts: int, first_page: int | None = None, last_page: int | None = None) -> str:
    """O pedido de um bloco de paginas de um documento longo."""
    if parts <= 1:
        return EXTRACTION_PROMPT
    pages = f" (paginas {first_page} a {last_page})" if first_page and last_page else ""
    repeated = (
        " A primeira pagina desta parte e a ultima da parte anterior, repetida so para dar "
        "contexto: liste tambem os itens que comecam nela."
        if part > 1
        else ""
    )
    return (
        EXTRACTION_PROMPT
        + f"\nATENCAO: o anexo e a PARTE {part} de {parts} de um documento maior{pages}.{repeated} "
        "A tabela de itens pode comecar sem cabecalho e continuar de outra parte: use a "
        "ordem das colunas que aparece. Liste TODOS os itens cujo numero, preco ou "
        "quantidade aparecem nesta parte, mesmo que a descricao comece antes ou termine "
        "depois dela (copie o trecho da descricao que aparece). Linha sem preco e sem "
        "quantidade (especificacao tecnica de anexo, termo de referencia, lista de "
        "coberturas ou de exigencias) nao e item. Parte sem nenhum item: `itens` vazio, "
        "sem `sem_itens`."
    )


def text_prompt(text: str, part: int = 1, parts: int = 1) -> str:
    """O pedido quando o documento vai como texto (PDF bloqueado, DOCX, TXT)."""
    return (
        part_prompt(part, parts)
        + "\nO documento vem abaixo como TEXTO extraido do arquivo original: as tabelas "
        "podem estar desalinhadas, com as celulas separadas por espacos ou por ` | `.\n"
        "<<<DOCUMENTO\n" + text + "\nDOCUMENTO>>>"
    )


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


_EXPONENT = re.compile(r"^([-+]?\d+(?:\.\d+)?)[eE]-\d+$")


def _json_float(literal: str) -> float:
    """Numero com casa decimal do JSON do modelo. Preco e quantidade nunca vem com
    expoente negativo; quando vem, e lixo de geracao colado num numero certo
    ("72000.00E-20", "28100.005000000002E-15", fase 8): vale a mantissa."""
    found = _EXPONENT.match(literal)
    return float(found.group(1)) if found else float(literal)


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
        data = json.loads(cleaned, parse_float=_json_float)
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
    real_type = (_text(data.get("tipo")) or "").lower()
    return Extraction(
        fornecedor=_ni(data.get("fornecedor")),
        itens=itens,
        empty_reason=reason,
        global_value=global_value,
        real_type=real_type if real_type in REAL_TYPES else None,
    )


#: quantas linhas do fim de um bloco e do comeco do seguinte podem ser a mesma linha
OVERLAP_WINDOW = 12


def lot_key(value: Any) -> str:
    """O lote para comparar: o numero dele ("LOTE 01: VEICULOS LEVES" e "01" sao o mesmo
    lote), ou o texto quando nao ha numero."""
    text = " ".join(str(value or "").lower().split())
    found = re.search(r"\d+", text)
    return (found.group(0).lstrip("0") or "0") if found else text


def _same_line(a: dict[str, Any], b: dict[str, Any]) -> bool:
    """A mesma linha do documento lida em dois blocos vizinhos: mesmo numero (e lote),
    sem preco que discorde, e ou algum preco igual, ou o comeco da descricao igual. Com
    numero em um bloco so, basta o comeco da descricao; sem numero nos dois, exige
    tambem preco igual."""

    def norm(value: Any) -> str:
        return " ".join(str(value or "").lower().split())

    def agree(key: str) -> bool | None:
        x, y = a.get(key), b.get(key)
        if x is None or y is None:
            return None
        return abs(float(x) - float(y)) <= max(0.011, 0.001 * abs(float(x)))

    prices = [agree("vu"), agree("vt")]
    if False in prices:
        return False
    shorter, longer = sorted((norm(a.get("desc"))[:30], norm(b.get("desc"))[:30]), key=len)
    same_start = len(shorter) >= 10 and longer.startswith(shorter)  # a leitura cortada traz so o comeco
    number_a, number_b = norm(a.get("n")).lstrip("0"), norm(b.get("n")).lstrip("0")
    if number_a and number_b:
        # o lote so desempata quando os dois blocos o leram: o cabecalho do lote fica numa
        # pagina so, e o bloco que nao a viu devolve o item sem lote
        lote_a, lote_b = lot_key(a.get("lote")), lot_key(b.get("lote"))
        if number_a != number_b or (lote_a and lote_b and lote_a != lote_b):
            return False
        return True in prices or same_start
    if number_a or number_b:  # um dos blocos viu a linha sem o numero (ele esta na outra pagina)
        return same_start
    return True in prices and same_start


def merge_extractions(parts: Sequence[Extraction]) -> Extraction:
    """Junta as leituras dos blocos de um documento longo, na ordem dos blocos.

    Os itens sao concatenados; a linha da pagina repetida entre dois blocos entra uma vez
    (`_same_line`), e a que escapar o conferidor marca `repetida`. Fornecedor e tipo: o primeiro bloco que informar; se
    dois blocos derem fornecedores diferentes, o documento fica sem fornecedor unico. O
    motivo de "sem itens" so vale quando nenhum bloco trouxe item."""
    if len(parts) == 1:
        return parts[0]
    itens: list[dict[str, Any]] = []
    for part in parts:
        # Os blocos se sobrepoem em uma pagina (`page_blocks`): a linha lida duas vezes
        # entra uma vez so, com a descricao mais completa, na posicao da primeira leitura.
        tail = range(max(0, len(itens) - OVERLAP_WINDOW), len(itens))
        for position, item in enumerate(part.itens):
            twin = next((i for i in tail if _same_line(itens[i], item)), None) if position < OVERLAP_WINDOW else None
            if twin is None:
                itens.append(item)
            elif len(item.get("desc") or "") > len(itens[twin].get("desc") or ""):
                itens[twin] = {key: item.get(key) if item.get(key) is not None else value for key, value in itens[twin].items()}
            else:
                itens[twin] = {key: value if value is not None else item.get(key) for key, value in itens[twin].items()}
    suppliers = list(dict.fromkeys(p.fornecedor for p in parts if p.fornecedor))
    reason = global_value = None
    if not itens:
        reasons = [p.empty_reason for p in parts if p.empty_reason]
        reason = next((r for r in EMPTY_REASONS if r in reasons), None)
        global_value = next((p.global_value for p in parts if p.global_value is not None), None)
    return Extraction(
        fornecedor=suppliers[0] if len(suppliers) == 1 else None,
        itens=itens,
        empty_reason=reason,
        global_value=global_value,
        real_type=next((p.real_type for p in parts if p.real_type), None),
    )


# --- por onde o arquivo vai (plano do pipeline, fase 4) ---------------------------

#: limite do envio inline ao Gemini (o base64 acrescenta 33%); igual a gemini.MAX_INLINE_BYTES
MAX_INLINE_BYTES = 18 * 1024 * 1024
#: limite de um PDF na Files API do Gemini: acima disso o arquivo nao tem caminho
MAX_UPLOAD_BYTES = 50 * 1024 * 1024
#: paginas por bloco quando a resposta foi cortada: primeiro 5, depois 2
BLOCK_PAGES = (5, 2)
#: paginas que um bloco repete do anterior (`page_blocks`)
BLOCK_OVERLAP = 1
#: "bloco" que e o arquivo inteiro enviado pela Files API (nao cabe inline). Dividir em
#: paginas nao serve para o PDF grande: medido em 2026-12-08, cada pagina separada de um
#: contrato de 22 MB sai com 22 MB, porque as paginas compartilham os mesmos recursos.
UPLOAD = 0
#: teto de saida de um bloco: sobra para 5 paginas de tabela e limita o prejuizo do
#: modelo que dispara a repetir texto
BLOCK_OUTPUT_CAP = 32000
#: tentativas de um caminho de recuperacao (blocos, texto), alem das do caminho comum
RECOVERY_TRIES = 2
#: abaixo disso o texto extraido de um PDF e ruido: o arquivo e imagem
MIN_TEXT_CHARS = 200
#: caracteres por "pagina" de um texto sem paginas (DOCX, TXT)
TEXT_PAGE_CHARS = 4000

KIND_PDF = "pdf"
#: so no pedido (`files.Payload`): PDF enviado antes pela Files API e citado pelo endereco
KIND_UPLOAD = "pdf_arquivo"
KIND_TEXT = "texto"
KIND_UNREADABLE = "ilegivel"

#: extensoes que viram PDF (o ZIP com PDF dentro) ou texto; as demais nao tem conserto aqui
PDF_EXTS = frozenset({"pdf", "zip"})
TEXT_EXTS = frozenset({"docx", "txt"})


@dataclass(frozen=True)
class Route:
    """Como um arquivo vai ao Gemini: PDF ou texto, inteiro ou em blocos de paginas."""

    kind: str
    #: None = inteiro, inline; UPLOAD = inteiro, pela Files API; N = blocos de N paginas
    block_pages: int | None = None
    #: so com `ilegivel`: por que (vai para `checks.unreadable`)
    reason: str | None = None

    @property
    def name(self) -> str:
        if self.block_pages is None:
            return self.kind
        return f"{self.kind}:{'arquivo' if self.block_pages == UPLOAD else self.block_pages}"


def parse_route(name: str | None) -> tuple[str, int | None]:
    kind, _, block = (name or KIND_PDF).partition(":")
    if not block:
        return kind, None
    return kind, UPLOAD if block == "arquivo" else int(block)


def _smaller_block(block: int | None) -> int | None:
    """O proximo tamanho de bloco depois de uma resposta cortada. None = acabou."""
    if block is None or block == UPLOAD:
        return BLOCK_PAGES[0]
    smaller = [size for size in BLOCK_PAGES if size < block]
    return smaller[0] if smaller else None


def next_route(
    ext: str | None,
    size_bytes: int | None,
    status: str | None,
    error: str | None,
    checks: dict[str, Any] | None,
    attempts: int,
    max_attempts: int | None,
) -> Route | None:
    """O proximo caminho de um arquivo baixado, ou None quando nao ha mais o que fazer
    (ja lido, esperando lote, ou esgotou os caminhos). Regra unica: quem escolhe o que
    enviar (`select_files_to_extract`), quem envia (`files.ItemExtractor`) e quem diz se
    o preco ainda espera arquivo (`file_wait_state`) perguntam aqui.

    - nunca tentado: PDF inteiro; PDF acima do limite inline vai inteiro pela Files API
      (`pdf:arquivo`); DOCX e TXT vao como texto; formato sem conserto, ou PDF acima de
      50 MB, e registrado como ilegivel;
    - resposta cortada (MAX_TOKENS): blocos de 5 paginas, depois de 2;
    - bloqueio "recitation": uma tentativa com o texto extraido do PDF;
    - "invalid argument": o PDF pela Files API (o que veio em base64 e decodificado),
      depois o texto;
    - outro erro: o mesmo caminho de novo, ate o limite de tentativas;
    - lido com o pedido antigo e reprovado pelo conferidor (`checks.reread`): de novo,
      inteiro, com o pedido novo."""
    checks = checks or {}
    ext = (ext or "").lower()
    if status == "enviado":
        return None
    base = KIND_TEXT if ext in TEXT_EXTS else KIND_PDF
    if status == "ok":
        if checks.get("reread") and int(checks.get("prompt") or 1) < PROMPT_VERSION and ext in PDF_EXTS | TEXT_EXTS:
            return Route(base)
        return None
    if ext not in PDF_EXTS | TEXT_EXTS:
        return Route(KIND_UNREADABLE, reason=f"formato_{ext or 'desconhecido'}") if status is None else None
    if status is None:
        if base == KIND_PDF and (size_bytes or 0) > MAX_UPLOAD_BYTES:
            return Route(KIND_UNREADABLE, reason="grande_demais")
        if base == KIND_PDF and (size_bytes or 0) > MAX_INLINE_BYTES:
            return Route(KIND_PDF, UPLOAD)
        return Route(base)
    last_kind, last_block = parse_route(checks.get("route") or base)
    text = error or ""
    if "MAX_TOKENS" in text:
        block = _smaller_block(last_block)
        return Route(last_kind, block) if block is not None else None
    if "recitation" in text.lower():
        return Route(KIND_TEXT, last_block) if last_kind == KIND_PDF else None
    if "limite do envio inline" in text:
        return Route(KIND_PDF, UPLOAD) if last_block is None and last_kind == KIND_PDF else None
    if "invalid argument" in text.lower():
        if last_kind == KIND_PDF:
            return Route(KIND_PDF, UPLOAD) if last_block is None else Route(KIND_TEXT)
        return None
    recovery = bool(checks.get("route")) and checks["route"] != base
    tries = int(checks.get("route_tries") or 0) if recovery else attempts
    limit = RECOVERY_TRIES if recovery else max_attempts
    if limit is not None and tries >= limit:
        return None
    return Route(last_kind, last_block)


def page_blocks(pages: int, block_pages: int, overlap: int = BLOCK_OVERLAP) -> list[tuple[int, int]]:
    """Faixas (primeira, ultima) de paginas, comecando em 1. Do segundo bloco em diante a
    faixa comeca `overlap` paginas antes: a linha de tabela que atravessa a quebra (a
    descricao numa pagina, o numero e o preco na seguinte) aparece inteira em um deles.
    Medido em 2026-12-07: sem a pagina repetida, um contrato de 27 paginas perdeu 2 de 36
    itens."""
    size = max(1, block_pages)
    overlap = min(overlap, size - 1)  # bloco de uma pagina nao repete nada
    return [(max(1, first - overlap), min(pages, first + size - 1)) for first in range(1, pages + 1, size)]


def text_pages(text: str) -> list[str]:
    """Texto -> "paginas". O `pdftotext` separa as paginas com form feed; texto sem
    paginas (DOCX, TXT) e fatiado em pedacos de TEXT_PAGE_CHARS, em quebra de linha."""
    if "\f" in text:
        return [page for page in text.split("\f") if page.strip()]
    pages: list[str] = []
    current: list[str] = []
    size = 0
    for line in text.splitlines():
        if current and size + len(line) > TEXT_PAGE_CHARS:
            pages.append("\n".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    if current:
        pages.append("\n".join(current))
    return [page for page in pages if page.strip()]


def part_key(key: str, part: int, parts: int) -> str:
    """Chave de um bloco dentro do lote: a do arquivo, mais `#parte/partes`."""
    return key if parts <= 1 else f"{key}#{part}/{parts}"


def split_part_key(key: str) -> tuple[str, int, int]:
    """(chave do arquivo, parte, partes). Chave sem `#` e o arquivo inteiro."""
    base, _, suffix = key.partition("#")
    if not suffix:
        return base, 1, 1
    part, _, parts = suffix.partition("/")
    try:
        return base, int(part), int(parts)
    except ValueError:
        return base, 1, 1


def skip_contract(cover_supplier: Any, winners: Sequence[Any]) -> bool:
    """Contrato que nao vale ler: a capa diz o fornecedor e ele nao venceu nenhum item
    ativo da compra. Nenhuma regra do casamento liga um documento assim a um preco (todas
    exigem o fornecedor). Sem fornecedor na capa, ou sem vencedor conhecido, le-se."""
    supplier = _digits(cover_supplier)
    known = [w for w in (_digits(w) for w in winners) if w]
    if not supplier or not known:
        return False
    root = supplier[:8] if len(supplier) == 14 else None
    return not any(w == supplier or (root and len(w) == 14 and w[:8] == root) for w in known)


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
