// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

// Combina nombres de clases condicionales utilizando clsx y tailwind-merge para resolver conflictos de Tailwind
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
