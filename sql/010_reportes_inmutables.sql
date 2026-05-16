-- Fase 7.5e: Inmutabilidad y Hardening de Reportes SSPD

-- 1. Añadir campos para hash y estado
ALTER TABLE reportes_generados 
ADD COLUMN IF NOT EXISTS sha256_hash VARCHAR(64),
ADD COLUMN IF NOT EXISTS estado VARCHAR(20) DEFAULT 'borrador';

-- 2. Asegurar que los estados válidos están en un check
ALTER TABLE reportes_generados
DROP CONSTRAINT IF EXISTS chk_reporte_estado;
ALTER TABLE reportes_generados
ADD CONSTRAINT chk_reporte_estado CHECK (estado IN ('borrador', 'aprobado', 'bloqueado'));

-- 3. Crear función de trigger para bloquear modificaciones/eliminaciones
CREATE OR REPLACE FUNCTION trg_prevent_mod_bloqueado()
RETURNS TRIGGER AS $$
BEGIN
    IF TG_OP = 'UPDATE' THEN
        IF OLD.estado = 'bloqueado' AND NEW.estado = 'bloqueado' THEN
            RAISE EXCEPTION 'Un reporte bloqueado es inmutable y no puede ser modificado';
        END IF;
    ELSIF TG_OP = 'DELETE' THEN
        IF OLD.estado = 'bloqueado' THEN
            RAISE EXCEPTION 'Un reporte bloqueado es inmutable y no puede ser eliminado';
        END IF;
    END IF;
    
    RETURN COALESCE(NEW, OLD);
END;
$$ LANGUAGE plpgsql;

-- 4. Aplicar trigger a la tabla
DROP TRIGGER IF EXISTS trigger_reportes_inmutables ON reportes_generados;
CREATE TRIGGER trigger_reportes_inmutables
BEFORE UPDATE OR DELETE ON reportes_generados
FOR EACH ROW EXECUTE FUNCTION trg_prevent_mod_bloqueado();
