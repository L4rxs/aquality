"""Consulta PyPI JSON: última versión estable, fecha de subida, licencia declarada, requires_python, wheels cp314/abi3/py3."""
import json, sys, urllib.request, datetime, re
from packaging.version import Version

def get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)

def info(pkg, ver=None):
    d = get(f"https://pypi.org/pypi/{pkg}/json")
    if ver is None:
        vers = []
        for v, files in d["releases"].items():
            try: pv = Version(v)
            except Exception: continue
            if pv.is_prerelease or pv.is_devrelease or not files: continue
            if all(f.get("yanked") for f in files): continue
            vers.append(pv)
        ver = str(max(vers))
    dv = get(f"https://pypi.org/pypi/{pkg}/{ver}/json")
    i = dv["info"]; files = dv["urls"]
    up = min((f["upload_time_iso_8601"] for f in files), default="?")
    tags = sorted({f["filename"] for f in files})
    cp314 = [t for t in tags if "cp314" in t and "manylinux" in t and "x86_64" in t]
    abi3 = [t for t in tags if "abi3" in t and "manylinux" in t and "x86_64" in t]
    pure = [t for t in tags if t.endswith("-none-any.whl")]
    py3plat = [t for t in tags if "-py3-none-" in t and "manylinux" in t and "x86_64" in t]
    sdist = [t for t in tags if t.endswith((".tar.gz", ".zip"))]
    lic_expr = i.get("license_expression")
    lic = (i.get("license") or "")[:60].replace("\n", " ")
    cls = [c.split(" :: ")[-1] for c in i.get("classifiers", []) if c.startswith("License")]
    whl = "cp314-linux" if cp314 else ("abi3-linux" if abi3 else ("py3-none-manylinux" if py3plat else ("py3-none-any" if pure else ("SOLO-SDIST" if sdist else "?"))))
    print(f"{pkg}\t{ver}\t{up[:10]}\tlicense_expression={lic_expr}\tlicense={lic!r}\tclassifiers={cls}\trequires_python={i.get('requires_python')}\twheel={whl}\thome={i.get('project_urls') and (i['project_urls'].get('Source') or i['project_urls'].get('Repository') or i['project_urls'].get('Homepage'))}")

if __name__ == "__main__":
    print(f"# Consulta PyPI JSON, {datetime.datetime.now(datetime.UTC).isoformat()} — https://pypi.org/pypi/<pkg>/<ver>/json")
    for arg in sys.argv[1:]:
        p, _, v = arg.partition("==")
        try: info(p, v or None)
        except Exception as e: print(f"{p}\tERROR {e}")
