\# Workflow: Fase 4C - Tests Pytest Automatizados para Escenarios



\## Trigger

`/run-4c`



\## Contexto

Ejecuta DESPUÉS de validar 4B (task registrada, tablas creadas).

Este workflow crea tests automatizados que certifiquen que el módulo de escenarios no se rompa.



\## Tareas de Código a Generar (OBLIGATORIO)



\### 1. Crear `tests/test\_escenarios.py`



Generar archivo con tests completos:



```python

"""

Fase 4: Tests Automatizados para Módulo de Escenarios



Cobertura:

\- Autenticación y permisos (401, 403)

\- Creación de escenario (201, 400)

\- Listado de escenarios (200)

\- Detalle de escenario (200, 404)

\- Tipos de modificación válidos/inválidos

\- Simulación trigger (202)

\- Eliminación (204, 400, 403)

\- Zero regressions Fase 1-3

"""



import pytest

from fastapi.testclient import TestClient





\# ═══════════════════════════════════════════════════════════════

\# FIXTURES

\# ═══════════════════════════════════════════════════════════════



@pytest.fixture(scope="module")

def client():

&#x20;   from api.main import app

&#x20;   return TestClient(app)





@pytest.fixture(scope="module")

def admin\_token(client):

&#x20;   resp = client.post("/api/v1/auth/login", data={

&#x20;       "username": "admin",

&#x20;       "password": "admin123"  # Ajustar a tu password real

&#x20;   })

&#x20;   assert resp.status\_code == 200, f"Login falló: {resp.text}"

&#x20;   return resp.json()\["access\_token"]





@pytest.fixture(scope="module")

def ingeniero\_token(client):

&#x20;   # Crear o usar usuario ingeniero existente

&#x20;   # Si no existe, usar admin token como fallback

&#x20;   return admin\_token(client)





@pytest.fixture(scope="module")

def cuadrilla\_token(client):

&#x20;   """Token de usuario con rol cuadrilla (sin permiso para escenarios)."""

&#x20;   # Intentar login con usuario cuadrilla

&#x20;   resp = client.post("/api/v1/auth/login", data={

&#x20;       "username": "test\_cuadrilla\_pytest",

&#x20;       "password": "test123"

&#x20;   })

&#x20;   if resp.status\_code == 200:

&#x20;       return resp.json()\["access\_token"]

&#x20;   return None  # No existe, tests 403 usarán token falso





@pytest.fixture(scope="module")

def escenario\_creado(client, admin\_token):

&#x20;   """Fixture que crea un escenario de prueba y retorna su ID."""

&#x20;   resp = client.post(

&#x20;       "/api/v1/escenarios",

&#x20;       headers={"Authorization": f"Bearer {admin\_token}"},

&#x20;       json={

&#x20;           "nombre": "Test: Cerrar válvula V-001",

&#x20;           "municipio\_codigo": "cerete",

&#x20;           "modificaciones": \[

&#x20;               {

&#x20;                   "tipo": "cerrar\_valvula",

&#x20;                   "elemento\_id": "V-001",

&#x20;                   "parametros": {},

&#x20;                   "descripcion": "Test cierre válvula"

&#x20;               }

&#x20;           ]

&#x20;       }

&#x20;   )

&#x20;   assert resp.status\_code == 201, f"Crear escenario falló: {resp.text}"

&#x20;   return resp.json()\["id"]





\# ═══════════════════════════════════════════════════════════════

\# TESTS DE AUTENTICACIÓN Y PERMISOS

\# ═══════════════════════════════════════════════════════════════



class TestAuthEscenarios:

&#x20;   """Tests de autenticación y autorización."""

&#x20;   

&#x20;   def test\_listar\_sin\_token\_401(self, client):

&#x20;       resp = client.get("/api/v1/escenarios")

&#x20;       assert resp.status\_code == 401

&#x20;   

&#x20;   def test\_crear\_sin\_token\_401(self, client):

&#x20;       resp = client.post("/api/v1/escenarios", json={

&#x20;           "nombre": "Test",

&#x20;           "municipio\_codigo": "cerete",

&#x20;           "modificaciones": \[{"tipo": "cerrar\_valvula", "elemento\_id": "V-001", "parametros": {}}]

&#x20;       })

&#x20;       assert resp.status\_code == 401

&#x20;   

&#x20;   def test\_crear\_token\_invalido\_401(self, client):

&#x20;       resp = client.post(

&#x20;           "/api/v1/escenarios",

&#x20;           headers={"Authorization": "Bearer token\_falso\_12345"},

&#x20;           json={"nombre": "Test", "municipio\_codigo": "cerete", "modificaciones": \[]}

&#x20;       )

&#x20;       assert resp.status\_code == 401

&#x20;   

&#x20;   def test\_crear\_cuadrilla\_403(self, client, cuadrilla\_token):

&#x20;       """Cuadrilla NO debe poder crear escenarios."""

&#x20;       if cuadrilla\_token is None:

&#x20;           pytest.skip("Usuario cuadrilla no existe")

&#x20;       resp = client.post(

&#x20;           "/api/v1/escenarios",

&#x20;           headers={"Authorization": f"Bearer {cuadrilla\_token}"},

&#x20;           json={"nombre": "Test", "municipio\_codigo": "cerete", "modificaciones": \[]}

&#x20;       )

&#x20;       assert resp.status\_code == 403





\# ═══════════════════════════════════════════════════════════════

\# TESTS DE CREACIÓN DE ESCENARIOS

\# ═══════════════════════════════════════════════════════════════



class TestCrearEscenario:

&#x20;   """Tests de validación al crear escenarios."""

&#x20;   

&#x20;   def test\_crear\_valido\_201(self, client, admin\_token):

&#x20;       resp = client.post(

&#x20;           "/api/v1/escenarios",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"},

&#x20;           json={

&#x20;               "nombre": "Test válido completo",

&#x20;               "municipio\_codigo": "cerete",

&#x20;               "descripcion": "Escenario de prueba con múltiples modificaciones",

&#x20;               "modificaciones": \[

&#x20;                   {"tipo": "cerrar\_valvula", "elemento\_id": "V-001", "parametros": {}, "descripcion": "Cierre V-001"},

&#x20;                   {"tipo": "cambiar\_diametro", "elemento\_id": "P-050", "parametros": {"diametro\_mm": 300}, "descripcion": "Aumentar diámetro"}

&#x20;               ]

&#x20;           }

&#x20;       )

&#x20;       assert resp.status\_code == 201

&#x20;       data = resp.json()

&#x20;       assert data\["estado"] == "borrador"

&#x20;       assert data\["num\_modificaciones"] == 2

&#x20;       assert "id" in data

&#x20;   

&#x20;   def test\_crear\_modificaciones\_vacias\_422(self, client, admin\_token):

&#x20;       """Debe fallar con lista vacía de modificaciones."""

&#x20;       resp = client.post(

&#x20;           "/api/v1/escenarios",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"},

&#x20;           json={

&#x20;               "nombre": "Test sin mods",

&#x20;               "municipio\_codigo": "cerete",

&#x20;               "modificaciones": \[]

&#x20;           }

&#x20;       )

&#x20;       assert resp.status\_code == 422  # Pydantic validation

&#x20;   

&#x20;   def test\_crear\_tipo\_invalido\_400(self, client, admin\_token):

&#x20;       """Tipo de modificación inválido debe retornar 400."""

&#x20;       resp = client.post(

&#x20;           "/api/v1/escenarios",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"},

&#x20;           json={

&#x20;               "nombre": "Test tipo inválido",

&#x20;               "municipio\_codigo": "cerete",

&#x20;               "modificaciones": \[

&#x20;                   {"tipo": "eliminar\_red\_completa", "elemento\_id": "ALL", "parametros": {}}

&#x20;               ]

&#x20;           }

&#x20;       )

&#x20;       assert resp.status\_code == 400

&#x20;       assert "inválido" in resp.json()\["detail"].lower()

&#x20;   

&#x20;   def test\_crear\_municipio\_inexistente\_404(self, client, admin\_token):

&#x20;       resp = client.post(

&#x20;           "/api/v1/escenarios",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"},

&#x20;           json={

&#x20;               "nombre": "Test municipio falso",

&#x20;               "municipio\_codigo": "municipio\_inventado",

&#x20;               "modificaciones": \[{"tipo": "cerrar\_valvula", "elemento\_id": "V-001", "parametros": {}}]

&#x20;           }

&#x20;       )

&#x20;       assert resp.status\_code == 404

&#x20;   

&#x20;   def test\_crear\_nombre\_corto\_422(self, client, admin\_token):

&#x20;       """Nombre con menos de 3 caracteres debe fallar."""

&#x20;       resp = client.post(

&#x20;           "/api/v1/escenarios",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"},

&#x20;           json={

&#x20;               "nombre": "AB",

&#x20;               "municipio\_codigo": "cerete",

&#x20;               "modificaciones": \[{"tipo": "cerrar\_valvula", "elemento\_id": "V-001", "parametros": {}}]

&#x20;           }

&#x20;       )

&#x20;       assert resp.status\_code == 422





\# ═══════════════════════════════════════════════════════════════

\# TESTS DE LISTADO Y DETALLE

\# ═══════════════════════════════════════════════════════════════



class TestListarDetalle:

&#x20;   """Tests de listado y detalle de escenarios."""

&#x20;   

&#x20;   def test\_listar\_vacio(self, client, admin\_token):

&#x20;       """Si no hay escenarios, retorna lista vacía."""

&#x20;       # Nota: Puede haber escenarios de otros tests, verificamos estructura

&#x20;       resp = client.get(

&#x20;           "/api/v1/escenarios?municipio\_codigo=cienga\_de\_oro",  # Municipio sin datos

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 200

&#x20;       data = resp.json()

&#x20;       assert isinstance(data, list)

&#x20;   

&#x20;   def test\_listar\_con\_datos(self, client, admin\_token, escenario\_creado):

&#x20;       resp = client.get(

&#x20;           "/api/v1/escenarios",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 200

&#x20;       data = resp.json()

&#x20;       assert len(data) >= 1

&#x20;       

&#x20;       # Verificar estructura

&#x20;       esc = data\[0]

&#x20;       assert "id" in esc

&#x20;       assert "estado" in esc

&#x20;       assert "num\_modificaciones" in esc

&#x20;       assert "creado\_en" in esc

&#x20;   

&#x20;   def test\_detalle\_existente\_200(self, client, admin\_token, escenario\_creado):

&#x20;       resp = client.get(

&#x20;           f"/api/v1/escenarios/{escenario\_creado}",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 200

&#x20;       data = resp.json()

&#x20;       assert data\["id"] == escenario\_creado

&#x20;       assert "modificaciones" in data

&#x20;       assert len(data\["modificaciones"]) >= 1

&#x20;       assert data\["modificaciones"]\[0]\["tipo"] == "cerrar\_valvula"

&#x20;   

&#x20;   def test\_detalle\_inexistente\_404(self, client, admin\_token):

&#x20;       resp = client.get(

&#x20;           "/api/v1/escenarios/99999",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 404

&#x20;   

&#x20;   def test\_detalle\_incluye\_modificaciones(self, client, admin\_token, escenario\_creado):

&#x20;       resp = client.get(

&#x20;           f"/api/v1/escenarios/{escenario\_creado}",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       data = resp.json()

&#x20;       mods = data\["modificaciones"]

&#x20;       

&#x20;       for mod in mods:

&#x20;           assert "tipo" in mod

&#x20;           assert "elemento\_id" in mod

&#x20;           assert "parametros" in mod





\# ═══════════════════════════════════════════════════════════════

\# TESTS DE SIMULACIÓN

\# ═══════════════════════════════════════════════════════════════



class TestSimulacion:

&#x20;   """Tests del trigger de simulación."""

&#x20;   

&#x20;   def test\_simular\_sin\_token\_401(self, client, escenario\_creado):

&#x20;       resp = client.post(f"/api/v1/escenarios/{escenario\_creado}/simular")

&#x20;       assert resp.status\_code == 401

&#x20;   

&#x20;   def test\_simular\_202(self, client, admin\_token, escenario\_creado):

&#x20;       resp = client.post(

&#x20;           f"/api/v1/escenarios/{escenario\_creado}/simular",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 202

&#x20;       data = resp.json()

&#x20;       assert data\["estado"] == "simulando"

&#x20;       assert "escenario\_id" in data

&#x20;   

&#x20;   def test\_simular\_ya\_simulando\_400(self, client, admin\_token, escenario\_creado):

&#x20;       """Segundo intento de simular debe fallar (ya está simulando)."""

&#x20;       # Primero simular

&#x20;       client.post(

&#x20;           f"/api/v1/escenarios/{escenario\_creado}/simular",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       

&#x20;       # Segundo intento

&#x20;       resp = client.post(

&#x20;           f"/api/v1/escenarios/{escenario\_creado}/simular",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 400

&#x20;       assert "simulando" in resp.json()\["detail"].lower()





\# ═══════════════════════════════════════════════════════════════

\# TESTS DE ELIMINACIÓN

\# ═══════════════════════════════════════════════════════════════



class TestEliminacion:

&#x20;   """Tests de eliminación de escenarios."""

&#x20;   

&#x20;   def test\_eliminar\_sin\_token\_401(self, client, escenario\_creado):

&#x20;       resp = client.delete(f"/api/v1/escenarios/{escenario\_creado}")

&#x20;       assert resp.status\_code == 401

&#x20;   

&#x20;   def test\_eliminar\_cuadrilla\_403(self, client, cuadrilla\_token, escenario\_creado):

&#x20;       """Cuadrilla NO puede eliminar escenarios."""

&#x20;       if cuadrilla\_token is None:

&#x20;           pytest.skip("Usuario cuadrilla no existe")

&#x20;       resp = client.delete(

&#x20;           f"/api/v1/escenarios/{escenario\_creado}",

&#x20;           headers={"Authorization": f"Bearer {cuadrilla\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 403

&#x20;   

&#x20;   def test\_eliminar\_inexistente\_404(self, client, admin\_token):

&#x20;       resp = client.delete(

&#x20;           "/api/v1/escenarios/99999",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 404





\# ═══════════════════════════════════════════════════════════════

\# TESTS DE ZERO REGRESSIONS

\# ═══════════════════════════════════════════════════════════════



class TestZeroRegressions:

&#x20;   """Verificar que Fases anteriores siguen funcionando."""

&#x20;   

&#x20;   def test\_health\_check(self, client):

&#x20;       resp = client.get("/health")

&#x20;       assert resp.status\_code == 200

&#x20;       assert resp.json()\["status"] == "ok"

&#x20;   

&#x20;   def test\_auth\_login\_funciona(self, client):

&#x20;       resp = client.post("/api/v1/auth/login", data={

&#x20;           "username": "admin",

&#x20;           "password": "admin123"

&#x20;       })

&#x20;       assert resp.status\_code == 200

&#x20;       assert "access\_token" in resp.json()

&#x20;   

&#x20;   def test\_red\_nodos\_funciona(self, client, admin\_token):

&#x20;       resp = client.get(

&#x20;           "/api/v1/red/nodos",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 200

&#x20;   

&#x20;   def test\_calibracion\_historial\_funciona(self, client, admin\_token):

&#x20;       resp = client.get(

&#x20;           "/api/v1/calibracion/historial",

&#x20;           headers={"Authorization": f"Bearer {admin\_token}"}

&#x20;       )

&#x20;       assert resp.status\_code == 200

```



\### 2. Ejecutar Tests



```bash

\# Ejecutar suite completa de escenarios

docker exec -e PYTHONPATH=/app/src bm\_app pytest tests/test\_escenarios.py -v



\# Ejecutar con reporte corto

docker exec -e PYTHONPATH=/app/src bm\_app pytest tests/test\_escenarios.py -v --tb=short



\# Ejecutar TODOS los tests (incluyendo Fases anteriores) para verificar zero regressions

docker exec -e PYTHONPATH=/app/src bm\_app pytest tests/ -v --tb=short

```



\### 3. Criterio de Éxito



| Grupo | Tests | Estado Requerido |

|-------|-------|------------------|

| Autenticación (401, 403) | 4 | ✅ All green |

| Creación escenario (201, 400, 422, 404) | 5 | ✅ All green |

| Listado y detalle (200, 404) | 4 | ✅ All green |

| Simulación trigger (202, 400) | 2 | ✅ All green |

| Eliminación (204, 401, 403, 404) | 3 | ✅ All green |

| Zero regressions | 4 | ✅ All green |

| \*\*TOTAL\*\* | \*\*\~22\*\* | \*\*100% PASS\*\* |



\## Output Esperado

\* \*\*Archivo creado:\*\* `tests/test\_escenarios.py`

\* \*\*Todos los tests pasan:\*\* 22/22 green

\* \*\*Zero regressions:\*\* Tests Fase 1-3 siguen pasando

\* \*\*Tiempo ejecución:\*\* < 15 segundos

