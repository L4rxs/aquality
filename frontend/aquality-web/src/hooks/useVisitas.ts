// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";
import { apiClient } from "@/lib/api/client";
import {
  PLAZOS_MS,
  describirErrorEspera,
  intervaloMientras,
  reintentarSiTransitorio,
  retrasoReintento,
  usePlazoEspera,
} from "@/lib/tareas/espera";

// ──────────────────────────────────────────────────────────────────────
// Planes de visita de campo preparados desde la oficina (F12).
//   GET    /visitas/sugerencias?red_id=       puntos sugeridos con su porqué
//   GET    /visitas/planes?red_id=            planes de la red
//   POST   /visitas/planes                    crear
//   GET    /visitas/planes/{id}               detalle
//   PATCH  /visitas/planes/{id}               nombre, fecha/hora, notas
//   POST/PATCH/DELETE /visitas/planes/{id}/puntos[/{pid}]
//   POST   /visitas/planes/{id}/enlaces       enlace de solo lectura (token una vez)
//   POST   /visitas/planes/{id}/enlaces/{eid}/revocar
//   POST   /visitas/planes/{id}/enlaces/renovar  generar enlace nuevo (revoca los vigentes)
//   POST   /visitas/planes/{id}/pdf           hoja imprimible con QR
//   POST   /visitas/planes/{id}/cerrar        cierre con su resumen de confianza
// Nada se estima aquí: sin simulación a la hora de la visita el backend
// devuelve el motivo ("Sin simulación para esa hora").
// ──────────────────────────────────────────────────────────────────────

export type Motivo = { tipo: string; texto: string; severidad?: string; nivel?: number };

export type Sugerencia = {
  nodo_id: string;
  puntaje: number;
  motivos: Motivo[];
  nivel: number | null;
  lat: number | null;
  lon: number | null;
  /** F27b: nodos a pocos metros agrupados en este punto (una sola medición en campo). */
  cercanos?: { nodo_id: string; distancia_m: number }[];
};

export type Lectura = {
  medicion_id: number;
  fecha_hora: string;
  presion_mca: number | null;
  presion_simulada_mca: number | null;
  delta_mca: number | null;
  instrumento_codigo: string;
  tipo_captura: string;
  operario: string | null;
  lecturas: number;
};

export type PuntoPlan = {
  id: number;
  numero: number;
  nodo_id: string;
  origen: "sugerido" | "manual";
  motivos: Motivo[];
  acceso: string | null;
  instrumento: string;
  lat: number | null;
  lon: number | null;
  presion_esperada_mca: number | null;
  banda_min_mca: number | null;
  banda_max_mca: number | null;
  sin_simulacion: string | null;
  nivel_inicial: number | null;
  nivel_actual: number | null;
  lectura: Lectura | null;
};

export type EnlacePlan = {
  id: number;
  creado_en: string;
  vence_en: string;
  revocado_en: string | null;
  ultimo_uso_en: string | null;
  usos: number;
  creado_por: string | null;
  vigente: boolean;
};

export type ResumenCierre = {
  puntos: number;
  cubiertos: number;
  pendientes: string[];
  comparados: number;
  sin_comparar: string[];
  nuevos_n3: string[];
  en_n3: number;
  mae_mca: number | null;
  sesgo_mca: number | null;
  por_punto: {
    nodo_id: string;
    nivel_inicial: number | null;
    nivel_final: number | null;
    cubierto: boolean;
    comparada: boolean;
    delta_mca: number | null;
  }[];
  red_antes: Record<string, number> | null;
  red_despues: Record<string, number>;
  porcentaje_n3_antes: number | null;
  porcentaje_n3_despues: number;
  nota: string;
};

export type DetallePlan = {
  id: number;
  nombre: string;
  notas: string | null;
  estado: "abierto" | "cerrado";
  red: { id: number; codigo: string; nombre: string };
  fecha_visita: string;
  hora_local: number;
  creado_por: string | null;
  creado_en: string;
  cerrado_por: string | null;
  cerrado_en: string | null;
  simulacion: {
    estado: "pendiente" | "ejecutando" | "lista" | "error";
    hora: number;
    modelo_sha256: string | null;
    calculada_en: string | null;
    vigente: boolean;
    motivo: string | null;
  };
  puntos: PuntoPlan[];
  cobertura: { total: number; cubiertos: number; pendientes: number };
  resumen_cierre: ResumenCierre | null;
  enlaces: EnlacePlan[];
};

export type PlanResumen = {
  id: number;
  nombre: string;
  fecha_visita: string;
  estado: "abierto" | "cerrado";
  simulacion_estado: string;
  creado_en: string;
  cerrado_en: string | null;
  creado_por: string | null;
  puntos: number;
  cubiertos: number;
};

export type EnlaceCreado = { id: number; token: string; url: string; vence_en: string; aviso?: string };

const K = "visitas";

export function useSugerencias(redId: number | null, activo: boolean) {
  return useQuery({
    queryKey: [K, "sugerencias", redId],
    queryFn: async () => (await apiClient.get(`/visitas/sugerencias`, { params: { red_id: redId, limite: 60 } })).data as {
      sugerencias: Sugerencia[];
      candidatos: number;
      nodos_con_banda: number;
      criterio: string;
    },
    enabled: redId != null && activo,
    staleTime: 30_000,
  });
}

export function usePlanes(redId: number | null) {
  return useQuery({
    queryKey: [K, "planes", redId],
    queryFn: async () =>
      ((await apiClient.get(`/visitas/planes`, { params: { red_id: redId } })).data as { planes: PlanResumen[] }).planes,
    enabled: redId != null,
  });
}

const SIMULACION_EN_CURSO = new Set(["pendiente", "ejecutando"]);

/**
 * Detalle de un plan; mientras la simulación a la hora de la visita está en
 * curso, se sondea. Paso 0 de F10a: reintenta solo errores transitorios, deja de
 * sondear ante un error, tiene plazo y expone `errorEspera` y `reintentar`.
 */
export function usePlan(planId: number | null) {
  const plazo = usePlazoEspera(planId, PLAZOS_MS.visita);
  const tareaVigilada = useRef<string | null>(null);
  const consulta = useQuery({
    queryKey: [K, "plan", planId],
    queryFn: async () => {
      const d = (await apiClient.get(`/visitas/planes/${planId}`)).data as DetallePlan;
      if (SIMULACION_EN_CURSO.has(d.simulacion.estado)) {
        // Cada simulación nueva tiene su propio plazo
        const clave = `${d.simulacion.calculada_en ?? ""}:${d.simulacion.hora}`;
        if (tareaVigilada.current !== clave) {
          tareaVigilada.current = clave;
          plazo.reiniciar();
        }
        plazo.comprobar();
      } else {
        tareaVigilada.current = null;
      }
      return d;
    },
    enabled: planId != null,
    retry: reintentarSiTransitorio,
    retryDelay: retrasoReintento,
    refetchInterval: (q) => {
      const d = q.state.data as DetallePlan | undefined;
      return intervaloMientras(!!d && SIMULACION_EN_CURSO.has(d.simulacion.estado), q.state.status, 2000);
    },
  });
  const { refetch } = consulta;
  const reintentar = () => {
    plazo.reiniciar();
    void refetch();
  };
  return {
    ...consulta,
    errorEspera: consulta.isError ? describirErrorEspera(consulta.error) : null,
    reintentar,
  };
}

function useInvalidar() {
  const qc = useQueryClient();
  return (plan?: DetallePlan) => {
    if (plan) qc.setQueryData([K, "plan", plan.id], plan);
    qc.invalidateQueries({ queryKey: [K, "planes"] });
  };
}

export function useCrearPlan() {
  const inv = useInvalidar();
  return useMutation({
    mutationFn: async (body: { red_id: number; nombre: string; fecha_visita: string; notas?: string; nodos: string[] }) =>
      (await apiClient.post(`/visitas/planes`, body)).data as DetallePlan,
    onSuccess: inv,
  });
}

export function useEditarPlan(planId: number) {
  const inv = useInvalidar();
  return useMutation({
    mutationFn: async (body: { nombre?: string; fecha_visita?: string; notas?: string | null }) =>
      (await apiClient.patch(`/visitas/planes/${planId}`, body)).data as DetallePlan,
    onSuccess: inv,
  });
}

export function useAgregarPunto(planId: number) {
  const inv = useInvalidar();
  return useMutation({
    mutationFn: async (body: { nodo_id: string; acceso?: string; instrumento?: string }) =>
      (await apiClient.post(`/visitas/planes/${planId}/puntos`, body)).data as DetallePlan,
    onSuccess: inv,
  });
}

export function useEditarPunto(planId: number) {
  const inv = useInvalidar();
  return useMutation({
    mutationFn: async ({ id, ...body }: { id: number; acceso?: string; instrumento?: string }) =>
      (await apiClient.patch(`/visitas/planes/${planId}/puntos/${id}`, body)).data as DetallePlan,
    onSuccess: inv,
  });
}

export function useQuitarPunto(planId: number) {
  const inv = useInvalidar();
  return useMutation({
    mutationFn: async (id: number) => (await apiClient.delete(`/visitas/planes/${planId}/puntos/${id}`)).data as DetallePlan,
    onSuccess: inv,
  });
}

export function useSimularPlan(planId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async () => (await apiClient.post(`/visitas/planes/${planId}/simular`)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: [K, "plan", planId] }),
  });
}

export function useCrearEnlace(planId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (dias: number) =>
      (await apiClient.post(`/visitas/planes/${planId}/enlaces`, { dias })).data as EnlaceCreado,
    onSuccess: () => qc.invalidateQueries({ queryKey: [K, "plan", planId] }),
  });
}

/**
 * "Generar enlace nuevo" (paso 0 de F10a): revoca los enlaces vigentes del plan
 * y crea uno. Queda en la bitácora de accesos.
 */
export function useRenovarEnlace(planId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (dias: number) =>
      (await apiClient.post(`/visitas/planes/${planId}/enlaces/renovar`, { dias })).data as EnlaceCreado & {
        revocados: number[];
      },
    onSuccess: () => qc.invalidateQueries({ queryKey: [K, "plan", planId] }),
  });
}

export function useRevocarEnlace(planId: number) {
  const inv = useInvalidar();
  return useMutation({
    mutationFn: async (enlaceId: number) =>
      (await apiClient.post(`/visitas/planes/${planId}/enlaces/${enlaceId}/revocar`)).data as DetallePlan,
    onSuccess: inv,
  });
}

/**
 * Descarga la hoja imprimible y devuelve el enlace de su QR. Paso 0 de F10a:
 * si el plan ya tiene un enlace vigente, el servidor lo reutiliza (`nuevo:
 * false`); solo crea uno si no hay ninguno.
 */
export function useDescargarPdf(planId: number) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (dias: number) => {
      const r = await apiClient.post(`/visitas/planes/${planId}/pdf`, { dias }, { responseType: "blob" });
      const url = window.URL.createObjectURL(new Blob([r.data], { type: "application/pdf" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `plan_visita_${planId}.pdf`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      window.URL.revokeObjectURL(url);
      return {
        enlace: (r.headers["x-enlace-visita"] as string | undefined) ?? null,
        nuevo: r.headers["x-enlace-visita-nuevo"] === "1",
      };
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: [K, "plan", planId] }),
  });
}

export function useCerrarPlan(planId: number) {
  const inv = useInvalidar();
  return useMutation({
    mutationFn: async (confirmar_pendientes: boolean) =>
      (await apiClient.post(`/visitas/planes/${planId}/cerrar`, { confirmar_pendientes })).data as DetallePlan,
    onSuccess: inv,
  });
}
