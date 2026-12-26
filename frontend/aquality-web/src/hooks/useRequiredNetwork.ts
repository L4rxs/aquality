// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useEffect } from "react";
import { useMapStore } from "@/store/mapStore";
import { useNetworks, type AvailableNetwork } from "@/hooks/useNetworks";

/**
 * Specific network for the modules that work on a single network (/watermain, /calibrations). Step
 * 0 of F6: the bar said "Todas las redes" while the analysis ran over a fixed network. If there is
 * no chosen network (or the chosen one no longer exists), the first real network of the backend is
 * set in the store, and the top bar shows it; an id that does not come from the API is never
 * assumed.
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
