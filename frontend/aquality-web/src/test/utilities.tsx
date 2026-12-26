// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Utilidades comunes de los tests unitarios (Vitest + Testing Library).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

/** QueryClient como el de la app (retry 1) pero sin caché entre tests. */
export function createWrapper() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });
  function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  }
  return { queryClient, Wrapper };
}

/** Error con la forma de axios para una respuesta HTTP. */
export function errorHttp(status: number, detail?: string) {
  return Object.assign(new Error(`HTTP ${status}`), {
    isAxiosError: true,
    response: { status, data: detail ? { detail } : "<html>502 Bad Gateway</html>" },
  });
}

/** Error con la forma de axios para un tiempo agotado. */
export function timedOutError() {
  return Object.assign(new Error("timeout of 30000ms exceeded"), {
    isAxiosError: true,
    code: "ECONNABORTED",
    request: {},
  });
}
