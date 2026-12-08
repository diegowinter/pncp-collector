"""`pdf_tools` contra o poppler de verdade. Sem poppler na maquina, os testes sao pulados:
o caminho comum (PDF inteiro) nao depende dele."""

import pytest

from pncp_collector.pdf_tools import Poppler, Unreadable, as_pdf_or_text

poppler = Poppler()
needs_poppler = pytest.mark.skipif(not poppler.available, reason="poppler nao instalado")


def make_pdf(pages: int) -> bytes:
    """PDF minimo, valido, com `pages` paginas e o texto "Pagina N item colete" em cada uma."""
    objects: list[bytes] = []
    kids = " ".join(f"{4 + 2 * n} 0 R" for n in range(pages))
    objects.append(b"<< /Type /Catalog /Pages 2 0 R >>")
    objects.append(f"<< /Type /Pages /Kids [{kids}] /Count {pages} >>".encode())
    objects.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    for n in range(pages):
        stream = f"BT /F1 12 Tf 72 720 Td (Pagina {n + 1} item colete balistico nivel III) Tj ET".encode()
        objects.append(
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents {5 + 2 * n} 0 R "
            f"/Resources << /Font << /F1 3 0 R >> >> >>".encode()
        )
        objects.append(b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream")
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return bytes(out)


@needs_poppler
def test_conta_paginas_divide_em_blocos_e_tira_o_texto(tmp_path):
    path = tmp_path / "doc.pdf"
    path.write_bytes(make_pdf(7))
    assert poppler.pages(path) == 7
    blocks = poppler.split(path, [(1, 3), (3, 6), (7, 7)])
    assert [b[:4] for b in blocks] == [b"%PDF"] * 3
    sizes = []
    for index, block in enumerate(blocks):
        part = tmp_path / f"b{index}.pdf"
        part.write_bytes(block)
        sizes.append(poppler.pages(part))
    assert sizes == [3, 4, 1]
    second = tmp_path / "b1.pdf"
    text = poppler.text(second)
    assert "Pagina 3 item colete" in text and "Pagina 6" in text and "Pagina 7" not in text
    assert text.count("\f") >= 3  # paginas separadas por form feed
    assert poppler.pages(_written(tmp_path, poppler.unite([blocks[0], blocks[2]]))) == 4


def _written(tmp_path, content):
    path = tmp_path / "junto.pdf"
    path.write_bytes(content)
    return path


@needs_poppler
def test_arquivo_que_nao_e_pdf_vira_ilegivel(tmp_path):
    path = tmp_path / "ruim.pdf"
    path.write_bytes(b"%PDF-1.4 conteudo")
    with pytest.raises(Unreadable):
        poppler.pages(path)


def test_formato_sem_conserto_e_zip_vazio():
    with pytest.raises(Unreadable, match="formato_rar"):
        as_pdf_or_text("rar", b"Rar!", poppler)
    with pytest.raises(Unreadable):
        as_pdf_or_text("zip", b"PK nada", poppler)
    assert as_pdf_or_text("txt", "Colete balístico".encode("cp1252"), poppler) == (None, "Colete balístico")
