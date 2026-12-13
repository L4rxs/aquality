"""Imprime versión y licencia desde importlib.metadata para los paquetes dados (argumentos)."""
import importlib.metadata as md, sys
for n in sys.argv[1:]:
    try:
        m = md.metadata(n)
        lic_e = m.get("License-Expression"); lic = (m.get("License") or "").splitlines()[0][:70] if m.get("License") else None
        cls = [c.split(" :: ")[-1] for c in m.get_all("Classifier") or [] if c.startswith("License")]
        files = [str(f) for f in (md.files(n) or []) if any(k in str(f).upper() for k in ("LICENSE", "COPYING", "NOTICE"))][:4]
        print(f"META {n}=={m['Version']} | License-Expression={lic_e} | License={lic!r} | Classifier={cls} | archivos={files}")
    except md.PackageNotFoundError:
        print(f"META {n}: NO INSTALADO")
