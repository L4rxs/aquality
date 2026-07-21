# Guia y prompt para implementar "Añadir red" desde archivo INP

## Objetivo

Implementar en la plataforma una opcion para añadir una red hidraulica arrastrando o seleccionando un archivo `.inp`, sin depender del nombre original del archivo.

Ejemplo esperado:

- El usuario sube un archivo llamado `generico.inp`.
- En el formulario escribe el nombre visible `Red de Lorica`.
- La plataforma crea internamente el codigo `red_de_lorica` o `lorica`.
- El archivo se guarda como:

```text
epanet/modelos/red_de_lorica/red_activa.inp
```

La plataforma debe seguir funcionando con la convencion actual:

```text
epanet/modelos/<codigo_red>/red_activa.inp
```

Aunque la interfaz hable de "red", internamente se puede seguir usando `municipio_codigo` para no romper simulaciones, importacion, escenarios, calibracion, IA y reportes.

## Decision recomendada

No cambiar todo el sistema de `municipios` a `redes` en esta fase.

La recomendacion es construir una capa nueva llamada "Añadir red" encima de la estructura actual:

1. Crear un endpoint nuevo para subir `.inp`.
2. Crear o reutilizar un registro en la tabla `municipios`.
3. Guardar siempre el archivo como `red_activa.inp`.
4. Crear la carpeta con el codigo elegido por el usuario, no con el nombre del archivo.
5. Validar el `.inp` antes de activarlo.
6. Importar nodos, tuberias y patrones.
7. Ejecutar una simulacion inicial.
8. Opcionalmente preparar datos historicos simulados y reentrenar la IA.

Esto reduce el riesgo porque hoy varias partes del sistema dependen de `municipio_codigo` y de la ruta `epanet/modelos/<codigo>/red_activa.inp`.

## Alcance funcional

### Backend

Crear un endpoint protegido para administradores o ingenieros, por ejemplo:

```http
POST /api/v1/redes/upload-inp
```

Campos recomendados:

- `nombre_red`: nombre visible que escribe el usuario. Ejemplo: `Red de Lorica`.
- `codigo_red`: opcional. Si no viene, se genera desde `nombre_red`.
- `departamento`: opcional.
- `poblacion`: opcional.
- `activar_ia`: booleano opcional. Por defecto `false`.
- `file`: archivo `.inp`.

Reglas:

- El nombre original del archivo no define la red.
- Solo aceptar extension `.inp`.
- Validar tamaño maximo del archivo.
- Normalizar `codigo_red` a minusculas, sin espacios ni caracteres peligrosos.
- Rechazar codigos reservados o rutas sospechosas como `../`, `..\\`, `/`, `\\`.
- Guardar el archivo en una carpeta temporal primero.
- Validar el `.inp` con las reglas existentes y, si es posible, cargandolo con WNTR.
- Si la validacion pasa, moverlo a:

```text
epanet/modelos/<codigo_red>/red_activa.inp
```

### Base de datos

Para compatibilidad, crear un registro en `municipios`:

- `codigo`: `codigo_red`
- `nombre`: `nombre_red`
- `departamento`: el valor enviado o `null`
- `poblacion`: el valor enviado o `null`
- `activo`: `true`

Si ya existe un registro con ese codigo:

- No sobrescribir sin confirmacion.
- Se puede soportar `reemplazar=true`, pero debe crear backup del INP anterior.
- El backup recomendado:

```text
epanet/modelos/<codigo_red>/backups/red_activa_<timestamp>.inp
```

### Importacion y simulacion

Despues de guardar el archivo:

1. Llamar al importador EPANET existente con `recreate=true`.
2. Importar nodos, tuberias y patrones a BD.
3. Ejecutar simulacion inicial en modo normal o como tarea Celery.
4. Registrar estado del proceso:
   - `recibido`
   - `validando`
   - `guardando`
   - `importando`
   - `simulando`
   - `listo`
   - `error`

Si no existe tabla de tareas especifica para esta carga, usar la infraestructura actual de tareas asincronas o responder con un resultado simple en el MVP.

### IA

No prometer que la IA queda entrenada de forma confiable solo por subir un `.inp`.

La IA actual necesita historico en `resultados_simulacion`. Por eso hay dos modos:

#### Modo MVP

Al terminar la carga:

- La red queda lista para ver, importar y simular.
- La IA queda pendiente hasta tener suficientes datos.
- La respuesta debe decir algo como:

```json
{
  "red_lista": true,
  "ia_entrenada": false,
  "motivo": "La red aun no tiene historico suficiente para entrenamiento."
}
```

#### Modo con preparacion de IA

Si `activar_ia=true`:

1. Sembrar historico simulado para esa red, idealmente 14 a 30 dias.
2. Verificar que cada nodo tenga al menos el minimo requerido por el entrenamiento.
3. Lanzar `entrenar_nhits`.
4. Reportar si el entrenamiento termino o quedo en cola.

Importante: marcar estos datos como historico sintetico si se agrega una columna o metadato disponible. Si no existe esa capacidad, documentarlo claramente en la respuesta.

## Frontend

Agregar una opcion visible:

```text
Añadir red
```

Flujo recomendado:

1. Boton `Añadir red`.
2. Modal o pantalla de carga.
3. Campo `Nombre de la red`.
4. Campo opcional `Codigo interno`.
5. Zona drag and drop para `.inp`.
6. Checkbox opcional `Preparar IA con historico simulado`.
7. Boton `Cargar red`.
8. Barra o lista de estados:
   - Validando archivo
   - Guardando red
   - Importando nodos y tuberias
   - Ejecutando simulacion inicial
   - Preparando IA, si aplica
9. Resultado final con enlace o accion para abrir la red.

Mensajes importantes:

- Si el archivo se llama `generico.inp`, no mostrarlo como nombre de la red.
- Mostrar siempre el nombre que puso el usuario.
- Si el codigo generado ya existe, pedir otro codigo o confirmar reemplazo.

## Validaciones obligatorias

### Archivo

- Debe existir.
- Debe tener extension `.inp`.
- No debe estar vacio.
- Debe contener secciones minimas EPANET, como `[JUNCTIONS]` y `[PIPES]`.
- Debe poder cargarse con WNTR.

### Nombre y codigo

- `nombre_red` requerido.
- `codigo_red` generado desde el nombre si no viene.
- Longitud razonable, por ejemplo 2 a 50 caracteres.
- Solo permitir letras, numeros y guion bajo en el codigo final.
- No permitir traversal de rutas.

### Reemplazo

- Si existe `epanet/modelos/<codigo_red>/red_activa.inp`, no sobrescribir por defecto.
- Si el usuario confirma reemplazo:
  - Crear backup.
  - Reimportar con `recreate=true`.
  - Ejecutar simulacion de validacion.

## Tests obligatorios

Crear pruebas antes o junto con la implementacion. La meta es asegurar que no se rompa la estructura actual ni se pierda compatibilidad.

### Backend unit/integration tests

Crear un archivo sugerido:

```text
tests/test_redes_upload_inp.py
```

Casos minimos:

1. `test_upload_inp_crea_carpeta_con_nombre_red_no_nombre_archivo`
   - Subir archivo llamado `generico.inp`.
   - Enviar `nombre_red=Red de Lorica`.
   - Verificar que se crea `epanet/modelos/red_de_lorica/red_activa.inp`.
   - Verificar que no se crea `epanet/modelos/generico/red_activa.inp`.

2. `test_upload_inp_crea_municipio_compatible`
   - Subir una red valida.
   - Verificar que existe registro en `municipios` con `codigo=red_de_lorica` y `nombre=Red de Lorica`.

3. `test_upload_inp_rechaza_extension_no_inp`
   - Subir `.txt` o `.csv`.
   - Esperar 400.

4. `test_upload_inp_rechaza_inp_vacio`
   - Subir `.inp` vacio.
   - Esperar 400.

5. `test_upload_inp_rechaza_inp_sin_secciones_minimas`
   - Subir `.inp` sin `[JUNCTIONS]` o sin `[PIPES]`.
   - Esperar 400.

6. `test_upload_inp_no_sobrescribe_red_existente_sin_confirmacion`
   - Crear una red.
   - Intentar subir otra con el mismo codigo sin `reemplazar=true`.
   - Esperar 409.

7. `test_upload_inp_reemplazar_crea_backup`
   - Crear una red.
   - Subir otra con el mismo codigo y `reemplazar=true`.
   - Verificar backup en `epanet/modelos/<codigo>/backups/`.

8. `test_upload_inp_rechaza_codigo_con_path_traversal`
   - Enviar `codigo_red=../cerete`.
   - Esperar 400.

9. `test_upload_inp_lanza_importacion`
   - Mockear el importador.
   - Verificar que se llama con la ruta `red_activa.inp` y el codigo correcto.

10. `test_upload_inp_lanza_simulacion_inicial`
    - Mockear la simulacion o tarea Celery.
    - Verificar que se lanza para el codigo correcto.

11. `test_upload_inp_no_entrena_ia_por_defecto`
    - Subir red sin `activar_ia`.
    - Verificar que no se llama `entrenar_nhits`.

12. `test_upload_inp_prepara_ia_si_activar_ia_true`
    - Subir red con `activar_ia=true`.
    - Mockear siembra y entrenamiento.
    - Verificar que se ejecutan o se encolan.

### Regression tests

Mantener verdes los tests existentes:

```bash
pytest tests/test_calibracion.py -v
pytest tests/test_escenarios.py -v
pytest tests/test_ia.py -v
```

Tambien correr:

```bash
pytest tests/test_redes_upload_inp.py -v
pytest tests -v
```

### Frontend tests

Si el frontend tiene Playwright o Vitest:

1. Renderiza el boton `Añadir red`.
2. Permite arrastrar o seleccionar `.inp`.
3. El nombre visible escrito por el usuario se mantiene aunque el archivo tenga otro nombre.
4. Muestra error si falta `nombre_red`.
5. Muestra error si el backend responde 400 o 409.
6. Muestra estado de carga mientras se procesa.
7. Muestra exito y la red con el nombre dado por el usuario.

## Prompt listo para pedirle a una IA que lo implemente

Usa este prompt en otra conversacion o con otro agente de codigo:

```text
Necesito implementar en este repo la feature "Añadir red" desde un archivo EPANET .inp.

Contexto importante:
- Actualmente la plataforma espera archivos en epanet/modelos/<municipio_codigo>/red_activa.inp.
- Hay codigo existente que depende de municipio_codigo, especialmente importacion EPANET, simulacion, escenarios, calibracion e IA.
- No quiero cambiar todo el dominio de municipios a redes todavia. Para esta fase, la UI debe hablar de "red", pero internamente se puede seguir creando un registro compatible en la tabla municipios.
- El nombre original del archivo NO debe definir el nombre ni el codigo de la red. Ejemplo: puedo subir generico.inp y ponerle nombre "Red de Lorica"; internamente debe guardarse como epanet/modelos/red_de_lorica/red_activa.inp.

Objetivo:
Crear un flujo para subir una red nueva desde la plataforma:
1. Endpoint backend protegido para subir .inp con nombre_red, codigo_red opcional, departamento opcional, poblacion opcional, activar_ia opcional y file.
2. Validar extension .inp, archivo no vacio, secciones minimas EPANET y carga con WNTR.
3. Normalizar codigo_red desde nombre_red si no viene.
4. Rechazar path traversal y codigos inseguros.
5. Crear carpeta epanet/modelos/<codigo_red>/.
6. Guardar el archivo siempre como red_activa.inp.
7. Crear registro compatible en municipios con codigo=<codigo_red> y nombre=<nombre_red>.
8. Importar nodos, tuberias y patrones usando el importador existente.
9. Ejecutar o encolar simulacion inicial.
10. No entrenar IA por defecto. Si activar_ia=true, sembrar historico simulado o encolar preparacion de datos y luego entrenar N-HiTS, dejando claro si queda en cola.

Requisitos de reemplazo:
- Si la red ya existe, responder 409 por defecto.
- Solo sobrescribir si llega reemplazar=true.
- Antes de sobrescribir, crear backup en epanet/modelos/<codigo_red>/backups/red_activa_<timestamp>.inp.
- Si falla validacion, importacion o simulacion, no dejar la red como lista.

Frontend:
- Agregar opcion "Añadir red".
- Formulario con Nombre de la red, Codigo interno opcional, drag and drop para .inp y checkbox opcional "Preparar IA con historico simulado".
- Mostrar estados: validando, guardando, importando, simulando, preparando IA, listo o error.
- La red debe mostrarse con el nombre escrito por el usuario, no con el nombre del archivo.

Tests obligatorios:
- Crear tests/test_redes_upload_inp.py.
- Probar que generico.inp con nombre "Red de Lorica" crea epanet/modelos/red_de_lorica/red_activa.inp y no epanet/modelos/generico/red_activa.inp.
- Probar creacion de municipio compatible.
- Probar rechazo de extension invalida.
- Probar rechazo de INP vacio.
- Probar rechazo de INP sin secciones minimas.
- Probar que no sobrescribe sin reemplazar=true.
- Probar que reemplazar=true crea backup.
- Probar rechazo de path traversal.
- Mockear importacion y verificar que se llama con la ruta correcta.
- Mockear simulacion inicial y verificar que se lanza.
- Verificar que IA no se entrena por defecto.
- Verificar que activar_ia=true encola o ejecuta preparacion de IA.
- Correr tests de regresion existentes: test_calibracion.py, test_escenarios.py, test_ia.py y luego pytest tests -v.

Antes de editar, inspecciona el repo y reutiliza patrones existentes de FastAPI, seguridad, tareas Celery, helpers de municipios y tests. Mantén los cambios pequenos y compatibles.
```

## Criterios de aceptacion

La feature se considera lista cuando:

- Un admin puede subir `generico.inp` y nombrarlo `Red de Lorica`.
- La ruta final es `epanet/modelos/red_de_lorica/red_activa.inp`.
- La red aparece en listados usando `Red de Lorica`.
- Los endpoints existentes que usan `municipio_codigo=red_de_lorica` siguen funcionando.
- No se sobrescriben redes existentes sin confirmacion.
- Hay backup cuando se reemplaza.
- Hay tests nuevos para el flujo.
- Los tests de calibracion, escenarios e IA siguen pasando.
- La IA no se promete como entrenada si no hay historico suficiente.

