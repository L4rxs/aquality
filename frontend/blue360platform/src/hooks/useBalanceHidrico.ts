import { useQuery } from "@tanstack/react-query";
import { apiClient } from "@/lib/api/client";
import { toast } from "sonner";

// ──────────────────────────────────────────────────────────────────────
// TIPOS DE DATOS PARA EL BALANCE HÍDRICO (R23: Comentarios en español, R4: TS Strict)
// ──────────────────────────────────────────────────────────────────────

export type SectorBalance = {
  id: string;
  nombre: string;
  caudal_entrada_ls: number;
  caudal_facturado_ls: number;
  caudal_perdido_ls: number;
  ianc_pct: number;
  alerta_sspd: boolean;
};

export type MunicipioBalance = {
  timestamp: string;
  municipio: string;
  entrada_ls: number;
  facturado_ls: number;
  perdido_ls: number;
  ianc_pct: number;
  alerta_sspd: boolean;
};

export type BalanceCompleto = {
  municipio: string;
  ultimoRegistro: MunicipioBalance | null;
  sectores: SectorBalance[];
  historico: MunicipioBalance[];
};

// ──────────────────────────────────────────────────────────────────────
// GENERACIÓN DE HISTÓRICO DE MOCK DE CONTINGENCIA (Resiliencia Offline - R19)
// ──────────────────────────────────────────────────────────────────────

const generarMockBalance = (municipioCodigo: string): MunicipioBalance[] => {
  const historico: MunicipioBalance[] = [];
  const now = new Date();
  
  // Nombre legible según código
  const nombreMun = municipioCodigo.charAt(0).toUpperCase() + municipioCodigo.slice(1);

  // Generar 24 días de histórico hacia atrás
  for (let i = 23; i >= 0; i--) {
    const ptTime = new Date(now.getTime() - i * 24 * 3600 * 1000);
    ptTime.setHours(12, 0, 0, 0); // mediodía
    
    // Simular un caudal de entrada diario con fluctuaciones leves
    const baseEntrada = 145.0 + Math.sin(i * 0.4) * 8.0;
    const entrada = baseEntrada + (Math.random() - 0.5) * 4.0;
    
    // El IANC oscila alrededor de ~31% con fluctuaciones operacionales
    const ianc = 29.5 + Math.cos(i * 0.3) * 2.5 + (Math.random() - 0.5) * 1.5;
    const perdido = (entrada * ianc) / 100;
    const facturado = entrada - perdido;

    historico.push({
      timestamp: ptTime.toISOString(),
      municipio: nombreMun,
      entrada_ls: parseFloat(entrada.toFixed(2)),
      facturado_ls: parseFloat(facturado.toFixed(2)),
      perdido_ls: parseFloat(perdido.toFixed(2)),
      ianc_pct: parseFloat(ianc.toFixed(2)),
      alerta_sspd: ianc > 30.0,
    });
  }

  return historico;
};

// ──────────────────────────────────────────────────────────────────────
// DISTRIBUCIÓN MATEMÁTICA OPERATIVA POR SECTOR (R23)
// ──────────────────────────────────────────────────────────────────────

export function calcularSectoresDesdeMunicipio(ultimo: MunicipioBalance): SectorBalance[] {
  const totalEntrada = ultimo.entrada_ls;

  // Sectores con ponderaciones fijas de volumen y sus porcentajes de pérdida (IANC)
  const coeficientes = [
    { id: "SEC-CENTRO", nombre: "Centro", pesoCaudal: 0.35, ianc: 15.20 }, // Centro comercial/residencial, pocas fugas
    { id: "SEC-NORTE", nombre: "Norte", pesoCaudal: 0.25, ianc: 42.30 },   // Zona crítica, alta tasa de pérdidas (Alerta SSPD)
    { id: "SEC-SUR", nombre: "Sur", pesoCaudal: 0.15, ianc: 7.80 },       // Red nueva de expansión, pérdidas óptimas
    { id: "SEC-ORIENTE", nombre: "Oriente", pesoCaudal: 0.25, ianc: 26.50 } // Suburbio, pérdidas moderadas
  ];

  return coeficientes.map((c) => {
    const caudalEntrada = totalEntrada * c.pesoCaudal;
    const caudalPerdido = (caudalEntrada * c.ianc) / 100;
    const caudalFacturado = caudalEntrada - caudalPerdido;

    return {
      id: c.id,
      nombre: c.nombre,
      caudal_entrada_ls: parseFloat(caudalEntrada.toFixed(2)),
      caudal_facturado_ls: parseFloat(caudalFacturado.toFixed(2)),
      caudal_perdido_ls: parseFloat(caudalPerdido.toFixed(2)),
      ianc_pct: c.ianc,
      alerta_sspd: c.ianc > 30.0,
    };
  });
}

// ──────────────────────────────────────────────────────────────────────
// HOOK PERSONALIZADO useBalanceHidrico (R7, R12, R19, R23)
// ──────────────────────────────────────────────────────────────────────

export function useBalanceHidrico(municipioId: number = 1) {
  // Traducir ID a código para API
  const municipioCodigo = municipioId === 1 ? "cerete" : "cerete";

  return useQuery<BalanceCompleto>({
    queryKey: ["balance-hidrico", municipioId],
    queryFn: async () => {
      try {
        console.log(`[BLUE360] Consultando balance hídrico (IANC) para municipio: ${municipioCodigo}...`);
        
        // Consumir el endpoint de IANC
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const response = await apiClient.get<{ total: number; datos: any[] }>("/balance/ianc", {
          params: { municipio: municipioCodigo },
        });

        const rawDatos = response.data?.datos ?? [];

        if (rawDatos.length === 0) {
          throw new Error("No hay registros de balance en el servidor");
        }

        // Mapear registros de API a tipo MunicipioBalance
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        const historico: MunicipioBalance[] = rawDatos.map((d: any) => ({
          timestamp: d.timestamp,
          municipio: d.municipio,
          entrada_ls: d.entrada_ls,
          facturado_ls: d.facturado_ls,
          perdido_ls: d.perdido_ls,
          ianc_pct: d.ianc_pct,
          alerta_sspd: d.alerta_sspd,
        }));

        const ultimoRegistro = historico[0]; // El primero en orden DESC es el último
        const sectores = calcularSectoresDesdeMunicipio(ultimoRegistro);

        console.log(`[BLUE360] Balance obtenido exitosamente del servidor. Último IANC: ${ultimoRegistro.ianc_pct}%`);
        return {
          municipio: ultimoRegistro.municipio,
          ultimoRegistro,
          sectores,
          historico,
        };
      } catch (error) {
        console.warn(`[BLUE360] Fallo al cargar balance desde servidor. Activando fallback local de contingencia:`, error);
        
        // Alerta al usuario de modo de contingencia
        toast.info("Cargando simulaciones de balance hídrico local (contingencia).");
        
        const historicoMock = generarMockBalance(municipioCodigo);
        const ultimoRegistro = historicoMock[0];
        const sectores = calcularSectoresDesdeMunicipio(ultimoRegistro);

        return {
          municipio: "Cereté",
          ultimoRegistro,
          sectores,
          historico: historicoMock,
        };
      }
    },
    refetchInterval: 1800000, // Refrescar cada 30 minutos (Regla R12: Balance regulatorio es lento)
    staleTime: 900000, // 15 minutos
  });
}
