"""Spike E0.1/E0.4: aplica en la COPIA del repo los cambios de backend (reautenticación y orden registrada)."""
import pathlib, sys
R = pathlib.Path(sys.argv[1])

def rep(ruta, viejo, nuevo, n=1):
    p = R / ruta; s = p.read_text()
    assert s.count(viejo) == n, (ruta, viejo[:60], s.count(viejo))
    p.write_text(s.replace(viejo, nuevo))

# --- firma.reautenticar: kwarg accion (solo cambia los mensajes) ---
rep("src/api/services/firma.py",
    'def reautenticar(db: Session, usuario_id: int, password: str) -> None:',
    'def reautenticar(db: Session, usuario_id: int, password: str, *, accion: str = "la firma") -> None:')
rep("src/api/services/firma.py",
    'raise ErrorDeDominio(429, "Demasiados intentos de firma con contraseña incorrecta: espere 15 minutos")',
    'raise ErrorDeDominio(429, "Demasiados intentos con contraseña incorrecta: espere 15 minutos")')
rep("src/api/services/firma.py",
    'raise ErrorDeDominio(403, "Contraseña incorrecta: no se registró la firma")',
    'raise ErrorDeDominio(403, f"Contraseña incorrecta: no se registró {accion}")')

# --- telecontrol: orden_registrada, registrada_en, aprobado_por, reautenticación ---
T = "src/api/services/telecontrol.py"
rep(T, 'ESTADOS_FINALES = ("ejecutado", "rechazado", "rollback")', 'ESTADOS_FINALES = ("orden_registrada", "rechazado", "rollback")')
rep(T, 'c.creado_en, c.simulado_en, c.ejecutado_en', 'c.creado_en, c.simulado_en, c.registrada_en, c.aprobado_por')
rep(T, '        "ejecutado_en": _iso(r[11]),\n', '        "registrada_en": _iso(r[11]),\n        "aprobado_por": r[12],\n')
rep(T, '''def aprobar(db: Session, comando_id: int, usuario: dict[str, Any]) -> dict[str, Any]:
    """Aprueba una orden en ``simulacion_exitosa`` y la registra como ``ejecutado``."""
    cmd = db.execute(
        text("SELECT id, estado, valvula_id, estado_solicitado FROM comandos_scada WHERE id = :id"),''',
'''def aprobar(db: Session, comando_id: int, usuario: dict[str, Any], password: str) -> dict[str, Any]:
    """Aprueba una orden en ``simulacion_exitosa`` tras reautenticar y la deja en ``orden_registrada``.

    No hay actuador: la plataforma registra la orden; nunca la da por ejecutada (E0.4).
    """
    from api.services.firma import reautenticar

    cmd = db.execute(
        text("SELECT id, estado, valvula_id, estado_solicitado FROM comandos_scada WHERE id = :id FOR UPDATE"),''')
rep(T, '''    db.execute(
        text("UPDATE comandos_scada SET estado = 'ejecutado', ejecutado_en = NOW() WHERE id = :id"),
        {"id": comando_id},
    )''', '''    reautenticar(db, usuario["id"], password, accion="la aprobación de la orden")
    db.execute(
        text(
            "UPDATE comandos_scada SET estado = 'orden_registrada', registrada_en = NOW(), aprobado_por = :u "
            "WHERE id = :id"
        ),
        {"id": comando_id, "u": usuario["id"]},
    )''')
rep(T, '"SCADA: Comando %d aprobado y ejecutado: %s → %s por %s"', '"SCADA: orden %d aprobada y registrada: %s → %s por %s"')
rep(T, '''                SELECT valvula_id, estado_solicitado, ejecutado_en
                FROM comandos_scada
                WHERE red_id = :mun AND estado = 'ejecutado'
                ORDER BY ejecutado_en DESC LIMIT 1''', '''                SELECT valvula_id, estado_solicitado, registrada_en
                FROM comandos_scada
                WHERE red_id = :mun AND estado = 'orden_registrada'
                ORDER BY registrada_en DESC LIMIT 1''')
rep(T, '"ejecutado_en": _iso(ultimo[2])}', '"registrada_en": _iso(ultimo[2])}')

S = "src/api/schemas/telecontrol.py"
rep(S, '    ejecutado_en: str | None = None\n', '    registrada_en: str | None = None\n    aprobado_por: int | None = None\n')
p = R / S; p.write_text(p.read_text() + '''

class AprobarComandoRequest(BaseModel):
    """Aprobación de una orden: exige volver a escribir la contraseña (E0.1)."""

    password: str = Field(..., min_length=1, max_length=200)
''')

C = "src/api/routers/scada_control.py"
s = (R / C).read_text()
assert "from api.schemas.telecontrol import" in s
rep(C, '@router.post("/comandos/{comando_id}/aprobar", summary="Aprobar y ejecutar comando SCADA", response_model=None)',
       '@router.post("/comandos/{comando_id}/aprobar", summary="Aprobar y registrar una orden de telecontrol", response_model=None)')
rep(C, '''def aprobar_comando(
    comando_id: int,
    request: Request,
''', '''def aprobar_comando(
    comando_id: int,
    body: AprobarComandoRequest,
    request: Request,
''')
rep(C, '''    orden = svc.aprobar(db, comando_id, current_user)
''', '''    try:
        orden = svc.aprobar(db, comando_id, current_user, body.password)
    except ErrorDeDominio as e:
        db.rollback()
        bitacora.registrar(
            bitacora.TELECONTROL_APROBADO,
            request=request,
            usuario=current_user,
            exito=False,
            detalle={"comando_id": comando_id, "estado_http": e.status, "motivo": e.detalle},
        )
        raise
''')
rep(C, 'return {"mensaje": "Comando aprobado y ejecutado", **orden, "estado": "ejecutado"}',
       'return {"mensaje": "Orden registrada", **orden, "estado": "orden_registrada"}')

# --- calibración: contraseña obligatoria ---
K = "src/api/schemas/calibracion.py"
s = (R / K).read_text()
i = s.index("class AprobarRequest")
j = s.index("\n\n\n", i) if "\n\n\n" in s[i:] else len(s)
print("AprobarRequest actual:\n" + s[i:j])
