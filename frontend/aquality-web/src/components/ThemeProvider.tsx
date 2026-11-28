// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { leerConMigracion } from "@/lib/clavesAntiguas";

type Theme = "light" | "dark" | "system";

type ThemeProviderProps = {
  children: React.ReactNode;
  defaultTheme?: Theme;
  storageKey?: string;
};

type ThemeProviderState = {
  theme: Theme;
  setTheme: (theme: Theme) => void;
};

const ThemeProviderContext = createContext<ThemeProviderState | undefined>(undefined);

// Proveedor de Tema que gestiona el modo oscuro (dark) y claro (light) de la plataforma
export function ThemeProvider({
  children,
  defaultTheme = "system",
  storageKey = "aq-theme",
  ...props
}: ThemeProviderProps) {
  const [theme, setThemeState] = useState<Theme>(defaultTheme);

  // Cargar el tema persistido desde localStorage al montar
  useEffect(() => {
    const storedTheme = leerConMigracion(localStorage, storageKey) as Theme;
    if (storedTheme) {
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setThemeState(storedTheme);
    }
  }, [storageKey]);

  // Sincronizar el tema con las clases del elemento raíz (HTML)
  useEffect(() => {
    const root = window.document.documentElement;
    root.classList.remove("light", "dark");

    if (theme === "system") {
      const systemTheme = window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";
      root.classList.add(systemTheme);
      return;
    }

    root.classList.add(theme);
  }, [theme]);

  const setTheme = (newTheme: Theme) => {
    localStorage.setItem(storageKey, newTheme);
    setThemeState(newTheme);
  };

  return (
    <ThemeProviderContext.Provider
      value={{
        theme,
        setTheme,
      }}
      {...props}
    >
      {children}
    </ThemeProviderContext.Provider>
  );
}

// Hook personalizado para acceder de forma rápida al tema activo y cambiarlo
export function useTheme() {
  const context = useContext(ThemeProviderContext);
  if (!context) {
    throw new Error("[AQUALITY] useTheme debe utilizarse dentro de un ThemeProvider");
  }
  return context;
}
