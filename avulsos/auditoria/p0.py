import pickle, sys
from collections import Counter
from pathlib import Path
S = Path(sys.argv[1]); ext = pickle.load(open(S/"ext.pkl","rb"))
print(ext[0]["storage_key"], ext[0]["size_bytes"], ext[0]["url"])
mt = [e for e in ext if e["fin"]=="MAX_TOKENS"]
print("MAX_TOKENS:", Counter((e["status"], bool(e["item_count"])) for e in mt), "itens salvos:", sum(e["item_count"] or 0 for e in mt))
nn = [e for e in ext if e["fin"] is None]
print("fin None:", Counter((e["status"], e["empty_reason"], bool(e["item_count"])) for e in nn).most_common(6))
import os
root = Path(r"c:\Users\diego\Documents\dev\plaseg\pncp-collector\data\arquivos")
print(os.listdir(root)[:5])
p = root / ext[0]["storage_key"]; print(p, p.exists())
