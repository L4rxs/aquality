import { useQuery } from '@tanstack/react-query';
import { apiClient } from '../client';
import type { FeatureCollection } from 'geojson';

export function useNodos() {
  return useQuery<FeatureCollection>({
    queryKey: ['red', 'nodos'],
    queryFn: async () => {
      const response = await apiClient.get<FeatureCollection>('/red/nodos');
      return response.data;
    },
    staleTime: 300_000, // 5 minutos (la red no cambia frecuentemente)
  });
}

export function useTuberias() {
  return useQuery<FeatureCollection>({
    queryKey: ['red', 'tuberias'],
    queryFn: async () => {
      const response = await apiClient.get<FeatureCollection>('/red/tuberias');
      return response.data;
    },
    staleTime: 300_000,
  });
}
