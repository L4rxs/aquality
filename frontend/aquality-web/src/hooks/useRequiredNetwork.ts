// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import { useMapStore } from "@/store/mapStore";
import { useNetworks, type AvailableNetwork } from "@/hooks/useNetworks";

/**
 * Red concreta para los módulos que trabajan sobre una sola red (/watermain,
 * /calibrations). Paso 0 de F6: la barra decía "Todas las redes" mientras el
 * análisis corría sobre una red fija. Si no hay red elegida (o la elegida ya
 * no existe), se fija la primera red real del backend en el store, y la barra
 * superior la muestra; nunca se supone un id que no venga de la API.
 */
export function useRequiredNetwork(): {
  network: AvailableNetwork | null;
  networkId: number | null;
  loading: boolean;
  error: boolean;
  noNetworks: boolean;
} {
  const selected = useMapStore((s) => s.selectedNetworkId);
  const setNetworkId = useMapStore((s) => s.setNetworkId);
  const { data: networks, isLoading, isError } = useNetworks();

  const network = networks?.find((r) => r.id === selected) ?? null;

  useEffect(() => {
    if (networks && networks.length > 0 && !network) setNetworkId(networks[0].id);
  }, [networks, network, setNetworkId]);

  return {
    network,
    networkId: network?.id ?? null,
    loading: isLoading,
    error: isError,
    noNetworks: !!networks && networks.length === 0,
  };
}
