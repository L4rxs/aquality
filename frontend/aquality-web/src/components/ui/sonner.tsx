// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client"

import { useTheme } from "@/components/ThemeProvider"
import { Toaster as Sonner, type ToasterProps } from "sonner"
import { InfoIcon } from "lucide-react"

const Toaster = ({ ...props }: ToasterProps) => {
  const { theme = "system" } = useTheme()

  return (
    <Sonner
      theme={theme as ToasterProps["theme"]}
      className="toaster group"
      // F24b: confirmaciones con la misma doble codificación que el resto de la
      // interfaz. Éxito: visto que se traza una vez, en el color del texto (sin
      // verde). Error: ■ de alarma. Advertencia: ▲ en contorno. Carga: barra fina.
      icons={{
        success: (
          <svg viewBox="0 0 16 16" className="size-4 text-fg" aria-hidden>
            <path d="M3 8.5l3.2 3L13 4.5" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" className="visto-trazo" />
          </svg>
        ),
        info: <InfoIcon className="size-4 text-fg-muted" />,
        warning: (
          <svg viewBox="0 0 16 16" className="size-4 text-status-warning" aria-hidden>
            <path d="M8 2.5l6 11H2z" fill="none" stroke="currentColor" strokeWidth={1.75} strokeLinejoin="round" />
          </svg>
        ),
        error: <span className="inline-block size-3.5 bg-status-alarm" aria-hidden />,
        loading: (
          <span className="relative inline-block h-1 w-4 overflow-hidden rounded-full bg-surface-raised" aria-hidden>
            <span className="barra-indeterminada absolute inset-y-0 w-1/2 bg-fg-muted" />
          </span>
        ),
      }}
      style={
        {
          "--normal-bg": "var(--popover)",
          "--normal-text": "var(--popover-foreground)",
          "--normal-border": "var(--border)",
          "--border-radius": "var(--radius)",
        } as React.CSSProperties
      }
      toastOptions={{
        classNames: {
          toast: "cn-toast",
        },
      }}
      {...props}
    />
  )
}

export { Toaster }
