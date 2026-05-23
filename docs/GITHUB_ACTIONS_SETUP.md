# Configuración de GitHub Actions para BlueMetrics

Esta guía detalla las configuraciones necesarias en el repositorio de GitHub para habilitar la Integración Continua (CI) y la Entrega Continua (CD).

---

## 🔑 Permisos del Repositorio en GitHub

Para que los workflows automatizados publiquen imágenes en GitHub Container Registry (GHCR) y generen releases formales de GitHub, se deben asegurar los siguientes privilegios en el repositorio remoto:

### 1. Permisos del Workflow de GitHub Actions
1. Ir a la pestaña **`Settings`** de tu repositorio en GitHub.
2. Navegar a **`Actions`** → **`General`** en la barra lateral izquierda.
3. Desplazarse hasta el final a la sección **`Workflow permissions`**.
4. Seleccionar la opción:
   - ✅ **`Read and write permissions`** (Permisos de lectura y escritura).
5. Hacer clic en **`Save`** (Guardar).

> [!NOTE]
> Este permiso es fundamental para permitir que el pipeline de Release cree tags dinámicos, inyecte releases y adjunte los instaladores al GitHub Release usando el token efímero de seguridad (`secrets.GITHUB_TOKEN`).

### 2. Vinculación y Visibilidad de Paquetes en GHCR
Una vez que el workflow `release.yml` se ejecute por primera vez (al empujar un tag o dispararlo de forma manual), publicará automáticamente la imagen Docker `bluemetrics/api` en GitHub Container Registry (`ghcr.io`).

Para gestionar su acceso:
1. Ir a tu página de perfil u organización de GitHub y abrir la pestaña **`Packages`**.
2. Hacer clic en el paquete **`bluemetrics/api`**.
3. Navegar a **`Package settings`** en la derecha.
4. En **`Manage Actions access`**, verificar que el repositorio tiene acceso de **`Write`** (Escritura) o **`Admin`**.
5. *(Opcional)* Si deseas que el paquete sea público para instalaciones sin autenticación en clientes, en **`Danger Zone`** hacer clic en **`Change visibility`** y seleccionar **`Public`**.

---

## 🔒 Secretos de Repositorio (Secrets)

**¡No se requieren secretos adicionales!** El pipeline está diseñado bajo los estándares más estrictos de seguridad de DevOps:
- Usa `secrets.GITHUB_TOKEN` provisto nativamente por GitHub Actions en tiempo de ejecución.
- **Evita** el uso de tokens de acceso personal (PAT) de larga duración o secretos externos que expongan el repositorio.

Si en el futuro deseas integraciones por ejemplo de alertas en Slack ante despliegues exitosos, puedes definir el secreto `SLACK_WEBHOOK` en:
`Settings` → `Secrets and variables` → `Actions` → `Repository secrets`.

---

## 🧪 Procedimiento de Verificación en Actions

Para validar la correcta configuración remota sin afectar releases formales:

1. **Crear un tag de pruebas local:**
   ```bash
   git tag v9.2.0-rc1
   ```
2. **Subir el tag al servidor de GitHub:**
   ```bash
   git push origin v9.2.0-rc1
   ```
3. **Validación:**
   - Ve a la pestaña **`Actions`** en la interfaz web de GitHub.
   - Selecciona el pipeline **`Release Pipeline`** y confirma que se ejecuta con éxito.
   - Revisa que en la pestaña de **`Releases`** de GitHub se haya creado el pre-release `v9.2.0-rc1` con todos los artefactos empaquetados adjuntos.
   - Confirma la existencia del paquete Docker en tu perfil de GitHub.
4. **Limpieza del tag de prueba:**
   ```bash
   git tag -d v9.2.0-rc1
   git push origin :refs/tags/v9.2.0-rc1
   ```
