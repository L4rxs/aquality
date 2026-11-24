-- =============================================================================
-- Garantiza municipios base para visualizacion en Grafana
-- Seguro e idempotente: no elimina ni modifica logica de negocio
-- =============================================================================

INSERT INTO municipios (codigo, nombre, departamento, poblacion, bounding_box, activo)
VALUES
    ('cerete', 'Cerete', 'Cordoba', 85000, ST_MakeEnvelope(-75.83, 8.87, -75.78, 8.92, 4326), true),
    ('cienaga_de_oro', 'Cienaga de Oro', 'Cordoba', 45000, ST_MakeEnvelope(-75.63, 8.88, -75.57, 8.94, 4326), true),
    ('sahagun', 'Sahagun', 'Cordoba', 90000, ST_MakeEnvelope(-75.45, 8.93, -75.40, 8.98, 4326), true),
    ('san_carlos', 'San Carlos', 'Cordoba', 22000, ST_MakeEnvelope(-75.73, 8.76, -75.68, 8.80, 4326), true)
ON CONFLICT (codigo) DO UPDATE SET
    nombre = EXCLUDED.nombre,
    departamento = EXCLUDED.departamento,
    poblacion = EXCLUDED.poblacion,
    bounding_box = EXCLUDED.bounding_box,
    activo = TRUE,
    actualizado_en = NOW();

-- Verificacion rapida
SELECT id, codigo, nombre, activo
FROM municipios
WHERE codigo IN ('cerete', 'cienaga_de_oro', 'sahagun', 'san_carlos')
ORDER BY codigo;
