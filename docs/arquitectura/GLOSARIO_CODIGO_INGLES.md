# Glosario español → inglés

Los nombres **nuevos** en el código (archivos, clases, funciones, tipos, tablas y rutas) van en inglés, con estos términos. Los textos que ve el usuario siguen en español de Colombia. Decisión: [ADR 0018](../adr/0018-codigo-y-esquema-en-ingles.md). Los nombres completos de tablas, columnas y rutas están en [GLOSARIO_ESQUEMA_INGLES.md](GLOSARIO_ESQUEMA_INGLES.md).

`scripts/guardrails.py` lee esta tabla: un archivo nuevo que defina un nombre con un término de la primera columna no pasa el commit. Si falta un término, se agrega aquí antes de usarlo; los archivos que ya lo tenían en español pasan a `scripts/guardrails_legacy_spanish.txt`, que solo puede encoger. No se listan palabras que también existen en inglés (`red`, `panel`, `control`, `error`); `red` se escribe `network` y `red_id`, `network_id`.

| Español | Inglés |
| --- | --- |
| acceso | access |
| acoplado | coupled |
| activo | asset |
| acueducto | water utility |
| adopcion | adoption |
| alarma | alarm |
| alerta | alert |
| almacen | storage |
| alta | registration |
| anomalia | anomaly |
| aprobar | approve |
| apto | suitable |
| archivo | file |
| auditoria | audit |
| aval | endorsement |
| balance_hidrico | water balance |
| banda | band |
| barrio | neighborhood |
| bitacora | access log |
| bloqueo | lockout |
| bomba | pump |
| borrador | draft |
| caida | drop |
| calibracion | calibration |
| calidad | quality |
| campo | field |
| capa | layer |
| carpeta | folder |
| cartografia | cartography |
| caudal | flow |
| cierre | shutdown |
| clave | key |
| cloro | chlorine |
| cobertura | coverage |
| codigo | code |
| cola | queue |
| comando | command |
| conexion | connection |
| confianza | confidence |
| consigna | setpoint |
| consumo | consumption |
| contingencia | contingency |
| coordenada | coordinate |
| copia | copy |
| corrida | run |
| demanda | demand |
| desviacion | deviation |
| diametro | diameter |
| dictamen | opinion |
| documento | document |
| dotacion | supply rate |
| elemento | element |
| embalse | reservoir |
| empalme | connection |
| enlace | link |
| escenario | scenario |
| esquema | schema |
| estado | status |
| etapa | stage |
| etiqueta | tag |
| excepcion | exception |
| fallo | failure |
| fecha | date |
| fila | row |
| firma | signature |
| frontera | boundary |
| fuente | source |
| fuga | leak |
| hallazgo | finding |
| horario | schedule |
| huella | fingerprint |
| importacion | import |
| informe | report |
| ingesta | ingestion |
| inmutable | immutable |
| instrumento | instrument |
| lectura | reading |
| limite | limit |
| limpieza | cleanup |
| macromedidor | bulk meter |
| manometro | pressure gauge |
| mantenimiento | maintenance |
| matricula | license number |
| medicion | measurement |
| medidor | meter |
| migracion | migration |
| modelo | model |
| modulo | module |
| motivo | reason |
| motor | engine |
| muestra | sample |
| nodo | node |
| norma | standard |
| normativo | regulatory |
| nudo | junction |
| observacion | remark |
| operario | field operator |
| orden | order |
| organizacion | organization |
| particion | partition |
| perdida | loss |
| perfil | profile |
| permiso | permission |
| plan_visita | visit plan |
| poblacion | population |
| presion | pressure |
| problema | problem |
| progreso | progress |
| pronostico | forecast |
| propuesta | proposal |
| proyecto | project |
| prueba | test |
| punto | point |
| regla | rule |
| reporte | report |
| respaldo | backup |
| restauracion | restore |
| resultado | result |
| resumen | summary |
| riesgo | risk |
| rugosidad | roughness |
| seccion | section |
| sector | sector |
| sello | seal |
| servicio | service |
| sesion | session |
| simulacion | simulation |
| suscriptor | subscriber |
| tanque | tank |
| tarea | task |
| telecontrol | remote control |
| tesela | tile |
| tiempo_real | realtime |
| tramo | stretch |
| tuberia | pipe |
| umbral | threshold |
| unidad | unit |
| usuario | user |
| valvula | valve |
| visita | visit |
| vista | view |
| volumen | volume |
