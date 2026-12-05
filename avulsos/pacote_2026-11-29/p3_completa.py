"""Completa o lote p3_024 (o subagente parou no limite de uso) e padroniza os textos sem
produto ("Item 04", codigo solto): a enriquecida fica com uma frase unica."""
import csv
import json
from pathlib import Path

OUT = Path(__file__).parent
NO_PRODUCT = "Sem descrição do produto no documento"
EXTRA = {
    "ec775cc0d002": "Caminhão 3/4, novo, zero km, cabine simples, motor diesel de no mínimo 4 cilindros e 180 cv, carga seca, carroceria aberta, transmissão manual de no mínimo 5 marchas à frente e 1 à ré, tração 4x2, direção hidráulica ou elétrica, freios ABS, ar-condicionado",
    "ec80ea7fd7d4": "Veículo de 7 lugares, novo, zero km, ano/modelo 2025/2025, motor 1.8 de 105 cv (gasolina) e 110 cv (etanol), transmissão automática de 6 velocidades, airbag duplo, freios ABS, ar-condicionado, direção elétrica ou hidráulica, vidros e travas elétricos, banco da segunda fileira bipartido e rebatível, rodas de liga leve, tanque de no mínimo 50 litros, sensor de estacionamento, câmera de ré",
    "ec812c9e0173": "Van de passageiros com acessibilidade para cadeirante e dispositivo de poltrona móvel, 15 passageiros mais motorista, zero km, ano de fabricação mínimo 2024, motor diesel de no mínimo 135 cv, transmissão manual ou automática, direção hidráulica, freios ABS, airbag, ar-condicionado, porta lateral de correr, cintos individuais em todos os assentos",
    "ec852f08007f": "Utilitário esportivo",
    "ec860dbedbf9": "Caminhão basculante, tração 6x4, PBT homologado de 23.000 kg, potência a partir de 240 cv",
    "ec8d73125cdc": "Carro utilitário de 7 lugares, flex (álcool e gasolina), motor mínimo 1.8, potência mínima de 100 cv, câmbio manual ou automático, direção elétrica ou hidráulica, airbag para motorista e passageiro, freios ABS, ar-condicionado, vidros e travas elétricos, alarme, multimídia, computador de bordo, farol de neblina, cor branca",
    "ec9731206162": "Ambulância tipo B, veículo novo, zero km",
    "ecb0607653f2": "Ambulância UTI tipo D, furgão novo, zero km, ano/modelo mínimo 2025, diesel, potência mínima de 170 cv, torque mínimo de 40,8 kgfm, compartimento de no mínimo 14 m³, PBT mínimo de 4.100 kg, tração traseira, teto alto, transmissão manual de no mínimo 6 marchas, tanque de no mínimo 71 litros, ar-condicionado, sinalizador em barra de LED, cor branca",
    "ecb62324864c": "Veículo monovolume, zero km, adaptado para o transporte de pessoas com deficiência em cadeira de rodas",
}
manifest = json.loads((OUT / "p3_manifest.json").read_text(encoding="utf-8"))
path = OUT / "enriquecida_p3_024.csv"
have = {r["id"]: r["descricao"] for r in csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";")}
have.update(EXTRA)
missing = [k for k in manifest["p3_024"] if k not in have]
assert not missing, missing
with path.open("w", encoding="utf-8", newline="") as handle:
    handle.write("id;descricao\n")
    for k in manifest["p3_024"]:
        handle.write(f"{k};{have[k]}\n")
print("p3_024 completo:", len(manifest["p3_024"]))

# padroniza os sem produto
marks = ("não informad", "sem descrição", "sem características")
fixed = 0
for path in sorted(OUT.glob("enriquecida_p3_*.csv")):
    rows = list(csv.DictReader(path.open(encoding="utf-8-sig", newline=""), delimiter=";"))
    changed = False
    for r in rows:
        d = (r.get("descricao") or "").strip()
        if not d or any(m in d.lower() for m in marks):
            r["descricao"] = NO_PRODUCT
            changed = True
            fixed += 1
    if changed:
        with path.open("w", encoding="utf-8", newline="") as handle:
            handle.write("id;descricao\n")
            for r in rows:
                handle.write(f"{r['id']};{r['descricao']}\n")
print("padronizados como sem produto:", fixed)
