import json,sys
lock=json.load(open(sys.argv[1]))
pk=lock["packages"]
names=sys.argv[2].split(",")
for n in names:
    e=pk.get("node_modules/"+n)
    if e: print(f"{n}\t{e.get('version')}\t{e.get('license')}\t{e.get('engines',{}).get('node','')}\t{e.get('resolved','')}")
    else: print(f"{n}\tNO-EN-LOCK")
print("lockfileVersion",lock.get("lockfileVersion"),"total paquetes",len(pk)-1)
