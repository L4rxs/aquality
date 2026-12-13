"""Spike: ajusta en la COPIA las pruebas que cambian con E0.1, E0.2 y E0.4."""
import pathlib, re, sys
R = pathlib.Path(sys.argv[1])
def rep(ruta, viejo, nuevo, n=1):
    p = R / ruta; s = p.read_text()
    assert s.count(viejo) == n, (ruta, viejo[:70], s.count(viejo))
    p.write_text(s.replace(viejo, nuevo))
PW = '"password": "SecureTestPass75!"'
# semana2
F = "tests/test_semana2_aprobacion.py"
s = (R / F).read_text()
s = s.replace('json={"confirmar_sin_validacion": True}', 'json={"confirmar_sin_validacion": True, ' + PW + '}')
s = s.replace("""res = client.post(f"/api/v1/calibracion/{r['calibracion_id']}/aprobar", headers=_auth(admin_token))""",
              """res = client.post(f"/api/v1/calibracion/{r['calibracion_id']}/aprobar", headers=_auth(admin_token), json={""" + PW + "})")
s = s.replace('res = client.post("/api/v1/calibracion/99999999/aprobar", headers=_auth(admin_token))',
              'res = client.post("/api/v1/calibracion/99999999/aprobar", headers=_auth(admin_token), json={' + PW + '})')
s += '''

class TestReautenticacionE0:
    def test_sin_contrasena_422_y_con_contrasena_incorrecta_403(self, client, admin_token, subir_calibracion, calibracion_aislada):
        r = subir_calibracion()
        url = f"/api/v1/calibracion/{r['calibracion_id']}/aprobar"
        original = _bytes(calibracion_aislada.activo)
        assert client.post(url, headers=_auth(admin_token), json={"confirmar_sin_validacion": True}).status_code == 422
        mal = client.post(url, headers=_auth(admin_token), json={"confirmar_sin_validacion": True, "password": "otra"})
        assert mal.status_code == 403 and "la aprobación de la calibración" in mal.json()["detail"]
        assert _bytes(calibracion_aislada.activo) == original
        from api.core.sesiones import cliente_redis
        cliente_redis().delete("aq:firma:fallos:" + str(_uid_admin()))


def _uid_admin():
    from api.core.database import sesion_de_sistema
    with sesion_de_sistema() as db:
        return db.execute(text("SELECT id FROM usuarios WHERE username='test_admin_75'")).scalar()
'''
(R / F).write_text(s)
# f06
F = "tests/test_f06_calibracion.py"
s = (R / F).read_text()
s = s.replace('json={"confirmar_sin_validacion": True, "confirmacion_texto": "si"}', 'json={"confirmar_sin_validacion": True, "confirmacion_texto": "si", ' + PW + '}')
s = s.replace('json={"confirmar_sin_validacion": True, "confirmacion_texto": cal.FRASE_SIN_VALIDACION}', 'json={"confirmar_sin_validacion": True, "confirmacion_texto": cal.FRASE_SIN_VALIDACION, ' + PW + '}')
(R / F).write_text(s)
# f10a
F = "tests/test_f10a_servicios.py"
rep(F, 'calibracion.aprobar(db, 999999999, usuario, False, None)', 'calibracion.aprobar(db, 999999999, usuario, False, None, "ClaveF10a-123")')
rep(F, '''            telecontrol.aprobar(db, cid, usuario)
        assert exc.value.status == 400''', '''            telecontrol.aprobar(db, cid, usuario, "ClaveF10a-123")
        assert exc.value.status == 400''')
rep(F, '''        assert telecontrol.aprobar(db, cid, usuario) == {''', '''        with pytest.raises(ErrorDeDominio) as exc:
            telecontrol.aprobar(db, cid, usuario, "incorrecta")
        assert exc.value.status == 403 and "la aprobación de la orden" in exc.value.detalle
        db.rollback()
        assert telecontrol.obtener(db, cid)["estado"] == "simulacion_exitosa"
        assert telecontrol.aprobar(db, cid, usuario, "ClaveF10a-123") == {''')
rep(F, 'assert telecontrol.obtener(db, cid)["estado"] == "ejecutado"', '''detalle = telecontrol.obtener(db, cid)
        assert detalle["estado"] == "orden_registrada" and detalle["registrada_en"] and detalle["aprobado_por"] == usuario["id"]''')
rep(F, '''            s.execute(text(f"DELETE FROM {tabla} WHERE {col} = :u"), {"u": uid})''',
'''            if tabla == "bitacora_accesos":  # E0.2: la bitácora es inmutable; las pruebas suspenden el disparador
                s.execute(text("ALTER TABLE bitacora_accesos DISABLE TRIGGER tr_bitacora_accesos_inmutable"))
            s.execute(text(f"DELETE FROM {tabla} WHERE {col} = :u"), {"u": uid})
            if tabla == "bitacora_accesos":
                s.execute(text("ALTER TABLE bitacora_accesos ENABLE TRIGGER tr_bitacora_accesos_inmutable"))''')
s = (R / F).read_text()
s = s.replace('for clave in sesiones.cliente_redis().scan_iter("aq:login:fallos:*"):', 'for clave in [*sesiones.cliente_redis().scan_iter("aq:login:fallos:*"), *sesiones.cliente_redis().scan_iter("aq:firma:fallos:*")]:')
(R / F).write_text(s)
print("ok")
