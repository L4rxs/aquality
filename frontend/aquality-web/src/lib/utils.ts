// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

// Combines conditional class names using clsx and tailwind-merge to solve Tailwind conflicts
export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}
