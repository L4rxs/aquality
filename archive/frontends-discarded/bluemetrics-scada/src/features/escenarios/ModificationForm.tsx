// Formulario de modificación individual para escenarios What-If
// Usa Select para tipo, Input para elemento_id, e inputs dinámicos por tipo
// Cada tipo tiene parámetros diferentes según MODIFICACION_PARAMETROS

import { useState } from 'react';
import { Text } from '@itwin/itwinui-react';
import type { Modificacion, ModificacionTipo } from '@/types/hydraulic';
import {
  MODIFICACION_TIPO_LABELS,
  MODIFICACION_PARAMETROS,
} from '@/types/hydraulic';

interface ModificationFormProps {
  onAdd: (mod: Modificacion) => void;
}

const TIPOS: ModificacionTipo[] = [
  'cerrar_valvula',
  'abrir_valvula',
  'cambiar_diametro',
  'cambiar_rugosidad',
  'agregar_demanda',
  'quitar_demanda',
  'cambiar_elevacion',
  'cerrar_bomba',
];

export function ModificationForm({ onAdd }: ModificationFormProps) {
  const [tipo, setTipo] = useState<ModificacionTipo>('cerrar_valvula');
  const [elementoId, setElementoId] = useState('');
  const [paramValue, setParamValue] = useState('');
  const [descripcion, setDescripcion] = useState('');

  const paramKey = MODIFICACION_PARAMETROS[tipo];

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!elementoId.trim()) return;

    const parametros: Record<string, number | string> = {};
    if (paramKey && paramValue) {
      parametros[paramKey] = parseFloat(paramValue);
    }

    onAdd({
      tipo,
      elemento_id: elementoId.trim(),
      parametros,
      descripcion: descripcion.trim() || undefined,
    });

    // Reset form pero mantener tipo
    setElementoId('');
    setParamValue('');
    setDescripcion('');
  };

  return (
    <form onSubmit={handleSubmit} style={formStyle}>
      <Text style={formTitleStyle}>Agregar Modificación</Text>

      {/* Tipo de modificación */}
      <div style={fieldStyle}>
        <label style={labelStyle}>Tipo</label>
        <select
          value={tipo}
          onChange={(e) => setTipo(e.target.value as ModificacionTipo)}
          style={selectStyle}
        >
          {TIPOS.map((t) => (
            <option key={t} value={t}>
              {MODIFICACION_TIPO_LABELS[t]}
            </option>
          ))}
        </select>
      </div>

      {/* ID del elemento */}
      <div style={fieldStyle}>
        <label style={labelStyle}>Elemento ID</label>
        <input
          type="text"
          value={elementoId}
          onChange={(e) => setElementoId(e.target.value)}
          placeholder="ej: V-12, P-45, J-101"
          style={inputStyle}
          required
        />
      </div>

      {/* Parámetro dinámico según tipo */}
      {paramKey && (
        <div style={fieldStyle}>
          <label style={labelStyle}>
            {paramKey === 'diametro_mm' && 'Diámetro (mm)'}
            {paramKey === 'rugosidad' && 'Rugosidad (C)'}
            {paramKey === 'demanda_ls' && 'Demanda (L/s)'}
            {paramKey === 'elevacion_m' && 'Elevación (m)'}
          </label>
          <input
            type="number"
            value={paramValue}
            onChange={(e) => setParamValue(e.target.value)}
            placeholder={
              paramKey === 'diametro_mm' ? '300' :
              paramKey === 'rugosidad' ? '100' :
              paramKey === 'demanda_ls' ? '5.0' :
              '45.0'
            }
            step="any"
            style={inputStyle}
            required
          />
        </div>
      )}

      {/* Descripción opcional */}
      <div style={fieldStyle}>
        <label style={labelStyle}>Descripción (opcional)</label>
        <input
          type="text"
          value={descripcion}
          onChange={(e) => setDescripcion(e.target.value)}
          placeholder="Cerrar válvula principal del sector norte"
          style={inputStyle}
        />
      </div>

      <button type="submit" style={addButtonStyle}>
        + Agregar
      </button>
    </form>
  );
}

// ── Estilos ─────────────────────────────────────────────────────────────

const formStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 10,
  padding: 14,
  backgroundColor: 'var(--scada-bg-surface)',
  borderRadius: 6,
  border: '1px solid var(--scada-border)',
};

const formTitleStyle: React.CSSProperties = {
  fontSize: 12,
  fontWeight: 600,
  color: 'var(--scada-text-primary)',
  marginBottom: 2,
};

const fieldStyle: React.CSSProperties = {
  display: 'flex',
  flexDirection: 'column',
  gap: 4,
};

const labelStyle: React.CSSProperties = {
  fontSize: 10,
  fontWeight: 600,
  textTransform: 'uppercase',
  letterSpacing: '0.06em',
  color: 'var(--scada-text-muted)',
};

const selectStyle: React.CSSProperties = {
  padding: '7px 10px',
  borderRadius: 4,
  border: '1px solid var(--scada-border)',
  backgroundColor: 'var(--scada-bg-secondary)',
  color: 'var(--scada-text-primary)',
  fontSize: 12,
  fontFamily: 'var(--scada-font-family)',
  outline: 'none',
};

const inputStyle: React.CSSProperties = {
  padding: '7px 10px',
  borderRadius: 4,
  border: '1px solid var(--scada-border)',
  backgroundColor: 'var(--scada-bg-secondary)',
  color: 'var(--scada-text-primary)',
  fontSize: 12,
  fontFamily: 'var(--scada-font-family)',
  outline: 'none',
};

const addButtonStyle: React.CSSProperties = {
  padding: '8px 16px',
  borderRadius: 4,
  border: '1px solid var(--scada-accent)',
  backgroundColor: 'rgba(79,195,247,0.1)',
  color: 'var(--scada-accent)',
  fontSize: 12,
  fontWeight: 600,
  cursor: 'pointer',
  fontFamily: 'var(--scada-font-family)',
  transition: 'background-color 150ms',
};
