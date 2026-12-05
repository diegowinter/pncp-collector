import sys, re, os
import psycopg
env = open(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\.env", encoding="utf-8").read()
url = re.search(r"^PNCP_DATABASE_URL=(.*)$", env, re.M).group(1).strip().replace("+psycopg", "")
sql = sys.argv[1]
if os.path.exists(sql):
    sql = open(sql, encoding="utf-8").read()
maxw = int(sys.argv[2]) if len(sys.argv) > 2 else 200
with psycopg.connect(url, options="-c default_transaction_read_only=on -c statement_timeout=300000") as c:
    for stmt in [s for s in sql.split(";\n") if s.strip()]:
        cur = c.execute(stmt)
        if cur.description:
            print(" | ".join(d.name for d in cur.description))
            for r in cur.fetchall():
                print(" | ".join(("" if v is None else str(v).replace("\n", " "))[:maxw] for v in r))
            print("--")
