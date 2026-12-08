"""Dividir um PDF em blocos de paginas, tirar o texto dele e abrir os arquivos que nao
sao PDF (plano do pipeline, fase 4). Tudo local e sem custo; as regras de quando usar cada
coisa estao em `file_rules.next_route`.

O PDF e tratado pelo poppler (`pdfinfo`, `pdfseparate`, `pdfunite`, `pdftotext`), que e
dependencia do sistema: no Windows, `winget install oschwartz10612.Poppler`; no Linux,
`apt install poppler-utils`. Sem ele, os caminhos de recuperacao ficam esperando
(`PopplerMissing`) e o caminho comum (PDF inteiro) segue igual.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path
from xml.etree import ElementTree

from .file_rules import pdf_bytes

TIMEOUT = 300
_W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


class PopplerMissing(RuntimeError):
    """O poppler nao foi encontrado: nada e gravado, o arquivo espera a proxima rodada."""


class Unreadable(RuntimeError):
    """O arquivo nao tem conserto por aqui; o motivo vai para `checks.unreadable`."""


def _find(directory: str | None) -> Path | None:
    """Pasta dos executaveis do poppler: a configurada, o PATH, e por ultimo o lugar em
    que o winget instala (terminal aberto antes da instalacao nao tem o PATH novo)."""
    name = "pdfseparate.exe" if os.name == "nt" else "pdfseparate"
    if directory:
        return Path(directory) if (Path(directory) / name).exists() else None
    found = shutil.which("pdfseparate")
    if found:
        return Path(found).parent
    local = os.environ.get("LOCALAPPDATA")
    if os.name == "nt" and local:
        hits = sorted(Path(local, "Microsoft", "WinGet", "Packages").glob(f"*Poppler*/**/{name}"))
        if hits:
            return hits[-1].parent
    return None


class Poppler:
    def __init__(self, directory: str | None = None) -> None:
        self._configured = directory
        self._dir: Path | None = None
        self._looked = False

    @property
    def directory(self) -> Path | None:
        if not self._looked:
            self._dir, self._looked = _find(self._configured), True
        return self._dir

    @property
    def available(self) -> bool:
        return self.directory is not None

    def _run(self, tool: str, *args: str) -> subprocess.CompletedProcess[bytes]:
        if self.directory is None:
            raise PopplerMissing("poppler nao encontrado (PNCP_POPPLER_DIR ou PATH)")
        exe = self.directory / (f"{tool}.exe" if os.name == "nt" else tool)
        done = subprocess.run([str(exe), *args], capture_output=True, timeout=TIMEOUT, check=False)
        if done.returncode != 0:
            raise Unreadable(f"{tool}: {done.stderr.decode('utf-8', 'replace').strip()[:200] or done.returncode}")
        return done

    def pages(self, path: Path) -> int:
        out = self._run("pdfinfo", str(path)).stdout.decode("utf-8", "replace")
        found = re.search(r"^Pages:\s+(\d+)", out, re.MULTILINE)
        if not found:
            raise Unreadable("pdfinfo: sem numero de paginas")
        return int(found.group(1))

    def split(self, path: Path, blocks: list[tuple[int, int]]) -> list[bytes]:
        """O PDF de cada faixa de paginas (primeira, ultima), na ordem dada. As paginas
        sao separadas numa chamada so (o `pdfseparate` le o arquivo inteiro a cada vez, e
        num PDF de 20 MB isso leva minutos) e depois juntadas por faixa."""
        out: list[bytes] = []
        if not blocks:
            return out
        low, high = min(first for first, _ in blocks), max(last for _, last in blocks)
        with tempfile.TemporaryDirectory(prefix="pncp-pdf-") as folder:
            self._run("pdfseparate", "-f", str(low), "-l", str(high), str(path), str(Path(folder) / "p-%d.pdf"))
            for first, last in blocks:
                pages = [str(Path(folder) / f"p-{n}.pdf") for n in range(first, last + 1)]
                if len(pages) == 1:
                    out.append(Path(pages[0]).read_bytes())
                else:
                    block = Path(folder) / f"b-{first}-{last}.pdf"
                    self._run("pdfunite", *pages, str(block))
                    out.append(block.read_bytes())
                    block.unlink()
        return out

    def unite(self, files: list[bytes]) -> bytes:
        with tempfile.TemporaryDirectory(prefix="pncp-pdf-") as folder:
            paths = []
            for index, content in enumerate(files):
                path = Path(folder) / f"in-{index}.pdf"
                path.write_bytes(content)
                paths.append(str(path))
            target = Path(folder) / "out.pdf"
            self._run("pdfunite", *paths, str(target))
            return target.read_bytes()

    def text(self, path: Path) -> str:
        """Texto do PDF com o desenho da pagina (`-layout`), paginas separadas por form feed."""
        return self._run("pdftotext", "-layout", "-enc", "UTF-8", str(path), "-").stdout.decode("utf-8", "replace")


# --- arquivos que nao sao PDF -----------------------------------------------------


def docx_text(content: bytes) -> str:
    """Texto de um DOCX, na ordem do documento. Tabela: uma linha por linha da tabela,
    celulas separadas por ` | ` (e onde os itens estao)."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            root = ElementTree.fromstring(archive.read("word/document.xml"))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError) as exc:
        raise Unreadable(f"docx: {type(exc).__name__}") from exc

    def paragraph(node: ElementTree.Element) -> str:
        parts: list[str] = []
        for child in node.iter():
            if child.tag == f"{_W}t" and child.text:
                parts.append(child.text)
            elif child.tag in (f"{_W}tab", f"{_W}br"):
                parts.append(" ")
        return "".join(parts).strip()

    def cell(node: ElementTree.Element) -> str:
        return " ".join(filter(None, (paragraph(p) for p in node.iter(f"{_W}p"))))

    lines: list[str] = []
    body = root.find(f"{_W}body")
    for block in body if body is not None else ():
        if block.tag == f"{_W}p":
            text = paragraph(block)
            if text:
                lines.append(text)
        elif block.tag == f"{_W}tbl":
            for row in block.iter(f"{_W}tr"):
                cells = [cell(c) for c in row.findall(f"{_W}tc")]
                if any(cells):
                    lines.append(" | ".join(cells))
    return "\n".join(lines)


def zip_members(content: bytes) -> tuple[list[bytes], list[bytes]]:
    """(PDFs, DOCX) de dentro de um ZIP, na ordem dos nomes."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = sorted(n for n in archive.namelist() if not n.endswith("/"))
            pdfs = [archive.read(n) for n in names if n.lower().endswith(".pdf")]
            docs = [archive.read(n) for n in names if n.lower().endswith(".docx")]
    except (zipfile.BadZipFile, RuntimeError, NotImplementedError) as exc:  # senha, metodo sem suporte
        raise Unreadable(f"zip: {type(exc).__name__}") from exc
    return pdfs, docs


def plain_text(content: bytes) -> str:
    for encoding in ("utf-8", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1", "replace")


def as_pdf_or_text(ext: str, content: bytes, poppler: Poppler) -> tuple[bytes | None, str | None]:
    """O arquivo baixado como (PDF, None) ou (None, texto). `Unreadable` quando nao da.

    PDF em base64 e decodificado; ZIP entrega o PDF de dentro (varios PDFs sao juntados
    num so) ou o texto do DOCX de dentro."""
    ext = (ext or "").lower()
    if ext == "pdf":
        return pdf_bytes(content), None
    if ext == "docx":
        return None, docx_text(content)
    if ext == "txt":
        return None, plain_text(content)
    if ext == "zip":
        pdfs, docs = zip_members(content)
        if len(pdfs) == 1:
            return pdf_bytes(pdfs[0]), None
        if pdfs:
            return poppler.unite([pdf_bytes(p) for p in pdfs]), None
        if docs:
            return None, "\n".join(docx_text(d) for d in docs)
        raise Unreadable("zip sem pdf nem docx")
    raise Unreadable(f"formato_{ext or 'desconhecido'}")
