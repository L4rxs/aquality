"""npm registry: fecha de publicación (time[ver]), licencia y engines de la versión resuelta en package-lock."""
import json, sys, urllib.request, urllib.parse
for arg in sys.argv[1:]:
    name, ver = arg.rsplit("@", 1)
    u = "https://registry.npmjs.org/" + urllib.parse.quote(name, safe="@")
    try:
        d = json.load(urllib.request.urlopen(u, timeout=30))
        v = d["versions"].get(ver, {})
        lic = v.get("license"); lic = lic.get("type") if isinstance(lic, dict) else lic
        print(f"NPM {name}@{ver}\tpublicado={d['time'].get(ver,'?')[:10]}\tlicense={lic}\tengines={v.get('engines',{}).get('node','')}\tdeprecated={v.get('deprecated','')[:90]!r}\tlatest={d.get('dist-tags',{}).get('latest')}")
    except Exception as e:
        print(f"NPM {name}@{ver} ERROR {e}")
