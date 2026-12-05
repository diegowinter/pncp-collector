"""catalogo_viatura.txt -> catalogo_viatura_compacto.txt: tira atributos que nao ajudam a
escolher (dimensoes, cor, sinalizador, ano) e corta cada item em 230 caracteres."""
import re
from pathlib import Path

OUT = Path(__file__).parent
DROP = re.compile(
    r"^(ALTURA|COMPRIMENTO|LARGURA|COR|MATERIAL|FORMATO SINALIZADOR|ESTRUTURA SINALIZADOR|TIPO SINALIZADOR|BALAN[CÇ]O|"
    r"DIST[AÂ]NCIA|ANO|FABRICA[CÇ][AÃ]O|CAPACIDADE TANQUE|CAPACIDADE PORTA|PESO|VOLTAGEM|TENS[AÃ]O|NORMAS|RODAS|PNEUS?|"
    r"TIPO FREIO|FREIOS?|SUSPENS[AÃ]O|QUANTIDADE MARCHAS|TIPO DIRE[CÇ][AÃ]O|TIPO REFRIGERA[CÇ][AÃ]O|ACESS[OÓ]RIOS?|OPCIONAIS|"
    r"CARACTER[IÍ]STICAS ADICIONAIS|CARACTER[IÍ]STICAS OPCIONAIS|EQUIPAMENTOS?)\b", re.I)
lines, count, size = [], 0, 0
for line in (OUT / "catalogo_viatura.txt").read_text(encoding="utf-8").splitlines():
    if "|" not in line:
        lines.append(line)
        continue
    code, body = line.split("|", 1)
    parts = [re.sub(r"\s+", " ", p).strip(" ,") for p in re.split(r"\s,\s|,\s(?=[A-ZÇÃÕÁÉÍÓÚÂÊÔ/ ]{3,}:)", body)]
    kept = [p for p in parts if p and not DROP.match(p)]
    text = ", ".join(kept or parts[:2])[:230]
    lines.append(f"{code}|{text}")
    count += 1
    size += len(text)
(OUT / "catalogo_viatura_compacto.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
print(count, "itens;", sum(map(len, lines)), "caracteres; media", size // count)
print("\n".join(lines[:6]))
print("\n".join(l for l in lines if l.startswith("486536") or l.startswith("634749") or l.startswith("611520")))
