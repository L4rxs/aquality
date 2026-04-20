\# Workflow: Fase 2B - Seguridad y Base de Datos



\## Trigger

`/run-2b`



\## Contexto

Ejecutar DESPUÉS de validar 2A (rutas red/alertas funcionan).

Este workflow instala dependencias seguras y crea el módulo core de JWT.



\## Tareas de Código a Generar



\### 1. Instalar Dependencias

Verificar/agregar en `requirements.txt`:

\* `python-jose\[cryptography]==3.3.0`

\* `passlib\[bcrypt]==1.7.4`

\* `python-multipart==0.0.6`



Reconstruir imagen Docker:

```bash

docker compose build api \&\& docker compose up -d app

```



\### 2. SQL - Crear Tablas BD

Ejecutar en PostgreSQL via docker exec:



```sql

CREATE TABLE IF NOT EXISTS roles (

&#x20;   id SERIAL PRIMARY KEY,

&#x20;   nombre VARCHAR(50) UNIQUE NOT NULL,

&#x20;   descripcion TEXT,

&#x20;   permisos JSONB DEFAULT '\[]'::jsonb,

&#x20;   creado\_en TIMESTAMPTZ DEFAULT NOW()

);



INSERT INTO roles (nombre, descripcion, permisos) VALUES

&#x20;   ('admin', 'Acceso total al sistema', '\["\*"]'),

&#x20;   ('gerencia', 'KPIs, reportes, visualización', '\["/kpis","/reportes","/red/\*"]'),

&#x20;   ('ingeniero', 'Calibración, escenarios, configuración red', '\["/calibracion","/escenarios","/red/\*"]'),

&#x20;   ('cuadrilla', 'Órdenes de trabajo, alertas', '\["/ordenes","/alertas"]')

ON CONFLICT (nombre) DO NOTHING;



CREATE TABLE IF NOT EXISTS usuarios (

&#x20;   id SERIAL PRIMARY KEY,

&#x20;   municipio\_id INTEGER REFERENCES municipios(id),

&#x20;   rol\_id INTEGER NOT NULL DEFAULT 4 REFERENCES roles(id),

&#x20;   username VARCHAR(50) UNIQUE NOT NULL,

&#x20;   email VARCHAR(100) UNIQUE,

&#x20;   nombre\_completo VARCHAR(100),

&#x20;   hashed\_password VARCHAR(200) NOT NULL,

&#x20;   activo BOOLEAN DEFAULT TRUE,

&#x20;   ultimo\_login TIMESTAMPTZ,

&#x20;   creado\_en TIMESTAMPTZ DEFAULT NOW()

);



CREATE INDEX IF NOT EXISTS idx\_usuarios\_username ON usuarios(username);

```



\### 3. Crear `src/api/app/core/security.py`

Generar archivo con estas funciones OBLIGATORIAS:



```python

import os

from datetime import datetime, timedelta

from typing import Optional, List, Dict, Any

from jose import JWTError, jwt

from passlib.context import CryptContext

from fastapi import Depends, HTTPException, status

from fastapi.security import OAuth2PasswordBearer

from sqlalchemy import text

from app.core.database import SessionLocal



SECRET\_KEY = os.getenv("SECRET\_KEY")

ALGORITHM = "HS256"

pwd\_context = CryptContext(schemes=\["bcrypt"], deprecated="auto")

oauth2\_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")



def hash\_password(password: str) -> str:

&#x20;   return pwd\_context.hash(password)



def verify\_password(plain: str, hashed: str) -> bool:

&#x20;   return pwd\_context.verify(plain, hashed)



def create\_access\_token(data: dict, expires\_delta=None) -> str:

&#x20;   to\_encode = data.copy()

&#x20;   expire = datetime.utcnow() + (expires\_delta or timedelta(hours=24))

&#x20;   to\_encode.update({"exp": expire})

&#x20;   return jwt.encode(to\_encode, SECRET\_KEY, algorithm=ALGORITHM)



def decode\_token(token: str) -> dict:

&#x20;   try:

&#x20;       return jwt.decode(token, SECRET\_KEY, algorithms=\[ALGORITHM])

&#x20;   except JWTError as e:

&#x20;       raise HTTPException(status\_code=401, detail="Token inválido o expirado",

&#x20;                        headers={"WWW-Authenticate": "Bearer"})



async def get\_current\_user(token=Depends(oauth2\_scheme)) -> dict:

&#x20;   payload = decode\_token(token)

&#x20;   username = payload.get("sub")

&#x20;   if not username:

&#x20;       raise HTTPException(401, "Token sin identidad válida (sub)")

&#x20;   with SessionLocal() as db:

&#x20;       user = db.execute(text(

&#x20;           "SELECT id, username, rol\_id, activo FROM usuarios WHERE username=:u"

&#x20;       ), {"u": username}).fetchone()

&#x20;       if not user or not user.activo:

&#x20;           raise HTTPException(401, f"Usuario '{username}' no encontrado o inactivo")

&#x20;       return {"user\_id": user.id, "username": user.username, "rol\_id": user.rol\_id}



def require\_role(allowed\_roles: List\[int]):

&#x20;   async def role\_checker(user=Depends(get\_current\_user)):

&#x20;       if user\["rol\_id"] not in allowed\_roles:

&#x20;           raise HTTPException(403, f"Acceso denegado. Rol {user\['rol\_id']} no permitido")

&#x20;       return user

&#x20;   return role\_checker



def authenticate\_user(username: str, password: str) -> Optional\[dict]:

&#x20;   with SessionLocal() as db:

&#x20;       user = db.execute(text(

&#x20;           "SELECT id, username, email, hashed\_password, rol\_id, activo FROM usuarios WHERE username=:u OR email=:u"

&#x20;       ), {"u": username}).fetchone()

&#x20;       if not user or not verify\_password(password, user.hashed\_password) or not user.activo:

&#x20;           return None

&#x20;       return {"id": user.id, "username": user.username, "email": user.email, "rol\_id": user.rol\_id}

```



\### 4. Validar Security Module

Ejecutar el siguiente comando para validar:



```bash

docker exec bm-app python3 -c "

from app.core.security import hash\_password, verify\_password, create\_access\_token, decode\_token

import json

h = hash\_password('test123')

assert verify\_password('test123', h) == True

t = create\_access\_token({'sub':'test','rol\_id':1})

p = decode\_token(t)

print('✅ Security OK')

"

```



\## Output Esperado

\* \*\*Archivo:\*\* `src/core/security.py` creado.

\* \*\*Dependencias:\*\* Instaladas correctamente.

\* \*\*Base de Datos:\*\* Tablas `roles` y `usuarios` creadas en BD.

\* \*\*Estado Final:\*\* Usuario `admin` listo para ser insertado (paso siguiente).

```

