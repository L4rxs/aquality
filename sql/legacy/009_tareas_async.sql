CREATE TABLE IF NOT EXISTS tareas_async (
  id VARCHAR(50) PRIMARY KEY,
  tipo_tarea VARCHAR(50) NOT NULL,
  referencia_id INTEGER NOT NULL,
  municipio_id INTEGER NOT NULL,
  estado VARCHAR(20) DEFAULT 'PENDIENTE',
  resultado JSONB,
  error TEXT,
  creado_en TIMESTAMPTZ DEFAULT NOW(),
  actualizado_en TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_tareas_async_ref ON tareas_async(tipo_tarea, referencia_id);
CREATE INDEX IF NOT EXISTS idx_tareas_async_mun ON tareas_async(municipio_id, estado);
