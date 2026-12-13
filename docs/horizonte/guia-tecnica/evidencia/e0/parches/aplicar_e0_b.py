import pathlib, sys
R = pathlib.Path(sys.argv[1])
def rep(ruta, viejo, nuevo, n=1):
    p = R / ruta; s = p.read_text()
    assert s.count(viejo) == n, (ruta, viejo[:60], s.count(viejo))
    p.write_text(s.replace(viejo, nuevo))
C = "src/api/routers/scada_control.py"
rep(C, "from api.core import bitacora\n", "from api.core import bitacora\nfrom api.core.errores import ErrorDeDominio\n")
rep(C, "from api.schemas.telecontrol import OperarValvulaRequest, RechazoRequest",
       "from api.schemas.telecontrol import AprobarComandoRequest, OperarValvulaRequest, RechazoRequest")
K = "src/api/schemas/calibracion.py"
rep(K, '''            "Si llega, debe ser exactamente la de `frase_confirmacion` del detalle."
        ),
    )
''', '''            "Si llega, debe ser exactamente la de `frase_confirmacion` del detalle."
        ),
    )
    password: str = Field(..., min_length=1, max_length=200, description="E0.1: contraseña de quien aprueba (reautenticación).")
''')
S = "src/api/services/calibracion.py"
rep(S, '''    confirmar_sin_validacion: bool,
    confirmacion_texto: str | None,
) -> dict[str, Any]:
    """Promueve el candidato a modelo activo y encola la re-simulación interactiva.
''', '''    confirmar_sin_validacion: bool,
    confirmacion_texto: str | None,
    password: str,
) -> dict[str, Any]:
    """Promueve el candidato a modelo activo y encola la re-simulación interactiva.
''')
rep(S, '''    from api.tasks.calibration import AprobacionError, aprobar_calibracion

    try:
        resultado''', '''    from api.services.firma import reautenticar
    from api.tasks.calibration import AprobacionError, aprobar_calibracion

    reautenticar(db, usuario["id"], password, accion="la aprobación de la calibración")
    try:
        resultado''')
