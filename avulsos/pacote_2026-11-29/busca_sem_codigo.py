from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

SEARCHES = {
    "lancador 40mm": r"LAN[CÇ]ADOR.*(40|37)",
    "lancador nao letal / byrna": r"LAN[CÇ]ADOR.*(N[AÃ]O LETAL|MENOS LETAL|PIMENTA|ESFER)|BYRNA|PROJETOR.*(ESFERA|PIMENTA)",
    "municao 10mm / impacto controlado": r"(10 ?MM).*(ELAST|BORRACHA|IMPACTO|N[AÃ]O LETAL)|IMPACTO CONTROLADO",
    "luz e som projetil 40": r"(PROJ[EÉ]TIL|MUNI[CÇ][AÃ]O|CARTUCHO).*LUZ E SOM|LUZ E SOM.*(40|37)",
    "hidrojato": r"HIDROJAT|HIDRO ?JATEAMENTO|SUC[CÇ][AÃ]O.*V[AÁ]CUO|V[AÁ]CUO.*SUC",
}
with build_engine(settings).connect() as c:
    for name, pattern in SEARCHES.items():
        rows = c.execute(text("""select i.codigo, c.name, c.category, left(i.descricao, 220) from catalog_items i
            join catalog_classes c on c.tipo=i.tipo and c.class_code=i.class_code
            where i.tipo='material' and upper(i.descricao) ~ :p order by c.category nulls last limit 12"""), {"p": pattern}).all()
        print(f"\n== {name}: {len(rows)}")
        for r in rows:
            print("  ", r)
