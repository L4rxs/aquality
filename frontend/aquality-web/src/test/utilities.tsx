// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Common utilities of the unit tests (Vitest + Testing Library).
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import type { ReactNode } from "react";

/** QueryClient like the one of the app (retry 1) but without cache between tests. */
export function createWrapper() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } } });
  function Wrapper({ children }: { children: ReactNode }) {
    return <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>;
  }
  return { queryClient, Wrapper };
}

/** Error with the axios shape for an HTTP response. */
export function errorHttp(status: number, detail?: string) {
  return Object.assign(new Error(`HTTP ${status}`), {
    isAxiosError: true,
    response: { status, data: detail ? { detail } : "<html>502 Bad Gateway</html>" },
  });
}

/** Error with the axios shape for a timeout. */
export function timedOutError() {
  return Object.assign(new Error("timeout of 30000ms exceeded"), {
    isAxiosError: true,
    code: "ECONNABORTED",
    request: {},
  });
}
