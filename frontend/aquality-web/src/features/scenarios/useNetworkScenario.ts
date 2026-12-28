// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { useActiveNetworkId } from "@/hooks/useActiveNetworkId";
import { useNetworks } from "@/hooks/useNetworks";
import { useScenarioStatus } from "@/hooks/useSimulation";
import { useScenarioStore } from "@/store/scenarioStore";

/**
 * The open scenario, only if it belongs to the active network. The store remembers a single scenario and
 * the network is changed from any page, so whoever shows it reads it here and not from the store.
 * `isOther` says that the open scenario is known to be of another network.
 */
export function useNetworkScenario() {
  const openId = useScenarioStore((s) => s.activeScenarioId);
  const networkId = useActiveNetworkId();
  const { data: networks } = useNetworks();
  const { data } = useScenarioStatus(openId);
  const network = networks?.find((n) => n.id === networkId) ?? null;
  const scenario = data && network && data.network_code === network.code ? data : null;
  const isOther = !!data && !!network && !scenario;
  return { network, scenario, scenarioId: isOther ? null : openId };
}
