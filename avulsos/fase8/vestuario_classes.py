"""Fase 8, vestuario: classes do catalogo das descricoes do piloto que ficaram de fora
(`fora_escopo:*`) e classes do catalogo com nome de farda, bota, bone. So leitura.

    uv run python avulsos/fase8/vestuario_classes.py
"""
from sqlalchemy import text

from pncp_collector.config import settings
from pncp_collector.db import build_engine

with build_engine(settings).connect() as conn:
    print("== retidos do vestuario por motivo e classe da decisao ==")
    for row in conn.execute(text(
        """select p.reason, d.class_code, c.name, count(*), min(left(d.descricao_especifica, 90))
             from price_status p
             left join description_decisions d on d.description_key = p.description_key
             left join catalog_classes c on c.class_code = d.class_code
            where p.category = 'vestuario_operacional' and p.status <> 'publicado'
            group by 1, 2, 3 order by 4 desc limit 60""")):
        print(row)
    print("\n== classes do catalogo por nome ==")
    for row in conn.execute(text(
        """select c.class_code, c.name, c.category, c.item_count, c.context
             from catalog_classes c 
            where c.tipo = 'material' and c.name ~* '(unifor|fard|gandol|bota|botin|coturn|bone|bonÉ|quepe|boina|calca|calça|camis|jaqueta|cinto|luva|meia|vestu|gorro|chapeu|chapéu|capa|colete|joelheir|cotoveleir|balaclava)'
            order by 2""")):
        print(row)
