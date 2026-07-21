## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)
    at async useAnomalias.useQuery (src/hooks/useAnomalias.ts:115:26)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console AxiosError

## Error Message
Network Error

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)
    at async useForecast.useQuery (src/hooks/useForecast.ts:122:26)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)
    at async loadAssets (src/hooks/useShutdownAnalysis.ts:81:41)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)
    at async useTelecontrol.useQuery[dispositivosQuery] (src/hooks/useTelecontrol.ts:102:26)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)


## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)
    at async useReportes.useQuery[reportesQuery] (src/hooks/useReportes.ts:102:26)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)
    at async loadAssets (src/hooks/useShutdownAnalysis.ts:81:41)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)
    at async useBalanceHidrico.useQuery (src/hooks/useBalanceHidrico.ts:122:26)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console Error

## Error Message
[BLUE360] Error en respuesta de API [CONEXION]: "Network Error" {}


    at <unknown> (src/lib/api/client.ts:62:13)
    at async useCalidadAgua.useQuery (src/hooks/useCalidadAgua.ts:172:26)

## Code Frame
  60 |     }
  61 |
> 62 |     console.error(`[BLUE360] Error en respuesta de API [${error.response?.status ?? "CONEX...
     |             ^
  63 |       url: originalRequest?.url,
  64 |       data: error.response?.data,
  65 |     });

Next.js version: 16.2.6 (Turbopack)

## Error Type
Console TypeError

## Error Message
Cannot read properties of undefined (reading 'getSource')


    at BalanceMapOverlay.useEffect (src/features/balance/BalanceMapOverlay.tsx:113:24)
    at BalancePage (src/app/balance/page.tsx:38:7)

## Code Frame
  111 |     try {
  112 |       // ─── 2. Cargar/Actualizar la fuente GeoJSON de sectores ───
> 113 |       if (!mapInstance.getSource("balance-sectores")) {
      |                        ^
  114 |         mapInstance.addSource("balance-sectores", {
  115 |           type: "geojson",
  116 |           data: geojson as any,

Next.js version: 16.2.6 (Turbopack)



