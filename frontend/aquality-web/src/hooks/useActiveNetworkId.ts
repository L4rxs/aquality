// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useMapStore } from "@/store/mapStore";
import { useNetworks } from "@/hooks/useNetworks";

/**
 * Network the single-network modules work on: the selected one or, without a selection,
 * the first network of the user's organization. `null` while the list loads or when there
 * are none. It never assumes an id: another organization's networks do not start at 1.
 */
export function useActiveNetworkId(): number | null {
  const selected = useMapStore((s) => s.selectedNetworkId);
  const { data: networks } = useNetworks();
  return selected ?? networks?.[0]?.id ?? null;
}
