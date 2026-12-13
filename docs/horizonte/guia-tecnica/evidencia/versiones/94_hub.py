"""Docker Hub: fecha last_updated y digest de una etiqueta; o las últimas etiquetas que casan con un patrón."""
import json, sys, urllib.request, re
def get(u):
    with urllib.request.urlopen(u, timeout=30) as r: return json.load(r)
for arg in sys.argv[1:]:
    repo, _, tag = arg.partition(":")
    ns = repo if "/" in repo else "library/" + repo
    if tag.startswith("~"):  # patrón
        pat = re.compile(tag[1:]); res=[]
        u = f"https://hub.docker.com/v2/repositories/{ns}/tags?page_size=100&ordering=last_updated"
        d = get(u)
        for t in d["results"]:
            if pat.fullmatch(t["name"]): res.append((t["name"], t["last_updated"][:10]))
        print(f"HUB {repo} etiquetas ~{tag[1:]} (más recientes primero): {res[:8]}")
    else:
        try:
            t = get(f"https://hub.docker.com/v2/repositories/{ns}/tags/{tag}")
            amd = [i for i in t.get("images", []) if i.get("architecture") == "amd64"]
            print(f"HUB {repo}:{tag} last_updated={t['last_updated'][:10]} digest_indice={t.get('digest')} amd64_size_MB={round(amd[0]['size']/1e6) if amd else '?'}")
        except Exception as e:
            print(f"HUB {repo}:{tag} ERROR {e}")
