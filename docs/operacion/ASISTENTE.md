# Asistente: encendido, conservación y borrado

El asistente (E3a, [ADR 0021](../adr/0021-arquitectura-modelo-y-privacidad.md)) viene **apagado**. En esta fase no hay
modelo de lenguaje ni pantalla: lo que sigue sirve para administrarlo cuando existan (E3b y E3c).

## 1. Encender y apagar

| Variable del `.env` | Valor de fábrica | Para qué |
|---|---|---|
| `ASSISTANT_ENABLED` | `false` | Con `false`, todas las rutas `/api/v1/assistant/…` responden 503 |
| `ASSISTANT_PROVIDER` | vacío | El único valor admitido es `local` |
| `ASSISTANT_MODEL_URL`, `ASSISTANT_MODEL_NAME` | vacíos | Servidor del modelo. La dirección debe ser de la red propia: nombre de un contenedor, dominio interno o IP privada |
| `ASSISTANT_MODEL_KEY` | vacío | Clave de ese servidor, si la pide |
| `ASSISTANT_MODEL_PROFILE` | `perfil_local_1` | Nombre neutro que queda en `agent_ledger` |
| `ASSISTANT_QUESTIONS_PER_HOUR` | `30` | Preguntas por persona en una hora |

Para encender: complete las variables y levante su worker con `$DC --profile assistant up -d`. Ese worker
(`worker-agents`) solo atiende la cola `agents`. Para apagar: `ASSISTANT_ENABLED=false`, `$DC up -d` y
`$DC --profile assistant stop worker-agents`.

Si falta el modelo, el asistente responde que no está disponible. Nunca usa otro lugar ni un modelo de prueba.

### Cómo responde

El modelo no escribe la respuesta. Señala qué datos de las herramientas se muestran, y Aquality escribe cada uno con su
elemento, su significado, su valor y su unidad (E3a2). Si señala un dato que no existe, la respuesta se bloquea. Por eso
las respuestas son listas de datos y no redacciones: [`E3a2_cifras_en_contexto.md`](../verificaciones/E3a2_cifras_en_contexto.md).

## 2. Qué se guarda y dónde

| Dato | Dónde | ¿Se puede borrar? |
|---|---|---|
| Preguntas, respuestas con sus datos y argumentos de una aprobación | `assistant_messages` y `assistant_approvals` | Sí, con su sesión |
| Clave de las huellas de la sesión | `assistant_sessions` | Sí, con la sesión |
| Quién preguntó, cuándo, qué herramientas usó y qué decidió | `agent_ledger` | No: es la bitácora inmutable. Solo tiene huellas, nunca el texto |

La huella de una pregunta se calcula con la clave de su sesión. Al borrar la sesión se borra la clave, y desde ese
momento nadie puede comprobar si una frase coincide con la huella que queda.

La pregunta y la respuesta no van a Celery, a `async_tasks`, a Valkey, a los registros ni a los mensajes de error. Lo
comprueba `tests/test_e3_privacy.py`, que busca el texto en toda la base, en Valkey y en los registros.

## 3. Plazo de conservación

- **90 días** por defecto. Cada organización lo cambia entre **30 y 365** con `PUT /api/v1/assistant/retention` (solo
  `admin`; el cambio queda en la bitácora de accesos).
- El plazo cuenta **desde que se crea la sesión**, no desde la última pregunta: ningún texto dura más de lo prometido. La
  fecha exacta se ve en `expires_at`.
- La tarea `purge_assistant` borra lo vencido cada hora, en el minuto 15. Corre en `worker-general`, así que funciona
  aunque el asistente o su worker estén apagados. Al bajar el plazo, las sesiones viejas se borran en la siguiente pasada.

Para comprobar que no queda nada vencido (debe responder `0`):

```bash
$DC exec postgres psql -U aquality_app -d aquality -Atc "
  SELECT count(*) FROM assistant_sessions s LEFT JOIN assistant_settings c USING (organization_id)
   WHERE s.created_at < now() - make_interval(days => COALESCE(c.retention_days, 90)) - interval '2 hours'"
```

## 4. Borrado a pedido de la persona

1. La persona borra su sesión con `DELETE /api/v1/assistant/sessions/{id}`. Se borran de una vez sus preguntas,
   respuestas, aprobaciones y la clave de las huellas.
2. Si una pregunta estaba en curso, su respuesta se descarta: no vuelve a aparecer.
3. Una decisión ya tomada no se puede cambiar, pero sí se borra con su sesión. La constancia de que esa persona aprobó o
   rechazó queda en `agent_ledger`, sin el texto.
4. Nadie más puede leer ni borrar esas sesiones desde la aplicación, tampoco un `admin` de la misma organización.

## 5. Los respaldos duran 30 días más

Un respaldo hecho antes del borrado todavía contiene el texto, cifrado con age. Se elimina cuando vence el respaldo:
30 días (`RESPALDO_RETENCION_DIAS`). Por eso, el plazo total es el de la organización **más 30 días**.

- `respaldo.sh` conserva siempre los 3 respaldos más recientes (`RESPALDO_RETENCION_MINIMA`), aunque tengan más de 30
  días. Si los respaldos se detienen, el texto puede durar más: vigile que corran a diario.
- Si cambia `RESPALDO_RETENCION_DIAS` o activa un bloqueo de objetos más largo, cambia también este plazo.
- **Después de restaurar un respaldo** reaparecen sesiones que ya se habían borrado. Las vencidas se borran solas en la
  siguiente pasada. Las que una persona borró a mano antes de vencer se deben borrar otra vez: pida la lista a quien
  atendió las solicitudes y bórrelas antes de abrir el sistema.
