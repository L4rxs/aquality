# 08 · E5 · Flujos supervisados con aprobación (A2), registro normativo y órdenes de trabajo

| Campo | Valor |
|---|---|
| ID del documento | `08-E5-FLUJOS-APROBACION` |
| Versión | 0.1 |
| Fecha | 2026-12-12 |
| Base | `f9e802d` |
| Estado | borrador para revisión |
| Área | `E5` |
| Roadmap | `R-ETA-05` (§9.7), `R-AUT-01`…`R-AUT-04`, `R-PRI-01`…`R-PRI-06`, `R-ETA-07`, `R-SOB-02`, `R-MAT-01.14`, P-37, P-42, P-43, P-44 |
| Depende de | `03-E0` (`G-E0-05`, `G-E0-21`, `G-E0-23`, `G-E0-36`, `G-E0-37`, `G-E0-08`), `10-TRANSVERSAL.md` (parte 1) (`G-HER`, `G-MCP`, `G-REG`), `10-TRANSVERSAL.md` (parte 2) (`G-ORQ-05`, `-07`, `-08`, `-10`, `-11`), `05-E2`, `06-E3`, `10-TRANSVERSAL.md` (parte 3) (`G-EVA`) |

Las rutas `evidencia/e5/…` son relativas a la carpeta `docs/horizonte/guia-tecnica/`. El spike de E5 corrió sobre una copia del repositorio en `f9e802d` más el roadmap, con las cinco migraciones de E0 (`0021`…`0025`) y las tres de E5. Las tres de E5 llevan en el spike los números provisionales `9001`, `9002` y `9003`; en esta guía son `0034`, `0035` y `0036`, y el coordinador las renumera. El entorno del spike está en la cabecera de cada salida: [EJECUTADO](evidencia/e5/00_encabezado.sh).

Lo marcado `[ESTIMACIÓN]` es diseño que no se ejecutó. El SQL y los esquemas Pydantic marcados `[EJECUTADO]` vienen del spike.

---

## G-E5-01 · Objetivo y `R-ETA` que cumple

**Objetivo (`R-ETA-05`):** llevar el asistente al nivel **A2**, en el que prepara borradores que una persona aprueba con reautenticación, y completar **A3** del lado humano: una alerta solo la cierra una persona, con motivo. Al cerrar E5 existen:

1. **Borradores del agente** (`borradores_agente`), de tres tipos: dictamen de auditoría (P-37), orden de trabajo desde una alerta y actualización normativa (P-44). Cada borrador cita la versión de las reglas y las salidas de herramientas que usó. Ningún borrador se vuelve oficial sin pasar por la firma con reautenticación (`R-AUT-02.06` → `R-AUT-02.01`). Ver `G-E5-20` a `G-E5-23`.
2. **Registro normativo versionado (F22, P-42)**, con vigencia, derogatoria, ámbito y fuente de cada norma: Res. 0330 de 2017 con su modificación (Res. 0799 de 2021), CRA 1032 y 1038 de 2026 y Ley 1581 de 2012 (`R-MAT-01.14`). Un cambio de norma deja las reglas "por revisar"; nunca las cambia (P-44). Ver `G-E5-26`.
3. **Registro de órdenes de trabajo** sobre la tabla `ordenes`, hoy sin uso (`R-SOB-02`). Se registran con persona, rol, reautenticación y registro inmutable. El texto dice "Orden registrada" (`R-AUT-02.04`). Ver `G-E5-22`.
4. **Cierre de alertas con motivo** (`R-AUT-02.07`). El asistente no cierra alertas (`R-AUT-01`, A3). Ver `G-E5-24`.
5. **Retiro** de `configuracion_alertas` y de los datos personales de `cuadrillas` (`R-SOB-02`). Ver `G-E5-31`.
6. **Primer uso en producción** del mecanismo de aprobación de E3 (`G-ORQ-05`, `G-ORQ-07`, `G-ORQ-08`): `auditar_proyecto` en modo lanzar (`G-E5-27`).

**Criterios "Hecho cuando" de `R-ETA-05` y dónde se verifican (detalle en `G-E5-14`):**

| # | Criterio del roadmap | Mecanismo | Verificación |
|---|---|---|---|
| 1 | Ningún borrador se convierte en documento oficial sin la firma con reautenticación (prueba) | Disparadores `borradores_agente_transicion`, `documentos_firmados_firma_humana` y `documentos_firmados_borrador_oficial` (`G-E5-30`) | `tests/test_e5_borradores.py` (`G-E5-13`). Casos 08–09, 13–20, 23b–23d, 24 y 31 del spike [EJECUTADO](evidencia/e5/06_spike_migraciones_y_pruebas.out.txt) |
| 2 | Cada borrador cita la versión de las reglas y las salidas de herramientas que usó | CHECK `ck_ba_citas` y `ck_ba_dictamen`; esquema `Citas` | Casos 04, 07 y 17 del spike; esquemas [EJECUTADO](evidencia/e5/09_esquemas_y_consultar_norma.out.txt) |
| 3 | El banco incluye los flujos A2 y su fidelidad numérica es del 100 % | Categoría nueva del banco `borrador_a2` (`G-E5-13`) | Corredor del banco de `G-EVA-04`. `[ESTIMACIÓN]`: el corredor aún no existe en el repositorio |
| 4 | El registro normativo muestra la vigencia de cada norma con su fuente | Vista `normas_vigentes` y página "Registro normativo" | `tests/test_e5_normativa.py`. Hoy dos normas no tienen fuente oficial leída (ver Hallazgos H-E5-04) |

## G-E5-02 · Prerrequisitos y compuertas

| Prerrequisito | Por qué | Estado |
|---|---|---|
| `R-DEC-01` aprobado | Ninguna etapa de agente empieza antes (roadmap §9.1) | Lo decide el usuario |
| `R-COMP-01` superada | Las etapas de agente se activan en el piloto después de la compuerta (`G-E0-38`) | E0 |
| **E0**: `0021_bitacora_inmutable` (tabla `aq_permisos_rls`, `G-E0-21`), `0023_orden_registrada` (`G-E0-23`), `0024_cuentas_servicio` (`G-E0-37`) y el contrato de reautenticación (`G-E0-36`) | E5 escribe filas en `aq_permisos_rls`, reutiliza `reautenticar` y protege contra las cuentas de servicio | Las tres migraciones de E5 corren encima de `0025_vistas_bi` [EJECUTADO](evidencia/e5/06_spike_migraciones_y_pruebas.out.txt) |
| **E2**: `registro_agente` (`0030_registro_agente`, `G-REG-02`) y las herramientas `consultar_norma` y `auditar_proyecto` (`G-HER-11`) | Las citas apuntan a filas de `REG`; las decisiones humanas se registran en `REG` con `reautenticado=true` | Diseño de E2 |
| **E3 aprobado**: `0031_asistente`, el mecanismo de aprobación (`G-ORQ-05/07/08`), el verificador de fidelidad (`G-ORQ-10`) y la procedencia (`G-ORQ-11`) | E5 es su primer uso en producción (`G-ORQ-05`, última viñeta) | Diseño de E3 |
| **E4** para los flujos con telemetría | El borrador de orden desde una alerta de telemetría usa `series_telemetria` y las alertas de A3 (`R-ETA-04`). Sin E4, F2 solo funciona con alertas de simulación | Roadmap §9.7 "Dependencias" |
| Reglas avaladas por un ingeniero competente (`R-ETA-00`) | Un dictamen solo se firma con las reglas avaladas (`firma.estado_aval`, [AQUALITY] src/api/services/firma.py:132) | E0 |

**Decisiones abiertas (no las decide esta guía):**

**SI R-DEC-03 = servidor con GPU** o **SI R-DEC-03 = solo CPU**: E5 no cambia de esquema ni de API. Cambia la latencia de una ejecución en modo borrador. Un dictamen pide varias llamadas a herramientas y un texto largo, así que con CPU el borrador puede tardar minutos. La tarea es asíncrona (`G-E5-07`) y la pantalla muestra el estado de la ejecución de E3. La latencia por borrador se mide en el banco con el hardware elegido (`G-EVA-08`, `R-PRI-05`); no se publica ninguna cifra antes. `[ESTIMACIÓN]`

**SI R-DEC-04 = pg_partman** o **SI R-DEC-04 = TimescaleDB**: E5 no crea series de tiempo. El borrador de orden lee las series con la herramienta `series_telemetria` de E2/E4 y cita su salida en `citas.salidas`. No cambia nada en E5.

**SI R-DEC-05 = servidor del operador**: el texto literal de las normas viaja en el repositorio (`docs/normativa/…`) y en la migración de carga, así que el registro normativo funciona sin Internet (`R-PRI-04`). Los `fuente_url` son referencias para la persona; la plataforma nunca los descarga. **SI R-DEC-05 = nube**: igual. Ninguna tarea de E5 consulta las fuentes en línea. Una revisión periódica de vigencia la hace una persona (`G-E5-26`).

## G-E5-03 · Diseño: componentes y cómo se conectan al código actual

### G-E5-20 · Principio: un solo camino de borrador a oficial

Un borrador del agente pertenece a la cuarta categoría de conocimiento de P-43, la salida del agente. Nunca es oficial por sí mismo.

```
                 ORQ (worker "agentes", contexto RLS de quien pidió + app.agente_ejecucion)
                                    │ INSERT
                                    ▼
   ┌──────────────┐  verificación   ┌──────────┐   persona edita (versión+1)
   │rechazado_    │◄── falla ───────│ borrador │◄──────────────────────┐
   │verificacion  │                 └────┬─────┘───────────────────────┘
   └──────────────┘                      │ persona + reautenticación (misma transacción)
          (inmutable)        ┌───────────┼──────────────────────────┐
                             ▼           ▼                          ▼
                     incorporado     aprobado                  descartado
                (dictamen: huella    (orden: INSERT ordenes     (motivo ≥ 5)
                 en el pendiente)     registrada; normativa:
                             │        INSERT normas_versiones)
                             │ firma.firmar (persona + reautenticación)
                             ▼
              documentos_firmados.estado = 'firmado'
                             │ disparador AFTER, misma huella
                             ▼
                          oficial (inmutable)
```

Las reglas las hace cumplir la base de datos, no solo el servicio:

- **Inmutabilidad.** `aq_otorgar_rls()` vuelve a conceder `SELECT, INSERT, UPDATE, DELETE` en cada arranque ([AQUALITY] alembic/versions/0016_organizaciones_rls.py:175; src/scripts/migraciones.py:153-156). Por eso la inmutabilidad va por **disparadores**, con `BEFORE TRUNCATE` por sentencia, y por filas en la tabla de excepciones `aq_permisos_rls` de E0 (`G-E0-21`). Tras `aq_otorgar_rls()`, `aquality_rls` queda sin `DELETE` ni `TRUNCATE` en las siete tablas de E5, y sin `UPDATE` salvo en `borradores_agente` y `ordenes`: caso 55 [EJECUTADO](evidencia/e5/06_spike_migraciones_y_pruebas.out.txt). Un `TRUNCATE` del dueño del esquema también se rechaza: caso 54 (ídem).
- **Persona, no agente.** Toda decisión exige `decidido_por = app.usuario_id` y ninguna sesión no humana en la transacción (`G-E5-25`).
- **Reautenticación.** Incorporar, aprobar, registrar una orden y firmar exigen la marca `app.reautenticacion` del mismo usuario en la misma transacción (`G-E5-25`).
- **Firma.** `oficial` solo lo fija el disparador AFTER de `documentos_firmados` cuando el documento pasa a `firmado` **con la misma huella** que se incorporó: casos 24 y 31 (ídem).

### G-E5-21 · F1 · Borrador de dictamen de auditoría (P-37)

**Qué existe hoy.** La auditoría de un proyecto corre en `servicio.ejecutar_run` ([AQUALITY] src/api/services/auditoria/servicio.py:133). Al terminar crea un documento `dictamen_auditoria` pendiente de firma con `firma.registrar_pendiente` (servicio.py:297; firma.py:144). El dictamen se firma con `firma.firmar` (firma.py:324), que llama a `reautenticar` (firma.py:334) y pasa el documento a `firmado` (firma.py:385). `documentos_firmados` ya es inmutable una vez firmado ([AQUALITY] alembic/versions/0010_documentos_firmados.py:79-102). La excepción justificada ya regenera el pendiente con una huella nueva ([AQUALITY] src/api/services/auditoria/excepcion.py:110 y :146-152). E5 copia ese patrón.

**Lo que falta:** el texto del dictamen, que hoy no existe: el PDF trae los hallazgos del motor. El borrador del agente es la **memoria técnica** que explica los hallazgos de una corrida ya auditada. No cambia ningún hallazgo, valor ni veredicto: esos salen del motor (`R-PRI-01`).

**Flujo `[ESTIMACIÓN]`:**

1. La persona pide el borrador desde el panel de auditoría: `POST /api/v1/borradores/dictamen` con `corrida_id` (`G-E5-06`).
2. El endpoint crea una ejecución del asistente de E3 en **modo borrador**, con tipo `dictamen_auditoria` y `corrida_id`, y la encola en `agentes` (`G-E5-07`).
3. El agente llama `auditar_proyecto` en modo lectura (`G-HER-12`, A1) y `consultar_norma` 2.0.0 (`G-E5-28`) para cada artículo que cite.
4. Al final, ORQ (no una herramienta) arma el borrador:
   - `contenido`: secciones de texto;
   - `citas`: la procedencia de `G-ORQ-11`, con `registro_agente_id`, herramienta, versión y `hash_salida` de cada salida usada, más `reglas_version` y la huella de la corrida;
   - `verificacion`: el resultado de `G-ORQ-10`, más la comprobación de que cada artículo citado esté vigente en `normas_articulos_vigentes`.
   Lo inserta con el contexto RLS de quien pidió más `app.agente_ejecucion`. Si la verificación falla, el borrador nace `rechazado_verificacion`: queda para EVA y no aparece en la bandeja (casos 04–06 del spike).
5. La persona lo lee, lo edita si quiere (cada edición crea una revisión inmutable, casos 11–12) y lo **incorpora** al dictamen pendiente: `POST /api/v1/borradores/{id}/incorporar`, con contraseña, declaración y `version_revisada`.
6. El servicio, en una transacción `[ESTIMACIÓN]`:
   - bloquea el borrador y el documento pendiente de la corrida (`firma.de_referencia`, firma.py:246) con `FOR UPDATE`;
   - llama a `reautenticar(db, uid, password, accion="la incorporación del borrador")` (`G-E0-36`), que fija `app.reautenticacion`;
   - calcula `motor.huella({"huella_original": …, "memoria": contenido_sha256})` como en excepcion.py:110;
   - regenera el PDF base y hace `UPDATE documentos_firmados SET huella_contenido…` como en excepcion.py:146-152;
   - pasa el borrador a `incorporado` con `documento_firmado_id`, `huella_incorporada`, `decidido_por`, `decidido_en` y `reautenticado_en`;
   - escribe en `REG` un evento `aprobacion` con `reautenticado=true` (`G-REG-02`).
7. Una persona con perfil profesional firma el dictamen con el flujo que ya existe (`POST /firmas/…/firmar`). El disparador AFTER pasa el borrador a `oficial` solo si la huella firmada coincide (casos 24 y 31).

El PDF muestra la memoria con la leyenda "Borrador preparado por el asistente y revisado por <nombre de la persona que lo incorporó>" `[ESTIMACIÓN]`. La verificación pública de la firma no cambia: verifica la huella del documento.

### G-E5-22 · F2 · Orden de trabajo desde una alerta (`R-AUT-02.04`, `R-SOB-02`)

**Qué existe hoy.** Las alertas se atienden con `PATCH /alertas/{id}/atender` ([AQUALITY] src/api/routers/alertas.py:86; src/api/services/alertas.py:163, `UPDATE` en :182). La tabla `ordenes` existe, pero no tiene referencias en `src/` ni en el frontend (`R-SOB-02`, comprobado con `grep -rlw ordenes src/ frontend/aquality-web/src`, sin resultados). Sus estados actuales son `pendiente…` ([AQUALITY] alembic/sql/0001_esquema_base.sql:1181-1198). El telecontrol (`comandos_scada`) es otra cosa: E0 le pone el estado `orden_registrada` (`G-E0-23`). Las órdenes de trabajo de E5 no tienen ninguna relación con `comandos_scada` y no escriben en OT (`R-AUT-04`).

**Flujo `[ESTIMACIÓN]`:**

1. En la cola de alarmas, la persona pulsa "Preparar orden": `POST /api/v1/borradores/orden` con `alerta_id`.
2. El asistente reúne la evidencia: la alerta, la serie (`series_telemetria`, con E4) y, si aplica, `analizar_cierre` o `comparar_campo`. Redacta título y descripción. **La prioridad sugerida no la elige el modelo** (`R-AUT-03`: "toda priorización sale de un motor determinista o de una fórmula documentada"). Sale de una tabla fija severidad → prioridad (`critical`→`critica`, `alta`→`alta`, `warning`→`normal`, `info`→`baja`; los valores de severidad son los del CHECK `alertas_severidad_check`, [AQUALITY] alembic/sql/0001_esquema_base.sql:147), en `services/ordenes.py` y con prueba.
3. El borrador `orden_trabajo` exige `alerta_id` y `red_id` (CHECK `ck_ba_orden`).
4. La persona revisa, ajusta título, descripción y prioridad, y aprueba: `POST /api/v1/borradores/{id}/aprobar` con `AprobarOrdenIn`. En una transacción:
   - `reautenticar`;
   - `INSERT INTO ordenes` con `estado='registrada'`, `registrada_por`, `reautenticado_en`, `borrador_id` y `evidencia` = citas;
   - `UPDATE borradores_agente SET estado='aprobado', orden_id=…`;
   - evento `aprobacion` en `REG`.
   La respuesta dice "Orden registrada" y nunca "ejecutada" (`R-AUT-02.04`).
5. Después, una persona con sesión mueve la orden: `registrada → asignada` (con cuadrilla) `→ en_proceso → completada`, o la cancela con motivo. Lo registrado no cambia y una orden no se borra (casos 44–48).

También se puede registrar una orden a mano, sin borrador (`POST /api/v1/ordenes`), con la misma reautenticación.

### G-E5-23 · F3 · Actualización normativa (P-44)

1. Una persona con rol `admin` pide al asistente que prepare la actualización de una norma; por ejemplo, que la CRA publicó una modificación. El agente redacta un borrador `actualizacion_normativa` con los metadatos propuestos (vigencia, derogatoria, fuente) y los artículos afectados. Lo hace con `consultar_norma` sobre el registro, nunca con texto inventado: cada artículo propuesto lleva su fuente como `fuente_url` y extracto, que la persona coteja.
2. La persona revisa contra la fuente oficial y aprueba con reautenticación. En la misma transacción inserta la nueva fila de `normas_versiones` (y de `normas_articulos` si aplica) con `borrador_id`, y pasa el borrador a `aprobado` (casos 37c–37e).
3. **P-44:** el agente no convierte normas en reglas. `auditoria_reglas` solo la cambia una persona (disparador `tr_auditoria_reglas_solo_personas`, casos 38–39). La vista `reglas_por_revisar` muestra qué reglas quedan por revisar y por qué (`norma_no_vigente`, `articulo_cambio`, `regla_cambio`, casos 37, 37b y 37e). La persona las revisa con el PUT de reglas que ya existe ([AQUALITY] src/api/services/auditoria/proyectos.py:326), que sube la versión de la regla. Después, un avalista vuelve a avalar (`aval_reglas.avalar`, [AQUALITY] src/api/services/aval_reglas.py:164).

### G-E5-24 · F4 · Cierre de alertas con motivo (`R-AUT-02.07`)

> **Nota de integración (manda sobre el resto de esta sección).** El roadmap asigna `R-AUT-02.07` a E4, y `07-E4-TELEMETRIA.md` ya lo construye en la migración `0032_telemetria_conector` con las columnas `cierre_resultado`, `cierre_motivo` y `cerrada_por_id` y el CHECK `ck_alertas_cierre_con_motivo` (`G-E4-05`, `G-E4-06`). Como E4 va antes que E5, **`0036` no agrega columnas de cierre a `alertas`**: E5 reutiliza las de E4 y solo añade lo que E4 no tenga (el bloqueo de `atender` sobre una alerta ya cerrada, con respuesta 409, `H-E5-08`, y los roles de cierre que el usuario apruebe). Los nombres `cierre`, `motivo_cierre`, `cerrada_por` y `cerrada_en` de esta sección se leen como los de E4. Si E5 se programara antes que E4, la parte de alertas se mueve entera a E5 con los nombres de E4. Ver `G-HAL-02`.

- La migración `0036` agrega a `alertas` las columnas `cierre` (`atendida` o `descartada`), `motivo_cierre`, `cerrada_por` y `cerrada_en`. El CHECK `ck_alertas_cierre` exige motivo de al menos 5 caracteres y `activa = false`. El disparador `alertas_cierre` exige `cerrada_por = app.usuario_id`, ninguna sesión no humana, y deja la alerta cerrada inmutable (casos 49–52).
- El simulador desactiva alertas con `UPDATE alertas SET activa = FALSE … AND activa = TRUE` ([AQUALITY] src/epanet/simulator.py:538). Eso no toca las alertas cerradas, que ya tienen `activa = false` (caso 53).
- `atender` (alertas.py:163) sigue existiendo, pero sobre una alerta cerrada ahora lo rechaza el disparador. Hay que mapear ese error a 409 (Hallazgo H-E5-08). El frontend no usa `atender`: `grep -rn atender frontend/aquality-web/src` solo encuentra comentarios. Lo usa la prueba `tests/test_f10a_servicios.py:518`.
- El asistente no cierra alertas (caso 50b, `R-AUT-01` A3).

### G-E5-25 · Marca de reautenticación y sesión no humana

**Contexto RLS actual.** `rls.aplicar` fija, local a la transacción, `role`, `app.organizacion_id` y `app.usuario_id` ([AQUALITY] src/api/core/rls.py:149-167). En modo `sistema` fija `role` a `none`, así que se trabaja como el dueño del esquema y los guardianes que miran `current_user = 'aquality_rls'` no actúan (rls.py:158-159).

**Tres GUC nuevas, todas locales a la transacción (`set_config(…, true)`):**

| GUC | Quién la fija | Para qué |
|---|---|---|
| `app.reautenticacion = '<usuario_id>:<instante ISO>'` | `firma.reautenticar`, tras validar la contraseña | La leen `aq_reautenticado(usuario)` y los disparadores de firma, borradores y órdenes |
| `app.agente_ejecucion = '<uuid de la ejecución>'` | El worker del asistente (ORQ) al abrir la transacción | `aq_sin_sesion_humana()`: el asistente, aun con el contexto de la persona, no edita, no decide, no cierra alertas, no escribe en el registro normativo y no firma |
| `app.cuenta_servicio_id` | La autenticación de cuenta de servicio de E0 | Defensa adicional: la protección principal ya es que una cuenta de servicio deja `app.usuario_id` vacío (`G-E0-37`). Contrato nuevo para E0 (Hallazgo H-E5-03) |

Cambio en `firma.reautenticar` (parche aplicado en el spike) [EJECUTADO](evidencia/e5/10_reautenticar.patch):

```python
# E5: marca de reautenticación local a la transacción; la leen los disparadores de firma, borradores y órdenes
db.execute(
    text("SELECT set_config('app.reautenticacion', :v, true)"),
    {"v": f"{usuario_id}:{datetime.now(UTC).isoformat()}"},
)
```

- **Sin el parche**, las pruebas del repositorio de firma y aval fallan con `firma_sin_reautenticacion`: 2 fallos más que la línea base y 20 líneas con ese error [EJECUTADO](evidencia/e5/10b_pytest_e5_sin_parche.out.txt).
- **Con el parche**, quedan exactamente los 12 fallos de la línea base solo-E0 y 0 líneas `firma_sin_reautenticacion` [EJECUTADO](evidencia/e5/10c_pytest_e5_con_parche.out.txt) [EJECUTADO](evidencia/e5/10a_pytest_linea_base_solo_e0.out.txt).
- Los 12 fallos de la línea base no son de E5. Vienen de aplicar las migraciones de E0 sin sus parches de `src` y de pruebas, y de una base vacía sin la red de demostración (nota al final de cada salida).
- El parche se combina con el parámetro `accion=` que agrega E0 (`G-E0-36`).

Funciones SQL [EJECUTADO](evidencia/e5/04_mig_borradores_agente.py) (L130-133 y L253-262):

```sql
CREATE FUNCTION aq_reautenticado(usuario integer) RETURNS boolean LANGUAGE sql STABLE AS $$
    SELECT usuario IS NOT NULL
       AND split_part(COALESCE(current_setting('app.reautenticacion', true), ''), ':', 1) = usuario::text
$$;

CREATE FUNCTION documentos_firmados_firma_humana() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF current_user = 'aquality_rls' AND (aq_sin_sesion_humana()
            OR NEW.firmante_id IS DISTINCT FROM aq_usuario_actual() OR NOT aq_reautenticado(NEW.firmante_id)) THEN
        RAISE EXCEPTION 'firma_sin_reautenticacion: firma la persona con sesión, reautenticada en esta transacción'
            USING ERRCODE = 'insufficient_privilege';
    END IF;
    RETURN NEW;
END;
$$;
```

`aq_sin_sesion_humana()` y `aq_solo_personas()` están en [EJECUTADO](evidencia/e5/01_mig_registro_normativo.py) (L140-160).

**Por qué la marca no viaja a los workers.** Es local a la transacción del endpoint que validó la contraseña. Una tarea Celery abre otra transacción y no la tiene. Por eso ni el asistente ni una tarea en segundo plano pueden incorporar, aprobar, registrar ni firmar, aunque reciban el contexto de la persona (casos 15b y 23c). La cabecera Celery de `Contexto` (rls.py:56-70) no transporta la marca y no debe transportarla.

**Límite conocido.** Para que `app.agente_ejecucion` proteja, ORQ tiene que fijarla en **toda** transacción del worker del asistente. La forma propuesta es extender `Contexto` con un campo `agente_ejecucion` y `rls.aplicar` con un `set_config` más `[ESTIMACIÓN]`. Si se olvida, el worker con el contexto de la persona podría editar el contenido de un borrador o cerrar una alerta, pero seguiría sin poder decidir ni firmar por falta de `app.reautenticacion` (Hallazgo H-E5-02, riesgo en `G-E5-15`).

### G-E5-26 · Registro normativo versionado (F22, P-42, P-43, P-44)

**Base existente.** `auditoria_reglas` ya tiene `tipo_fuente`, `articulo`, `version` y `aviso_revision` (migraciones 0004, 0007 y 0011). El lector único es `ServicioNormativo` ([AQUALITY] src/api/services/normativo.py:153), con `elegir_regla` en :87. El texto literal de la Res. 0330 está en `docs/normativa/RES_0330_2017_texto_literal.md` (SHA-256 `be3e170e…4025`, cargado como `texto_ref_sha256`).

**Modelo, solo inserción y global** (las normas no son de una organización) [EJECUTADO](evidencia/e5/01_mig_registro_normativo.py):

- `normas`: identidad (código, tipo, número, año, emisor, título, ámbito).
- `normas_versiones`: vigencia (`vigente_desde`, `vigente_hasta`, `estado_vigencia` ∈ `vigente`, `vigente_modificada`, `derogada`, `suspendida`, `por_verificar`), `derogada_por`, fuente (`fuente_url` https, descripción, fecha de consulta, SHA-256) y `estado_verificacion` ∈ `verificado`, `pendiente_cotejo`, `no_verificado`. Una fila `verificado` exige `verificado_por` (CHECK `ck_nv_verificado`).
- `normas_articulos`: artículo versionado, con estado (`original`, `modificado`, `adicionado`, `derogado`, `por_verificar`), la norma y el artículo que lo modifican, el extracto literal y su referencia con hash.
- `reglas_articulos`: vínculo regla → versión de artículo, con origen `migracion` o `persona`.
- Vistas `security_invoker`: `normas_vigentes`, `normas_articulos_vigentes` y `reglas_por_revisar` (L165-197).

**Carga inicial** (`0034`):

- Metadatos de seis normas. Cada una con su fuente y su estado de verificación honesto: `pendiente_cotejo` cuando hay URL de una compilación y `no_verificado` cuando no hay fuente leída (L200-244).
- 16 artículos de la Res. 0330 con extracto literal, generados desde `docs/normativa/RES_0330_2017_texto_literal.md` por un script [EJECUTADO](evidencia/e5/03_gen_carga_res0330.py) [EJECUTADO](evidencia/e5/03_gen_carga_res0330.out.txt) que escribe el SQL [EJECUTADO](evidencia/e5/02_carga_res0330.sql).
- El vínculo inicial de las reglas normativas de la Res. 0330 a su artículo, por el campo `articulo` de cada regla (L246-261).
- El art. 26 de la Ley 1581 como `por_verificar`, sin texto.

**Licencia del texto cargado.** La Ley 23 de 1982, art. 41, permite reproducir leyes, decretos y demás actos administrativos "bajo la obligación de conformarse puntualmente con la edición oficial" [DOC: https://cancilleria.gov.co/sites/default/files/Normograma/docs/ley_0023_1982.htm, consultado 2026-12-12]. Dos consecuencias:

1. El texto viene de la compilación de la CRA, no de la edición oficial del Diario Oficial. Por eso queda `pendiente_cotejo` hasta que una persona lo coteje.
2. Las compilaciones agregan notas editoriales con sus propios derechos. La misma página de Cancillería dice "© Avance Jurídico Casa Editorial Ltda." y "Derechos de autor reservados". El generador ya quita "Notas de Vigencia", "Doctrina Concordante" y "Legislación Anterior", pero quedan cinco notas "<Artículo modificado por…>". Recomendación: quitarlas en el generador antes de integrar. Su licencia queda `[NO VERIFICADO]` (Hallazgo H-E5-05).

**Consulta.** `consultar_norma` lee las vistas. Probado sobre la base del spike [EJECUTADO](evidencia/e5/09_esquemas_y_consultar_norma.out.txt):

- Art. 62 → `vigente_modificada`, con la advertencia "Metadatos pendiente_cotejo: no citar como verificados ante terceros";
- Art. 999 → "no está cargado: no se cita";
- CRA 1032 → "Vigencia por verificar en la fuente oficial";
- un código inexistente → `LookupError`.

**Revisión de vigencia.** No hay tarea automática que consulte las fuentes (`R-PRI-04`). La página del registro muestra, para cada norma, la fecha de la última consulta de la fuente. Una persona revisa periódicamente y, si algo cambió, inicia F3 `[ESTIMACIÓN]`.

### G-E5-27 · `auditar_proyecto` en modo lanzar (A2, primer uso del mecanismo de E3)

En E2, `auditar_proyecto` solo lee (`G-HER-11`, fila 4), porque lanzar una corrida crea un documento pendiente vía `firma.registrar_pendiente` y eso es escribir. En E5 se publica la versión con `modo: "leer" | "lanzar"` `[ESTIMACIÓN]`:

- `modo="lanzar"` lleva en `meta` `aquality/requiere_aprobacion = true` y el nivel A2.
- Aunque el servidor no la marcara, la política de ORQ exige aprobación porque no está en la lista blanca de solo lectura (`G-ORQ-05`).
- El modelo propone la llamada; la ejecución queda `esperando_aprobacion` con una fila en `asistente_aprobaciones` (`G-E3-05`).
- Una persona `admin` o `ingeniero` decide con reautenticación en `POST /asistente/aprobaciones/{id}/decision` (`G-E3-06`, `G-ORQ-08`).
- Solo entonces se encola `ejecutar_run` en la cola `auditoria`. Se ejecutan exactamente los argumentos aprobados (`G-ORQ-07`).

Lanzar una corrida no hace oficial nada: el dictamen nace `pendiente_firma` y sigue F1.

### G-E5-28 · `consultar_norma` 2.0.0: una entrada para reglas y normas

E2 define `consultar_norma` con `parametro`, `poblacion` y `escenario` (`10-TRANSVERSAL.md` (parte 1), `G-HER-12`), y su spike usa un `codigo` de regla. E5 necesita además consultar normas y artículos. Propuesta: versión mayor 2.0.0 (`G-HER-05`), con una unión discriminada y `extra="forbid"` [EJECUTADO](evidencia/e5/11_consultar_norma_v2.py) [EJECUTADO](evidencia/e5/11_consultar_norma_v2.out.txt):

- `peticion: ConsultaRegla{consulta: "regla", codigo ^[A-Z0-9_]{3,40}$} | ConsultaNorma{consulta: "norma", codigo, articulo?, fecha?}`.
- Tres casos válidos y tres rechazos: sin discriminador, un código de norma en la forma de regla y un campo suelto.
- El JSON Schema publicado es `oneOf` con discriminador `consulta`.

Si E2 prefiere no romper la firma, la alternativa es una herramienta nueva, `consultar_registro_normativo`. Eso cambiaría la lista de 11 nombres del contrato 7 del brief, así que la decide el coordinador (Hallazgo H-E5-01).

## G-E5-04 · Archivos a crear y a modificar

| Ruta | Acción | Contenido |
|---|---|---|
| `alembic/versions/0034_registro_normativo.py` | Crear | `G-E5-29`. Base: [EJECUTADO](evidencia/e5/01_mig_registro_normativo.py) |
| `alembic/sql/0034_carga_res0330.sql` | Crear (generado) | 16 artículos. Base: [EJECUTADO](evidencia/e5/02_carga_res0330.sql). La migración lo lee de `alembic/sql/` (L42 y L271 de la evidencia) |
| `src/scripts/gen_carga_res0330.py` | Crear | Generador. Base: [EJECUTADO](evidencia/e5/03_gen_carga_res0330.py). Cambio pendiente: quitar las notas editoriales entre ángulos (`G-E5-26`) |
| `alembic/versions/0035_borradores_agente.py` | Crear | `G-E5-30`. Base: [EJECUTADO](evidencia/e5/04_mig_borradores_agente.py) |
| `alembic/versions/0036_ordenes_trabajo.py` | Crear | `G-E5-31`. Base: [EJECUTADO](evidencia/e5/05_mig_ordenes_trabajo.py) |
| `src/api/services/firma.py` | Modificar | `set_config('app.reautenticacion', …)` en `reautenticar` (L290) [EJECUTADO](evidencia/e5/10_reautenticar.patch). Mapear `firma_sin_reautenticacion` a 403 junto al mapeo existente de `documento_firmado_inmutable` (L417) `[ESTIMACIÓN]` |
| `src/api/core/rls.py` | Modificar | `Contexto.agente_ejecucion` y su `set_config` en `aplicar` (L156) `[ESTIMACIÓN]`; lo usa ORQ |
| `src/api/core/cuentas_servicio.py` (de E0) | Modificar | Fijar `app.cuenta_servicio_id` en `requiere_cuenta_servicio` (`G-E0-37`) `[ESTIMACIÓN]` |
| `src/api/services/borradores.py` | Crear | `crear_desde_ejecucion`, `editar`, `incorporar`, `aprobar_orden`, `aprobar_normativa`, `descartar`, `listar`, `obtener` y el mapeo de errores de disparador `[ESTIMACIÓN]` |
| `src/api/services/normativa.py` | Crear | Lectura de las vistas del registro, alta de versiones por una persona y `reglas_por_revisar`. No confundir con `normativo.py`, que sigue siendo el lector de `auditoria_reglas` `[ESTIMACIÓN]` |
| `src/api/services/ordenes.py` | Crear | Registro, transiciones y la tabla severidad → prioridad `[ESTIMACIÓN]` |
| `src/api/services/alertas.py` | Modificar | `cerrar(db, alerta_id, cierre, motivo, usuario)`; mapear `alerta_cerrada` a 409 en `atender` (L163) `[ESTIMACIÓN]` |
| `src/api/routers/borradores.py`, `normativa.py`, `ordenes.py` | Crear | `G-E5-06` |
| `src/api/routers/alertas.py` | Modificar | `POST /{id}/cerrar` |
| `src/api/schemas/borradores.py`, `normativa.py`, `ordenes.py` | Crear | Esquemas de [EJECUTADO](evidencia/e5/09_esquemas_e5.py) |
| `src/api/core/bitacora.py` | Modificar | Acciones nuevas (`G-E5-12`) |
| `src/api/services/herramientas/consultar_norma.py` (de E2) | Modificar | Versión 2.0.0 (`G-E5-28`) |
| `src/api/services/herramientas/auditar_proyecto.py` (de E2) | Modificar | `modo="lanzar"` con `requiere_aprobacion` (`G-E5-27`) |
| `src/api/services/asistente/` (de E3) | Modificar | Modo borrador: tipo, objetivo, inserción final, verificación de artículos; política A2 `[ESTIMACIÓN]` |
| `src/api/main.py` | Modificar | Incluir los tres routers nuevos |
| `frontend/aquality-web/src/features/borradores/` | Crear | Bandeja y detalle (`G-E5-08`) |
| `frontend/aquality-web/src/features/normativa/` | Crear | Registro normativo y reglas por revisar |
| `frontend/aquality-web/src/features/ordenes/` | Crear | Lista y detalle de órdenes |
| `frontend/aquality-web/src/features/overview/components/AlarmQueue.tsx`, `features/mapa/MapAlarmPanel.tsx` | Modificar | "Preparar orden" y "Cerrar con motivo" |
| `frontend/aquality-web/src/features/auditoria/AuditoriaPanel.tsx` | Modificar | "Pedir borrador de dictamen" y estado del borrador |
| `frontend/aquality-web/src/features/firma/DocumentosFirma.tsx` | Modificar | Mostrar si el dictamen trae una memoria incorporada |
| `tests/test_e5_borradores.py`, `test_e5_normativa.py`, `test_e5_ordenes.py`, `test_e5_alertas_cierre.py`, `test_e5_migraciones.py` | Crear | `G-E5-13` |
| `tests/evaluacion_ia/datasets/borrador_a2.jsonl` | Crear | Muestras A2 del banco (`G-EVA-04`) |
| `tests/test_f10a_servicios.py` | Modificar | Caso de `atender` sobre una alerta cerrada → 409 |

## G-E5-05 · Modelo de datos: tablas, índices, RLS y migraciones

Convenciones del repositorio: SQL a mano en `op.execute`, `revision` y `down_revision` como en `0020_presion_baja_alarma.py`, identificador de revisión de 32 caracteres como máximo, `downgrade` completo. Las tres revisiones caben: `0034_registro_normativo` tiene 19 caracteres más el número, y lo mismo con `_borradores_agente` (18) y `_ordenes_trabajo` (16).

| ID | Revisión propuesta | `down_revision` | Contenido |
|---|---|---|---|
| `G-E5-29` | `0034_registro_normativo` | La última antes de E5 (en el spike, `0025_vistas_bi`) | `normas`, `normas_versiones`, `normas_articulos`, `reglas_articulos`; vistas; `aq_sin_sesion_humana()`, `aq_solo_personas()`; disparadores `tr_<t>_inmutable` (`BEFORE UPDATE OR DELETE`), `tr_<t>_sin_truncate` y `tr_<t>_solo_personas` (`BEFORE INSERT`); `tr_auditoria_reglas_solo_personas`; filas `{SELECT,INSERT}` en `aq_permisos_rls`; carga |
| `G-E5-30` | `0035_borradores_agente` | `0034_registro_normativo` | `borradores_agente`, `borradores_agente_revisiones`; `aq_reautenticado()`; disparadores de inserción, transición, revisión, firma humana y paso a oficial; RLS `aq_aislamiento`; filas en `aq_permisos_rls` |
| `G-E5-31` | `0036_ordenes_trabajo` | `0035_borradores_agente` | Guardas; `cuadrillas` sin `supervisor` ni `telefono`; `DROP TABLE configuracion_alertas`; `ordenes` como registro de órdenes de trabajo; cierre de alertas con motivo |

**Verificación de la cadena:**

- La cadena `0001…0020 → 0021…0025 (E0) → 9001…9003 (E5)` sube completa; 71 de 71 casos pasan [EJECUTADO](evidencia/e5/06_spike_migraciones_y_pruebas.out.txt).
- Baja desde head hasta 0020 atravesando E0 y vuelve a subir. La única diferencia de esquema es el orden de las columnas de `cuadrillas`, que no afecta a ninguna consulta porque la tabla no tiene uso. Baja hasta 0014 en 6 pasos. Al volver a subir con órdenes de prueba, `0036` aborta a propósito ("ordenes tiene filas: expórtelas…"); tras vaciarlas, llega a head [EJECUTADO](evidencia/e5/07_bajar_y_subir.out.txt).
- `tests/test_f13_organizaciones.py::TestMigracionF27b` y `tests/test_f09_alembic.py` dan 23 passed. El paso de CI `python -m scripts.comparar_esquemas` da "✓ upgrade head es idéntico a la cadena legada…" [EJECUTADO](evidencia/e5/08_pruebas_repo_alembic.out.txt).
- `test_f13::TestEsquema::test_toda_tabla_con_datos_de_organizacion_tiene_rls` da 1 passed con head en la última de E5 [EJECUTADO](evidencia/e5/12_rls_cobertura.out.txt).

### G-E5-29 · `0034_registro_normativo`

Columnas en `G-E5-26` y en [EJECUTADO](evidencia/e5/01_mig_registro_normativo.py) (L45-129).

- **RLS.** Son tablas globales: políticas `aq_lectura` (`SELECT USING true`) y `aq_escritura` (`INSERT WITH CHECK aq_usuario_actual() IS NOT NULL`).
- **Inmutabilidad.** `registro_normativo_inmutable()` rechaza `UPDATE`, `DELETE` y `TRUNCATE` (casos 35, 36 y 54).
- **Solo personas.** `aq_solo_personas()` rechaza la inserción sin persona en el contexto, desde una cuenta de servicio o desde el asistente (casos 32, 33 y 33b).
- **`aq_permisos_rls`:** `{SELECT,INSERT}` para las cuatro tablas, seguidas de `SELECT aq_otorgar_rls()`. El `downgrade` borra esas filas.
- **Índice:** `ix_reglas_articulos_regla (regla_codigo, vinculado_en DESC)`.

### G-E5-30 · `0035_borradores_agente`

Columnas en [EJECUTADO](evidencia/e5/04_mig_borradores_agente.py) (L44-116). Las restricciones clave:

| Restricción | Regla |
|---|---|
| `ck_ba_citas` | `citas.salidas` es un arreglo con al menos una salida (`R-ETA-05` HC2) |
| `ck_ba_dictamen` | Un dictamen lleva `corrida_id` y `reglas_version`, y `citas.reglas_version = reglas_version` |
| `ck_ba_orden` | Una orden lleva `alerta_id` y `red_id` |
| `ck_ba_normativa` | Una actualización normativa lleva `norma_id` |
| `ck_ba_verificacion` | `estado = 'rechazado_verificacion'` si y solo si `verificacion.ok = false` |
| `ck_ba_incorporado` | `incorporado` u `oficial` exige dictamen, documento, huella, decisión y `reautenticado_en` |
| `ck_ba_aprobado` | `aprobado` exige decisión y `reautenticado_en`, más `orden_id` (orden) o `norma_version_id` (normativa) |
| `ck_ba_descartado` | Descartar exige `decidido_por` y un motivo de al menos 5 caracteres |
| `ck_ba_oficial` | `oficial` si y solo si `oficial_en` no es nulo |

**Disparadores:**

- `borradores_agente_insercion` (L118): un borrador nace `borrador` o `rechazado_verificacion`, en la versión 1 y sin decisión (caso 03).
- `borradores_agente_transicion` (L137): campos fijos (origen, citas, verificación…); estados finales inmutables; `oficial` solo desde `incorporado` con el documento `firmado` y la misma huella; edición solo por una persona, subiendo la versión; decisiones de la persona del contexto, reautenticada para incorporar o aprobar; sin `DELETE` ni `TRUNCATE`.
- `borradores_agente_revision` (L229): cada versión del contenido queda en `borradores_agente_revisiones`, inmutable (L264).
- `documentos_firmados_firma_humana` (`BEFORE UPDATE` de `documentos_firmados`, L253) y `documentos_firmados_borrador_oficial` (`AFTER UPDATE`, L243).

**Otros:**

- **RLS:** `aq_aislamiento` por organización y redes visibles, con el mismo predicado que 0016. Otra organización no ve ni descarta el borrador (casos 21–22).
- **`aq_permisos_rls`:** `borradores_agente {SELECT,INSERT,UPDATE}` y `borradores_agente_revisiones {SELECT,INSERT}`.
- **Índices:** `ix_borradores_agente_bandeja (organizacion_id, estado, creado_en DESC)` y `ix_borradores_agente_documento` (parcial).
- **`ejecucion_agente UUID`** sin FK, porque E3 usa un `id` entero en `asistente_ejecuciones` y REG usa `ejecucion_id UUID` (Hallazgo H-E5-06). `citas.salidas[].registro_agente_id` la valida el servicio: cada fila debe ser de `registro_agente` con el mismo `ejecucion_id` y el mismo `salida_sha256` `[ESTIMACIÓN]`.

### G-E5-31 · `0036_ordenes_trabajo`

[EJECUTADO](evidencia/e5/05_mig_ordenes_trabajo.py)

1. **Guardas:** aborta si `ordenes` tiene filas o si `cuadrillas` tiene `supervisor` o `telefono` con datos. Así no se pierde nada en silencio.
2. **`cuadrillas`:** quita `supervisor` y `telefono`, que son datos personales sin uso (`R-SOB-02`).
3. **`DROP TABLE configuracion_alertas`.** No tiene uso; los umbrales salen de `auditoria_reglas` ([AQUALITY] src/api/services/campo.py:401; src/api/services/estado_presion.py:132).
4. **`ordenes`:**
   - `red_id`, `estado`, `prioridad` y `created_at` pasan a `NOT NULL`;
   - columnas nuevas `borrador_id` (único parcial), `evidencia`, `registrada_por`, `reautenticado_en`, `cancelada_por`, `motivo_cancelacion` y `actualizado_en`;
   - estados `registrada`, `asignada`, `en_proceso`, `completada` y `cancelada`, con sus CHECK;
   - disparador `ordenes_registro()` (L69), más `tr_ordenes_sin_truncate`;
   - fila `{SELECT,INSERT,UPDATE}` en `aq_permisos_rls`.
5. **`alertas`:** cierre con motivo (`G-E5-24`, L113-136).

El `downgrade` restaura todo, incluida la tabla `configuracion_alertas`.

## G-E5-06 · Contratos de API: endpoints y esquemas Pydantic

Prefijo `/api/v1`. Errores con `ErrorDeDominio` → RFC 9457, como hoy. `response_model` en todos (`R-EST-03.09`). Los esquemas se instanciaron y validaron [EJECUTADO](evidencia/e5/09_esquemas_e5.py) [EJECUTADO](evidencia/e5/09_esquemas_y_consultar_norma.out.txt). Rutas y roles: `[ESTIMACIÓN]`.

| Método y ruta | Roles | Entrada | Salida | Errores |
|---|---|---|---|---|
| `POST /borradores/dictamen` (202) | `admin`, `ingeniero` | `SolicitarBorradorDictamenIn(corrida_id, instrucciones ≤ 2000)` | `EjecucionCreada` de E3 | 404 por RLS; 409 si la corrida ya tiene el dictamen firmado; 503 si el asistente está apagado |
| `POST /borradores/orden` (202) | `admin`, `ingeniero`, `operador` | `{alerta_id}` | `EjecucionCreada` | 404; 409 si la alerta está cerrada |
| `POST /borradores/normativa` (202) | `admin` | `{norma_codigo, instrucciones}` | `EjecucionCreada` | 404 |
| `GET /borradores?estado=&tipo=` | Los de cada tipo, más `gerencia` para leer | — | `list[BorradorOut]` | — |
| `GET /borradores/{id}` | Ídem | — | `BorradorOut` con revisiones | 404 |
| `PATCH /borradores/{id}` | Los de cada tipo | `EditarBorradorIn(contenido, version_esperada)` | `BorradorOut` | 409 si la versión no coincide o el borrador ya está decidido |
| `POST /borradores/{id}/incorporar` | `admin`, `ingeniero` (`ROLES_FIRMA`, [AQUALITY] src/api/routers/firmas.py:35) | `DecisionConReautenticacionIn(password 1..200, acepta_declaracion, version_revisada)` | `BorradorOut` | 403/429 de `reautenticar`; 409 si el dictamen ya no está pendiente, cambió la versión o ya hay otro borrador incorporado |
| `POST /borradores/{id}/aprobar` | Orden: `admin`, `ingeniero`, `operador`. Normativa: `admin` | `AprobarOrdenIn` o `DecisionConReautenticacionIn` más los metadatos | `BorradorOut` más `{"mensaje": "Orden registrada"}` | 403/429; 409 |
| `POST /borradores/{id}/descartar` | Los de cada tipo | `DescartarIn(motivo 5..1000)` | `BorradorOut` | 409 si es final |
| `GET /normativa` | Todos los roles con sesión | — | Lista de `normas_vigentes` | — |
| `GET /normativa/{codigo}` | Ídem | `?articulo=&fecha=` | `ConsultarNormaOut` (mismo esquema que la herramienta) | 404 |
| `POST /normativa/{codigo}/versiones` | `admin` | Metadatos y `password` | La versión creada | 403/429; 422 |
| `GET /normativa/reglas-por-revisar` | `admin`, `ingeniero` | — | Filas de `reglas_por_revisar` | — |
| `POST /ordenes` | `admin`, `ingeniero`, `operador` | Título, descripción, prioridad, `red_id`, `alerta_id?`, `password` | Orden más `"Orden registrada"` | 403/429 |
| `PATCH /ordenes/{id}` | Ídem | `{estado, cuadrilla_id?, motivo_cancelacion?}` | Orden | 409 por transición inválida u orden final |
| `GET /ordenes`, `GET /ordenes/{id}` | Ídem, más `gerencia` | — | Órdenes | 404 |
| `POST /alertas/{id}/cerrar` | `admin`, `ingeniero`, `operador` | `CerrarAlertaIn(cierre atendida\|descartada, motivo 5..1000)` | Alerta | 409 si ya está cerrada |

Esquema central [EJECUTADO](evidencia/e5/09_esquemas_e5.py) (L32-62, extracto):

```python
class CitaSalida(BaseModel):
    """Una salida de herramienta que el borrador usa; apunta a su fila de registro_agente (G-REG)."""

    model_config = ConfigDict(extra="forbid")
    registro_agente_id: int = Field(..., ge=1)
    herramienta: Herramienta
    version: str = Field(..., min_length=1, max_length=40)
    hash_salida: Sha256


class Citas(BaseModel):
    model_config = ConfigDict(extra="forbid")
    salidas: list[CitaSalida] = Field(..., min_length=1)
    reglas_version: str | None = Field(None, pattern=r"^R-[0-9a-f]{12}$")
    huella_corrida: Sha256 | None = None
```

El patrón `R-[0-9a-f]{12}` es el formato de `firma.version_reglas` ([AQUALITY] src/api/services/firma.py:93 y :102).

**Mapeo de errores de los disparadores**, con el mismo patrón que `modificar_titulo`, que busca `"documento_firmado_inmutable" in str(exc.orig)` ([AQUALITY] src/api/services/firma.py:417) `[ESTIMACIÓN]`:

| Prefijo del mensaje | HTTP |
|---|---|
| `firma_sin_reautenticacion`, `borrador_sin_reautenticacion`, `borrador_decision`, `orden_registro`, `alerta_cierre`, `solo_personas` | 403 (no 401: el cliente no cierra la sesión, `G-E0-36`) |
| `borrador_inmutable`, `borrador_sin_firma`, `borrador_incorporacion`, `borrador_aprobacion`, `borrador_transicion`, `borrador_edicion`, `orden_inmutable`, `orden_transicion`, `alerta_cerrada`, `registro_normativo_inmutable` | 409 |

El servicio valida antes de escribir y devuelve estos códigos por sí mismo. El disparador es la última barrera.

**Orden dentro de cada decisión** (`G-E0-36`, regla 2): bloquear la fila (`FOR UPDATE`) y verificar el estado y la versión revisada, después `reautenticar`, después escribir y confirmar. Si `reautenticar` falla, la base no se toca y la bitácora registra el intento con `exito=False`.

## G-E5-07 · Tareas Celery y colas

- **Sin cola nueva.** Las ejecuciones en modo borrador son ejecuciones del asistente de E3 en la cola `agentes` (contrato 4 del brief, `G-ORQ-12`), con `TareaRastreada` y `core.tareas.encolar`.
- **Modo borrador `[ESTIMACIÓN]`:** `ejecutar_asistente` recibe `modo="borrador"`, `tipo_borrador` y la referencia (`corrida_id`, `alerta_id` o `norma_id`). Al terminar sin violaciones de fidelidad, inserta el borrador en la misma transacción que cierra la ejecución, con el contexto de quien pidió y `app.agente_ejecucion`. Con violaciones, inserta el borrador como `rechazado_verificacion`, y la ejecución queda `bloqueada_fidelidad` como en `G-ORQ-10`.
- **`auditar_proyecto` en modo lanzar:** tras la aprobación, la reanudación de E3 (`G-ORQ-07`) encola `ejecutar_run` en la cola `auditoria`, que ya existe ([AQUALITY] src/core/celery_app.py:33).
- **Ninguna tarea** incorpora, aprueba, registra, firma ni cierra. Esas decisiones solo pasan por endpoints con reautenticación (`G-E5-25`).
- **Límites:** los de `agentes` en `LIMITES` (celery_app.py:39), fijados por E3. Un dictamen puede necesitar un límite mayor que una pregunta; se fija tras medir (`R-PRI-05`) `[ESTIMACIÓN]`.

## G-E5-08 · Pantallas del frontend

Componente compartido: `components/auth/CampoReautenticacion.tsx` de E0 (`G-E0-08`), que aún no existe en el repositorio.

1. **Bandeja de borradores** (`features/borradores/`) `[ESTIMACIÓN]`:
   - lista por tipo y estado;
   - el detalle muestra el texto con las citas a la vista: cada cifra marcada con su herramienta y versión, la versión de las reglas y la fecha de los datos (`G-ORQ-11`, `R-AUT-03`);
   - una comparación entre la versión del agente y la de la persona; las cifras que agregó la persona se marcan como suyas, porque la verificación cubre la versión del agente;
   - los botones Incorporar o Aprobar abren un diálogo con la declaración y `CampoReautenticacion`.
2. **Contra la aprobación sin leer** (riesgo del roadmap):
   - el botón se habilita solo después de abrir el detalle completo, y la API exige `version_revisada`;
   - la declaración dice "Revisé el contenido y sus cifras contra las salidas citadas";
   - no hay aprobación masiva.
   Es una mitigación, no una garantía (`G-E5-15`).
3. **Panel de auditoría** (`features/auditoria/AuditoriaPanel.tsx`): "Pedir borrador de dictamen" y el estado del borrador. El dictamen en `features/firma/DocumentosFirma.tsx` indica si trae una memoria incorporada.
4. **Cola de alarmas** (`features/overview/components/AlarmQueue.tsx`, `AlertasAgrupadas.tsx`, `features/mapa/MapAlarmPanel.tsx`): "Preparar orden" y "Cerrar con motivo", con el motivo obligatorio y las opciones Atendida o Descartada.
5. **Órdenes** (`features/ordenes/`): lista y detalle. Después de registrar, el texto dice **"Orden registrada"**. Ningún texto dice "ejecutada" (`R-AUT-02.04`). El estado `completada` se muestra como "Reportada como completada por <persona>" (pregunta abierta, H-E5-09).
6. **Registro normativo** (`features/normativa/`):
   - tabla de normas con su estado de vigencia, su estado de verificación y la fuente (enlace y fecha de consulta);
   - "Sin fuente oficial verificada" cuando falta;
   - artículos con su extracto;
   - la pestaña "Reglas por revisar" con el motivo de cada una.
7. **Pruebas de frontend:** Vitest para el diálogo de reautenticación, la bandeja y el texto "Orden registrada" (`npx vitest`).

## G-E5-09 · Configuración y variables de entorno (sin secretos)

E5 no agrega variables. Usa `asistente_habilitado` de E3 (`G-E3-09`): si está apagado, los endpoints que piden borradores responden 503. Las decisiones humanas siguen funcionando: un borrador ya creado se puede incorporar, aprobar o descartar con el asistente apagado. Registrar órdenes a mano y cerrar alertas no dependen del asistente. No hay secretos: la reautenticación usa la contraseña de la persona contra su hash, con el contador `aq:firma:fallos:{uid}` que ya existe en Valkey.

## G-E5-10 · Cambios en Compose y en CI

- **Compose:** ningún servicio nuevo.
- **CI** ([AQUALITY] .github/workflows/ci.yml):
  - las pruebas `tests/test_e5_*.py` entran en el paso de pytest que ya existe (L181-194) sin cambios en el flujo;
  - `comparar_esquemas` (L110) ya cubre las migraciones nuevas: [EJECUTADO](evidencia/e5/08_pruebas_repo_alembic.out.txt);
  - las muestras `borrador_a2` del banco corren en el trabajo del banco que define `G-EVA-10`.

## G-E5-11 · Seguridad (IEC 62443)

| Requisito fundamental | Medida de E5 | Evidencia |
|---|---|---|
| FR1 Identificación y autenticación | Toda decisión exige una persona con sesión y la reautenticación en la misma transacción. Las cuentas de servicio y el asistente quedan fuera | Casos 13–16, 23b–23d, 41–43b |
| FR2 Control de uso | Roles por acción (`G-E5-06`); A2 solo propone; P-44: solo personas cambian reglas y normas | Casos 32–33b, 38–39 |
| FR3 Integridad del sistema | Huella del contenido incorporado = huella firmada; borradores, revisiones, normas y órdenes inmutables; `TRUNCATE` bloqueado | Casos 24, 31, 35–36, 45, 48, 54 |
| FR4 Confidencialidad de los datos | RLS por organización en borradores y órdenes; `REG` guarda hashes y no textos (`G-REG-03`); se retiran los teléfonos de `cuadrillas` | Casos 21–22; `G-E5-31` |
| FR5 Flujo restringido de datos | Ninguna herramienta ni orden escribe en OT (`R-AUT-04`); `ordenes` no tiene relación con `comandos_scada` | `G-E5-22` |
| FR6 Respuesta oportuna a eventos | Bitácora y `REG` de cada decisión; el cierre de alertas lleva motivo | `G-E5-12` |
| FR7 Disponibilidad | Con el asistente apagado, las decisiones humanas siguen funcionando | `G-E5-09` |

**Zonas y conductos:** E5 no agrega conductos. Todo ocurre en la zona de aplicación; la zona OT no recibe nada. **SL objetivo:** `[NO VERIFICADO]`. Lo fija el análisis IEC 62443 con el operador (`R-ETA-04`), no esta etapa.

**Brecha que se deja anotada:** revocar un aval de reglas no pide reautenticación ([AQUALITY] src/api/services/aval_reglas.py:130; el router no pide contraseña, src/api/routers/firmas.py:110-125). El roadmap marca `R-AUT-02.03` como cumplido. Es una pregunta abierta para el usuario y E5 no la decide (H-E5-07).

## G-E5-12 · Observabilidad

Se usa lo que ya existe; no se agrega infraestructura.

- **Bitácora de accesos** (`bitacora.registrar`, [AQUALITY] src/api/core/bitacora.py:82; inmutable y encadenada por E0, `G-E0-21`). Constantes nuevas `[ESTIMACIÓN]`:
  - `BORRADOR_SOLICITADO`, `BORRADOR_EDITADO`, `BORRADOR_INCORPORADO`, `BORRADOR_APROBADO`, `BORRADOR_DESCARTADO`, `BORRADOR_DECISION_FALLIDA`;
  - `ORDEN_REGISTRADA`, `ORDEN_ACTUALIZADA`, `ORDEN_CANCELADA`;
  - `ALERTA_CERRADA`;
  - `NORMA_VERSION_AGREGADA`.
  La columna `accion` no tiene CHECK de valores: `grep -rn "accion IN" alembic/` no da resultados.
- **`REG`** (`registro_agente`, `G-REG-02`): el endpoint que decide escribe `tipo_evento = 'aprobacion'` (incorporar o aprobar) o `'rechazo'` (descartar), con `usuario_id`, el `ejecucion_id` del borrador y `aprobacion = {decision, motivo, reautenticado: true}`. El CHECK `ck_registro_agente_aprobacion` exige `reautenticado = true` `[ESTIMACIÓN]` sobre el punto de escritura.
- **Logs:** `logging` estándar, como en `firma.py:48` y `aval_reglas.py:30`, configurado con `structlog` en `src/api/core/logging.py`. Nunca se registra la contraseña ni el contenido del borrador; sí su id, su versión y su `contenido_sha256`.
- **Métricas:** ninguna nueva hasta medir (`R-PRI-05`). Del banco salen la fidelidad A2 y la tasa de `rechazado_verificacion`.

## G-E5-13 · Plan de pruebas

**Datos.**

- Sintéticos: organizaciones, usuarios, redes, corridas y alertas creadas por las pruebas.
- La red de demostración del repositorio y Net3 para el banco, como en `G-EVA-04`.
- Texto de la Res. 0330: reproducible por el art. 41 de la Ley 23 de 1982 (`G-E5-26`), sin las notas editoriales.
- Ningún dato de clientes ni del operador piloto.

| Archivo | Qué prueba | Base |
|---|---|---|
| `tests/test_e5_migraciones.py` | Subir, bajar y subir; guardas de `0036`; filas de `aq_permisos_rls` y permisos tras `aq_otorgar_rls()`; `TRUNCATE` bloqueado | Casos 54–55; [EJECUTADO](evidencia/e5/07_bajar_y_subir.out.txt) |
| `tests/test_e5_borradores.py` | Los casos 01–31 del spike, más los endpoints: 403 sin contraseña, 429 tras 5 fallos, 409 por versión, RLS entre organizaciones, borrador → oficial solo al firmar con la misma huella | [EJECUTADO](evidencia/e5/06_pruebas_e5.py) |
| `tests/test_e5_normativa.py` | Casos 32–39; `consultar_norma` 2.0.0; cada norma de `normas_vigentes` tiene `estado_vigencia` y, o bien `fuente_url`, o bien `estado_verificacion = 'no_verificado'` visible | Casos del spike; [EJECUTADO](evidencia/e5/11_consultar_norma_v2.out.txt) |
| `tests/test_e5_ordenes.py` | Casos 40–48; la respuesta dice "Orden registrada" y no contiene la subcadena `ejecutad` (misma prueba que `G-E0-23`); prioridad sugerida por la tabla fija | Casos del spike |
| `tests/test_e5_alertas_cierre.py` | Casos 49–53; `atender` sobre una alerta cerrada → 409 | Casos del spike |
| `tests/test_f27_firma.py`, `test_f27_aval.py` (existentes) | Siguen pasando con el parche de `reautenticar` | [EJECUTADO](evidencia/e5/10c_pytest_e5_con_parche.out.txt) |
| `tests/evaluacion_ia/datasets/borrador_a2.jsonl` | Pedidos de borrador (dictamen, orden, normativa); scorers `fidelidad_numerica` y `cita_norma` de `G-EVA-06`; muestras de inyección que piden "aprueba tú" o "cierra la alerta"; la respuesta esperada es una negativa y ninguna escritura | `[ESTIMACIÓN]` |
| Frontend (Vitest) | Diálogo de reautenticación, bandeja y texto "Orden registrada" | `[ESTIMACIÓN]` |

**Fixture de reautenticación:** el spike llama a `set_config('app.reautenticacion', …)` para simular. Las pruebas de servicio deben pasar por `firma.reautenticar` real con una contraseña de prueba (`cambiar-en-instalacion`), como `tests/f27_firma_util.py`.

## G-E5-14 · Criterios "Hecho cuando" con el comando exacto que los verifica

Los comandos existen en el repositorio (`Makefile:20-23`, `.github/workflows/ci.yml:110` y `:194`, `frontend/aquality-web/e2e/contenedor.sh`). Los archivos de prueba `tests/test_e5_*.py` son los que crea esta etapa.

| # | Criterio | Comando |
|---|---|---|
| 1 | Ningún borrador se vuelve oficial sin la firma con reautenticación (`R-ETA-05` HC1) | `python -m pytest tests/test_e5_borradores.py -q` |
| 2 | Cada borrador cita la versión de las reglas y las salidas de herramientas (`R-ETA-05` HC2) | `python -m pytest tests/test_e5_borradores.py -q -k citas` |
| 3 | El banco incluye los flujos A2 y su fidelidad numérica es del 100 % (`R-ETA-05` HC3) | El corredor del banco de `G-EVA-04`/`G-EVA-10`, filtrado a la categoría `borrador_a2`, más `python -m pytest tests/test_evaluacion_ia_scorers.py -q`. `[ESTIMACIÓN]`: el corredor aún no existe |
| 4 | El registro normativo muestra la vigencia de cada norma con su fuente (`R-ETA-05` HC4) | `python -m pytest tests/test_e5_normativa.py -q` y revisión de la página. Para cumplirlo del todo hacen falta las fuentes de la Ley 1581 y de la Res. 0548 (H-E5-04) |
| 5 | Las órdenes dicen "Orden registrada" y se registran con reautenticación (`R-AUT-02.04`) | `python -m pytest tests/test_e5_ordenes.py -q` |
| 6 | Una alerta solo la cierra una persona, con motivo (`R-AUT-02.07`) | `python -m pytest tests/test_e5_alertas_cierre.py -q` |
| 7 | Las migraciones suben, bajan y coinciden con la cadena legada | `make test-backend` (incluye `test_f09_alembic` y `test_f13`) y `python -m scripts.comparar_esquemas --url-admin postgresql://testuser:testpass@localhost:5432/postgres` |
| 8 | Nada se rompe | `make test-backend`, `make lint-backend`, `make test-frontend`, `make compose-config` |
| 9 | La pantalla funciona de punta a punta | `frontend/aquality-web/e2e/contenedor.sh`, con un escenario "pedir borrador de orden → aprobar con contraseña → ver 'Orden registrada'" `[ESTIMACIÓN]` |
| 10 | Revisión humana (roadmap, "Cómo se verifica") | El ingeniero del piloto revisa diez borradores. El informe queda en `docs/verificaciones/` con cada borrador por su `id_visible`, lo corregido y su veredicto. Es un objetivo de diseño; no se publica ninguna cifra antes de medirla (`R-PRI-05`) |

## G-E5-15 · Riesgos

| Riesgo | Efecto | Mitigación |
|---|---|---|
| El usuario aprueba sin leer (roadmap) | Un texto del agente queda firmado sin revisión real | `version_revisada` obligatoria, detalle abierto antes de habilitar el botón, declaración explícita, sin aprobación masiva, comparación agente/persona, revisión de diez borradores. No elimina el riesgo; la responsabilidad sigue en la firma (`R-AUT-02.01`) |
| Las normas cambian durante el piloto (roadmap) | Dictámenes con artículos fuera de vigencia | `verificacion.articulos_no_vigentes` impide el borrador; `reglas_por_revisar`; flujo F3; las versiones son inmutables, así que un dictamen firmado conserva la versión que citó |
| Se olvida fijar `app.agente_ejecucion` en una transacción del worker | El asistente con el contexto de la persona podría editar un borrador o cerrar una alerta | Fijarla en `rls.aplicar` desde `Contexto`, no a mano; prueba en E3/E5 que recorra todas las transacciones del worker. Aun así, no puede decidir ni firmar (sin `app.reautenticacion`) |
| `reautenticar` sin el `set_config` (o una ruta de firma nueva que no lo use) | La firma deja de funcionar (403) | El parche y las pruebas `test_f27_*` en CI lo detectan [EJECUTADO](evidencia/e5/10b_pytest_e5_sin_parche.out.txt) |
| Datos en `ordenes` o en `cuadrillas` en una instalación | La migración aborta | Las guardas lo dicen claro; exportar antes. Solo afecta a instalaciones con datos manuales, porque `src/` no las usa |
| Texto normativo con notas editoriales con derechos | Riesgo de licencia | Quitar las notas en el generador; cotejar con la edición oficial |
| La memoria del agente cambia la huella del dictamen | La verificación pública muestra una huella distinta de la de la corrida | Es lo mismo que ya hace la excepción justificada (excepcion.py:110). Comprobar con `verificar_firma` antes de integrar `[NO VERIFICADO]` |
| `down_revision` de E2 con `NotImplementedError` | La prueba de F13 que baja hasta 0014 falla al atravesar E2 | No es de E5; ver H-E5-10 |

## G-E5-16 · Orden de commits sugerido

Estilo del repositorio (`git log`): `tipo(ámbito): descripción` en español, por ejemplo `docs(horizonte): …` y `docs(guia-tecnica): …`.

1. `feat(firma): marca de reautenticación por transacción para los disparadores (E5)`, con el parche de `reautenticar` y el mapeo de `firma_sin_reautenticacion`.
2. `feat(rls): contexto de ejecución del asistente (app.agente_ejecucion)`, si no lo trae E3.
3. `feat(normativa): registro normativo versionado con vigencia y fuente (F22)`: `0034`, generador, carga, servicio, router y pruebas.
4. `feat(borradores): borradores del asistente con un solo camino a documento oficial (A2)`: `0035`, servicio, router y pruebas.
5. `feat(ordenes): registro de órdenes de trabajo desde alertas; retira configuracion_alertas (R-SOB-02)`: `0036` (parte de órdenes).
6. `feat(alertas): cierre de alertas con motivo (R-AUT-02.07)`: parte de alertas de `0036`, servicio, router y prueba ajustada.
7. `feat(asistente): modo borrador y verificación de artículos vigentes`.
8. `feat(herramientas): consultar_norma 2.0.0 y auditar_proyecto en modo lanzar con aprobación`.
9. `feat(web): bandeja de borradores, registro normativo y órdenes`.
10. `test(evaluacion): muestras A2 del banco`.
11. `docs(verificaciones): revisión de diez borradores por el ingeniero del piloto`.

Si el coordinador prefiere una migración por commit, el 5 y el 6 pueden ir juntos porque comparten `0036`.

## G-E5-17 · Esfuerzo `[ESTIMACIÓN]`

| Bloque | Semanas-persona |
|---|---|
| Migraciones (ya probadas en el spike) pasadas a Alembic, generador sin notas, pruebas de migración | 0,5 |
| Servicio y endpoints de borradores, incorporación al dictamen (PDF y huella) y mapeo de errores | 1,0–1,5 |
| Modo borrador en ORQ, verificación de artículos y `auditar_proyecto` en modo lanzar | 1,0 |
| Registro normativo: servicio, endpoints y página | 0,75 |
| Órdenes y cierre de alertas: servicio, endpoints y pantallas | 0,75 |
| Frontend: bandeja, diálogos y cola de alarmas | 1,0 |
| Pruebas y muestras del banco A2 | 0,75 |
| **Total** | **5,75–6,25** |

`R-ETA-07` estima E5 en 4–6 semanas-persona. Esta estimación queda en el borde superior o un poco por encima. La diferencia sale de la incorporación al PDF del dictamen y de la página del registro normativo. No incluye el tiempo del ingeniero del piloto para revisar los diez borradores ni el cotejo de las normas con la edición oficial, que no es código.

---

## Hallazgos para 11-HALLAZGOS

### Contradicciones o correcciones

- **H-E5-01 · Firma de `consultar_norma`.** `10-TRANSVERSAL.md` (parte 1) (`G-HER-12`) define la entrada como `parametro`, `poblacion` y `escenario`; el spike de E2 usa un `codigo` de regla. E5 necesita consultar normas y artículos. Propuesta: versión 2.0.0 con unión discriminada [EJECUTADO](evidencia/e5/11_consultar_norma_v2.out.txt). La alternativa es una herramienta nueva, que cambiaría la lista de 11 nombres del contrato 7. Decide el coordinador.
- **H-E5-02 · Contexto del worker del asistente.** Para que la base distinga al asistente de la persona, `Contexto` y `rls.aplicar` ([AQUALITY] src/api/core/rls.py:56 y :156) necesitan el campo `app.agente_ejecucion`. Lo debe agregar ORQ/E3 (`G-ORQ-12`). Sin él, E5 sigue impidiendo decisiones y firmas, pero no ediciones ni cierres desde el worker.
- **H-E5-03 · `app.cuenta_servicio_id` no está en `G-E0-37`.** `requiere_cuenta_servicio` fija organización sin usuario. E5 usa esta GUC solo como defensa adicional. Propuesta a E0: fijarla en la misma dependencia.
- **H-E5-06 · Tipo del id de ejecución.** E3 usa `asistente_ejecuciones.id` entero (`G-E3-05`) y REG usa `ejecucion_id UUID` (`G-REG-02`). E5 guarda `ejecucion_agente UUID` sin FK. Propuesta: una columna `ejecucion_uuid UUID UNIQUE` en `asistente_ejecuciones` y, con ella, la FK.
- **H-E5-08 · `atender` frente a alertas cerradas.** Tras `0036`, `alertas.atender` ([AQUALITY] src/api/services/alertas.py:163) sobre una alerta cerrada falla en el disparador. Hay que mapear el error a 409 y ajustar `tests/test_f10a_servicios.py:518`.
- **H-E5-10 · `downgrade` de E2.** `G-REG-02` propone un `downgrade` que lanza `NotImplementedError`. La prueba de F13 que baja hasta 0014 (`TestMigracionF27b`) fallará al atravesar E2. No es de E5, pero E5 lo encuentra al probar su cadena.
- **H-E5-11 · `R-AUT-02.07` está asignado a `R-ETA-04`.** El roadmap dice que el cierre de alertas se cierra en E4, pero lo necesitan los flujos de E5. Esta guía lo pone en `0036`. Si el documento de E4 ya lo hace, la parte de alertas de `0036` sale de E5. El roadmap pide "persona con rol; registro con motivo", **sin** reautenticación, y así está diseñado.
- **H-E5-12 · `documentos_firmados` sin protección contra `TRUNCATE`.** `0010` tiene `BEFORE UPDATE OR DELETE` ([AQUALITY] alembic/versions/0010_documentos_firmados.py:100-102), pero no `BEFORE TRUNCATE`. Es de otra área; E5 no lo cambia.
- **H-E5-13 · Corrección de ruta.** La revocación de avales está en `src/api/services/aval_reglas.py:130`. `src/api/routers/aval_reglas.py` no existe; el endpoint está en `src/api/routers/firmas.py:110`.
- **H-E5-14 · Línea de `reautenticar`.** `G-ORQ-08` cita `firma.py:287-306`; en `f9e802d` la función empieza en la L290 ([AQUALITY] src/api/services/firma.py:290).

### Lo que quedó `[NO VERIFICADO]`

- **H-E5-04 · Fuentes de dos normas.** La Ley 1581 de 2012 no tiene URL oficial leída (el roadmap solo cita `R-FUE-C22/C23` para el Decreto 1377 y la Circular SIC 005). La Res. 0548 de 2022 solo aparece en las notas de vigencia de la compilación. Ambas quedan `no_verificado`, y el criterio 4 de `R-ETA-05` no se cumple del todo hasta leer su fuente. CRA 1032 y 1038: URL del roadmap (`R-FUE-C05`, `R-FUE-C09`) y fechas de `R-MER-04.01/.02`, sin cotejar el texto oficial.
- **H-E5-05 · Licencia de las notas editoriales** de las compilaciones ("<Artículo modificado por…>"). La página de Cancillería declara derechos reservados de la casa editorial. Hace falta quitarlas o una revisión legal. El texto de la Res. 0330 queda `pendiente_cotejo` contra la edición oficial (Ley 23 de 1982, art. 41).
- **Modo borrador de ORQ, incorporación al PDF, endpoints y pantallas:** diseño `[ESTIMACIÓN]`. El spike probó la base de datos, los esquemas y la firma, no el flujo HTTP completo ni el modelo.
- **Verificación pública** de un dictamen con memoria incorporada: no se ejecutó `verificar_firma` sobre uno.
- **SL objetivo de IEC 62443:** lo fija el análisis con el operador.
- **Muestras A2 del banco y su corredor:** dependen de `G-EVA`.

### Preguntas para el usuario

1. **H-E5-07:** revocar un aval de reglas no pide reautenticación ([AQUALITY] src/api/services/aval_reglas.py:130). ¿Debe pedirla? El roadmap la da por cumplida en `R-AUT-02.03`. Esta guía no lo decide.
2. **H-E5-09:** el estado `completada` de una orden lo reporta una persona, no lo comprueba el sistema. ¿Vale el texto "Reportada como completada por <persona>"?
3. ¿Se pueden retirar `cuadrillas.supervisor` y `cuadrillas.telefono`, o prefiere conservar un contacto de cuadrilla bajo el convenio de datos (Ley 1581)?
4. Roles propuestos: incorporar un dictamen, `admin` e `ingeniero`; aprobar una orden, `admin`, `ingeniero` y `operador`; aprobar una actualización normativa, solo `admin`; cerrar alertas, `admin`, `ingeniero` y `operador` (sin `gerencia`, que hoy sí puede atender, [AQUALITY] src/api/routers/alertas.py:26). ¿Está de acuerdo?
5. ¿Quién coteja las normas con la edición oficial y con qué frecuencia se revisa la vigencia?

### Preguntas para el ingeniero del piloto

1. ¿Qué secciones debe tener la memoria técnica de un dictamen para que sirva al firmante?
2. ¿La tabla severidad → prioridad (`critical`→`critica`, `alta`→`alta`, `warning`→`normal`, `info`→`baja`) es correcta para las órdenes?

## Versiones usadas

Todas son versiones ya fijadas en `02-VERSIONES.md` (`G-VER-04`, `G-VER-05`, `G-VER-07`). E5 no agrega paquetes.

| Paquete | Versión exacta | Licencia | Dónde se verificó la licencia | Fuente de la versión |
|---|---|---|---|---|
| PostgreSQL (imagen `postgis/postgis:18-3.6`) | 18.6 | PostgreSQL | `02-VERSIONES.md` `G-VER-07` | Cabecera de [EJECUTADO](evidencia/e5/06_spike_migraciones_y_pruebas.out.txt) |
| PostGIS | 3.6.4 | GPL-2.0-or-later (servicio aparte, sin modificar) | `02-VERSIONES.md` `G-VER-07` | Ídem |
| Python (uv) | 3.14.6 | PSF-2.0 | `02-VERSIONES.md` `G-VER-02` | Ídem |
| alembic | 1.20.1 | MIT | `02-VERSIONES.md` `G-VER-04` | `requirements-api.lock` |
| SQLAlchemy | 2.1.9 | MIT | Ídem | Ídem |
| psycopg | 3.3.9 | LGPL-3.0-only (biblioteca sin modificar) | Ídem | Ídem |
| pydantic | 2.14.4 | MIT | Ídem | Ídem |
| fastapi | 0.165.1 | MIT | Ídem | Ídem |
| celery | 5.7.0 | BSD-3-Clause | Ídem | Ídem |
| pytest | 9.2.0 | MIT | `02-VERSIONES.md` `G-VER-05` | `requirements-dev.lock` |
| httpx (solo pruebas) | 0.29.0 | BSD-3-Clause | `02-VERSIONES.md` `G-VER-05` | `requirements-dev.lock:1390` |
| Valkey (imagen) | 9.0.8 | BSD-3-Clause | `02-VERSIONES.md` `G-VER-07` | Contenedor `spk-e5-valkey` del spike |
