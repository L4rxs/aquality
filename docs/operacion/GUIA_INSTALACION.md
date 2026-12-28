# Guía de instalación desde cero

**Audiencia:** quien instala la plataforma en un servidor Linux y no conoce el proyecto.
**Resultado:** la plataforma en marcha con HTTPS, un administrador, un usuario por rol y respaldos diarios.

Los pasos van en orden. Cada bloque se copia y se pega; lo que va entre `<` y `>` lo reemplaza usted. Para actualizar una instalación que ya existe, use la [guía de actualización](GUIA_ACTUALIZACION.md).

---

## 1. Qué debe tener antes de empezar

| Qué | Detalle |
|---|---|
| Servidor | Linux de 64 bits (x86-64), 4 procesadores, 8 GB de memoria y 40 GB de disco libres. Mida el disco según lo que vaya a guardar |
| Permisos | Un usuario que pueda usar `sudo` |
| Acceso al código | Salida a `github.com`. Si el repositorio es privado, además un usuario de GitHub autorizado |
| Un nombre | Dominio propio (por ejemplo `aquality.empresa.com`) que apunte a la IP del servidor. Sin dominio, vea la sección 3 |
| Puertos | 80 y 443 abiertos hacia el servidor. Ningún otro |
| Internet | Para bajar las imágenes y, con dominio, para el certificado de Let's Encrypt |

## 2. Programas del servidor

1. Instale Docker Engine con Compose siguiendo la [guía oficial de Docker](https://docs.docker.com/engine/install/) para su distribución.
2. Instale lo demás (Ubuntu o Debian):

```bash
sudo apt-get update && sudo apt-get install -y git openssl curl python3 age
```

3. Compruebe. Los tres comandos deben responder sin error y Compose debe ser 2.24 o posterior:

```bash
sudo docker run --rm hello-world
docker compose version
git --version
```

Si `docker` exige `sudo`, agregue su usuario al grupo (`sudo usermod -aG docker $USER`), cierre la sesión y vuelva a entrar. Ese grupo da el mismo poder que `root`: solo para quien administra el servidor.

## 3. Nombre y certificado

- **Con dominio:** cree el registro DNS y compruebe que responde la IP del servidor (`getent hosts aquality.empresa.com`). El certificado se pide solo en el primer arranque.
- **Sin dominio (ensayo o red interna):** use un nombre terminado en `.internal`, por ejemplo `aquality.internal`. La plataforma crea su propio certificado y no sale a Internet a pedirlo. Cada equipo que la use necesita:
  1. una línea `<IP del servidor> aquality.internal` en su archivo `hosts`;
  2. confiar en el certificado raíz, que se saca del servidor **después** de la sección 6:

```bash
docker compose -f docker-compose.prod.yml cp caddy:/data/caddy/pki/authorities/local/root.crt ./aquality-ca.crt
```

Con certificado interno, un teléfono que lea el QR de un plan de visita también debe tener el nombre y el certificado. Para trabajo de campo real use un dominio.

## 4. Código y claves

La carpeta es siempre `/opt/aquality`: las demás guías y el respaldo automático la usan. Pida a su proveedor el nombre de la **versión entregada** (una rama o una etiqueta). Sin `--branch` se descarga `main`, que puede ser una versión anterior.

```bash
sudo mkdir -p /opt/aquality && sudo chown $USER /opt/aquality
git clone --branch <versión entregada> https://github.com/L4rxs/aquality.git /opt/aquality
cd /opt/aquality
scripts/generate_env.sh <aquality.empresa.com>
```

`generate_env.sh` crea el archivo `.env` con una clave distinta en cada campo, el dominio y permiso de lectura solo para su usuario. Compruebe que no quedó ningún valor de ejemplo; debe responder `0`:

```bash
grep -c '=GENERAR_' .env
```

Copie el `.env` al gestor de contraseñas de la organización. **Nunca** lo envíe por correo ni lo guarde junto a los respaldos.

Si el servidor no usa los puertos 80 y 443, o si 3000, 3001, 3002, 6379 u 8000 ya están ocupados, cambie los puertos al final del `.env` antes de seguir.

## 5. Cortafuegos

Abra solo 80 y 443, y el acceso por SSH desde donde usted administra. `sudo scripts/setup-ufw.sh` lo hace en Ubuntu; léalo antes, porque puede cerrarle la conexión SSH. La base de datos no se publica, y los demás puertos solo escuchan dentro del servidor.

## 6. Arranque

```bash
cd /opt/aquality
docker compose -f docker-compose.prod.yml build
docker compose -f docker-compose.prod.yml up -d
```

La primera vez construye las imágenes: baja varios gigas y tarda según la conexión. Al terminar:

```bash
docker compose -f docker-compose.prod.yml ps -a
```

- Todos los servicios deben decir `healthy` o `running`. Los *workers* tardan hasta dos minutos.
- `init` debe decir `Exited (0)`: es normal, solo prepara la base. Si dice otro número, lea por qué con `docker compose -f docker-compose.prod.yml logs init` y vaya a la sección 11.

## 7. Comprobar la instalación

La prueba de humo recorre la plataforma como un usuario. Deja una auditoría, un reporte y un plan de visita llamados «Humo»: córrala antes de cargar datos reales.

```bash
cd /opt/aquality
export COMPOSE_PROJECT_NAME=aquality
export HUMO_USUARIO=admin
read -rs HUMO_PASSWORD && export HUMO_PASSWORD   # pegue ADMIN_INICIAL_PASSWORD del .env y pulse Intro
BASE_URL=https://<aquality.empresa.com> scripts/humo_produccion.sh
unset HUMO_PASSWORD
```

- Con certificado interno agregue `CURL_CA_BUNDLE=./aquality-ca.crt` antes de `BASE_URL`, y la línea del archivo `hosts` también en el servidor.
- Sin `COMPOSE_PROJECT_NAME` la prueba no revisa Valkey, Grafana ni el usuario de la base.
- Usa la red de ejemplo de Cereté. Con `INICIALIZAR_REDES=false` no hay red y la prueba se detiene en las teselas.

## 8. Primer ingreso y usuarios

1. Abra `https://<aquality.empresa.com>` y entre con `ADMIN_INICIAL_USUARIO` y `ADMIN_INICIAL_PASSWORD` del `.env`.
2. En **Usuarios**, cree una cuenta por persona. No comparta cuentas: las aprobaciones y las firmas quedan a nombre de quien entra.

| Rol | Para quién |
|---|---|
| `admin` | Quien administra la instalación y las cuentas |
| `gerencia` | Dirección: consulta tableros, reportes y dictámenes |
| `ingeniero` | Modela, audita, calibra y aprueba |
| `operador` | Consulta la red, prepara cierres y registra mediciones |

3. Cree también una cuenta `admin` a su nombre, entre con ella y desactive la cuenta inicial. Toda cuenta creada aquí cambia su contraseña en el primer ingreso; la inicial no, y su contraseña quedó escrita en el `.env`.
4. Entre a Grafana desde el servidor (`http://127.0.0.1:3000`, usuario y clave `GRAFANA_ADMIN_*` del `.env`) y compruebe que abre.

## 9. Redes de demostración

La instalación trae cuatro redes de ejemplo (Cereté, Ciénaga de Oro, Sahagún y San Carlos). **No son el modelo de ningún operador** y llevan el rótulo «Red de demostración» en pantallas y documentos.

- Para no cargarlas, ponga `INICIALIZAR_REDES=false` en el `.env` antes del primer arranque.
- Una red propia se carga con **Agregar red** (rol `ingeniero` o `admin`). Marque la casilla de demostración si no es el modelo real.
- En una instalación anterior a E0e, tres de las cuatro no tenían el rótulo. Actívelo una vez por red, con la sesión del administrador: `PATCH /api/v1/networks/<id>` con `{"is_demo": true}` desde `/docs`.

## 10. Respaldos

Sin respaldo no hay instalación terminada. En un equipo de confianza, **no** en el servidor:

```bash
age-keygen -o aquality-respaldos.key
```

Guarde ese archivo en dos lugares separados: sin él los respaldos no se abren. En el `.env` del servidor ponga `RESPALDO_DESTINO` y `RESPALDO_AGE_DESTINATARIOS` (la línea *Public key*). Luego haga un respaldo y un simulacro de restauración, y programe el respaldo diario con las secciones 4 y 6 de la [guía de respaldo](GUIA_BACKUP_RESTORE.md).

Reinicie el servidor una vez y compruebe con el comando `ps -a` de la sección 6 que todo vuelve solo.

## 11. Problemas frecuentes

| Qué se ve | Por qué | Qué hacer |
|---|---|---|
| `falta en el .env; agregue …` | Falta esa clave | Créela con `openssl rand -hex 32` y repita `up -d` |
| `todavía tiene el texto del ejemplo` | El `.env` conserva un valor `GENERAR_…`, que es público | Ponga un valor propio y repita `up -d` |
| `La base rechaza POSTGRES_PASSWORD` | PostgreSQL guarda la clave cuando crea la base; el `.env` se cambió después | Instalación nueva y **sin datos**: `docker compose -f docker-compose.prod.yml down -v` **borra todo** y se empieza de nuevo. Con datos: reponga la clave anterior en el `.env` y use `sudo scripts/rotate-secrets.sh` |
| `Pool overlaps with other one` | El servidor ya usa esa red interna | Cambie `EDGE_NETWORK_PREFIX` en el `.env` |
| `port is already allocated` | Otro programa usa el puerto | Cambie el puerto al final del `.env` |
| El navegador dice que el certificado no es de confianza | Certificado interno, o el DNS todavía no apunta al servidor | Sección 3. Con dominio: `docker compose -f docker-compose.prod.yml logs caddy` |
| El enlace o el QR abren otra dirección | `PUBLIC_URL` no coincide con `DOMAIN` | Corríjalas en el `.env` y repita `up -d` |
| `Host not allowed` o descargas que fallan al construir | El servidor sale por un proxy corporativo | Permita `docker.io`, `ghcr.io`, `pypi.org`, `registry.npmjs.org` y `deb.debian.org` |

Para lo que ocurra después de instalar, vea el [manual de incidentes](RUNBOOK_INCIDENTES.md).
