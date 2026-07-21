// Formulario de modificación individual para escenarios What-If
// Usa Select para tipo, Input para elemento_id, e inputs dinámicos por tipo
// Cada tipo tiene parámetros diferentes según MODIFICACION_PARAMETROS

import { useState } from 'react';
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
    <form onSubmit={handleSubmit} className="flex flex-col gap-2.5 p-3.5 bg-bg-surface rounded-md border border-border-default">
      <span className="text-xs font-semibold text-text-primary mb-0.5">
        Agregar Modificación
      </span>

      {/* Tipo de modificación */}
      <div className="flex flex-col gap-1">
        <label className="text-[10px] font-semibold uppercase tracking-wider text-text-muted">
          Tipo
        </label>
        <select
          value={tipo}
          onChange={(e) => setTipo(e.target.value as ModificacionTipo)}
          className="px-2.5 py-1.5 rounded-md border border-border-default bg-bg-secondary text-text-primary text-xs outline-none focus:border-cyan-400"
        >
          {TIPOS.map((t) => (
            <option key={t} value={t}>
              {MODIFICACION_TIPO_LABELS[t]}
            </option>
          ))}
        </select>
      </div>

      {/* ID del elemento */}
      <div className="flex flex-col gap-1">
        <label className="text-[10px] font-semibold uppercase tracking-wider text-text-muted">
          Elemento ID
        </label>
        <input
          type="text"
          value={elementoId}
          onChange={(e) => setElementoId(e.target.value)}
          placeholder="ej: V-12, P-45, J-101"
          className="px-2.5 py-1.5 rounded-md border border-border-default bg-bg-secondary text-text-primary text-xs outline-none focus:border-cyan-400"
          required
        />
      </div>

      {/* Parámetro dinámico según tipo */}
      {paramKey && (
        <div className="flex flex-col gap-1">
          <label className="text-[10px] font-semibold uppercase tracking-wider text-text-muted">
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
            className="px-2.5 py-1.5 rounded-md border border-border-default bg-bg-secondary text-text-primary text-xs outline-none focus:border-cyan-400"
            required
          />
        </div>
      )}

      {/* Descripción opcional */}
      <div className="flex flex-col gap-1">
        <label className="text-[10px] font-semibold uppercase tracking-wider text-text-muted">
          Descripción (opcional)
        </label>
        <input
          type="text"
          value={descripcion}
          onChange={(e) => setDescripcion(e.target.value)}
          placeholder="Cerrar válvula principal del sector norte"
          className="px-2.5 py-1.5 rounded-md border border-border-default bg-bg-secondary text-text-primary text-xs outline-none focus:border-cyan-400"
        />
      </div>

      <button 
        type="submit" 
        className="mt-1 px-4 py-2 rounded-md border border-cyan-400 bg-cyan-400/10 text-cyan-400 text-xs font-semibold hover:bg-cyan-400/20 transition-colors"
      >
        + Agregar
      </button>
    </form>
  );
}
