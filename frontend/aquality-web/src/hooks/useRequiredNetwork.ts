// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import { useMapStore } from "@/store/mapStore";
import { useRedes, type RedDisponible } from "@/hooks/useNetworks";

/**
 * Red concreta para los módulos que trabajan sobre una sola red (/watermain,
 * /calibracion). Paso 0 de F6: la barra decía "Todas las redes" mientras el
 * análisis corría sobre una red fija. Si no hay red elegida (o la elegida ya
 * no existe), se fija la primera red real del backend en el store, y la barra
 * superior la muestra; nunca se supone un id que no venga de la API.
 */
export function useRedObligatoria(): {
  red: RedDisponible | null;
  redId: number | null;
  cargando: boolean;
  error: boolean;
  sinRedes: boolean;
} {
  const selected = useMapStore((s) => s.selectedNetworkId);
  const setNetworkId = useMapStore((s) => s.setNetworkId);
  const { data: redes, isLoading, isError } = useRedes();

  const red = redes?.find((r) => r.id === selected) ?? null;

  useEffect(() => {
    if (redes && redes.length > 0 && !red) setNetworkId(redes[0].id);
  }, [redes, red, setNetworkId]);

  return {
    red,
    redId: red?.id ?? null,
    cargando: isLoading,
    error: isError,
    sinRedes: !!redes && redes.length === 0,
  };
}
