import pathlib, sys
R = pathlib.Path(sys.argv[1])
def rep(ruta, viejo, nuevo, n=1):
    p = R / ruta; s = p.read_text()
    assert s.count(viejo) == n, (ruta, viejo[:60], s.count(viejo))
    p.write_text(s.replace(viejo, nuevo))
C = "src/api/routers/calibration.py"
rep(C, "    body: AprobarRequest | None = None,\n", "    body: AprobarRequest,\n")
rep(C, '''    confirmar = bool(body and body.confirmar_sin_validacion)
    texto = body.confirmacion_texto if body else None
    resultado = svc.aprobar(db, calibracion_id, current_user, confirmar, texto)
''', '''    confirmar = body.confirmar_sin_validacion
    texto = body.confirmacion_texto
    try:
        resultado = svc.aprobar(db, calibracion_id, current_user, confirmar, texto, body.password)
    except ErrorDeDominio as e:
        db.rollback()
        bitacora.registrar(
            bitacora.CALIBRACION_APROBADA,
            request=request,
            usuario=current_user,
            exito=False,
            detalle={"calibracion_id": calibracion_id, "estado_http": e.status, "motivo": e.detalle},
        )
        raise
''')
s = (R / C).read_text()
if "from api.core.errores import ErrorDeDominio" not in s:
    rep(C, "from api.core import bitacora\n", "from api.core import bitacora\nfrom api.core.errores import ErrorDeDominio\n")
