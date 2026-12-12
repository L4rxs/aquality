// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React, { useState } from "react";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

// F24d: se puede forzar la preferencia de movimiento reducido por prueba
const movimiento = vi.hoisted(() => ({ reducir: false }));
vi.mock("framer-motion", async (orig) => {
  const real = await orig<typeof import("framer-motion")>();
  return { ...real, useReducedMotion: () => movimiento.reducir };
});
import LanzadorModulos from "./LanzadorModulos";
import { gruposPorRol, moduloDeRuta } from "./modulos";

vi.mock("next/link", () => ({
  default: React.forwardRef<HTMLAnchorElement, React.AnchorHTMLAttributes<HTMLAnchorElement>>(function L(p, ref) {
    // jsdom no navega: se evita la acción por defecto después del onClick del componente
    return <a ref={ref} {...p} onClick={(e) => { p.onClick?.(e); e.preventDefault(); }} />;
  }),
}));

afterEach(() => {
  cleanup();
  movimiento.reducir = false;
});

function Prueba({ rol = "admin", alElegir = vi.fn() }: { rol?: string; alElegir?: (p: string) => void }) {
  const grupos = gruposPorRol(rol);
  const [abierto, setAbierto] = useState(false);
  return (
    <LanzadorModulos
      grupos={grupos}
      activo={moduloDeRuta("/telemetria", grupos)}
      abierto={abierto}
      onAbiertoChange={setAbierto}
      onElegir={(m) => {
        alElegir(m.path);
        setAbierto(false);
      }}
    />
  );
}

const esperarFrame = () => act(() => new Promise((r) => requestAnimationFrame(() => r(null))));

describe("LanzadorModulos (F24b)", () => {
  it("en reposo solo muestra el módulo actual; al abrir lista los grupos con roles de menú", async () => {
    render(<Prueba />);
    const pastilla = screen.getByRole("button", { name: "Telemetría: cambiar de módulo" });
    expect(pastilla.getAttribute("aria-expanded")).toBe("false");
    expect(screen.queryByRole("menu")).toBeNull();
    fireEvent.click(pastilla);
    expect(screen.getByRole("menu", { name: "Módulos" })).toBeTruthy();
    expect(screen.getByRole("group", { name: "Operación" })).toBeTruthy();
    expect(screen.getByRole("group", { name: "Administración" })).toBeTruthy();
    expect(screen.getByRole("menuitem", { name: "Calibración" })).toBeTruthy();
    expect(screen.getByRole("menuitem", { name: "Telemetría" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByText("abre y cierra · flechas · Esc")).toBeTruthy();
  });

  it("Ctrl+K abre, el foco va al módulo actual, las flechas navegan y Esc cierra devolviendo el foco", async () => {
    render(<Prueba />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    await esperarFrame();
    expect(document.activeElement?.textContent).toBe("Telemetría");
    fireEvent.keyDown(screen.getByRole("menu"), { key: "ArrowDown" });
    expect(document.activeElement?.textContent).toBe("Anomalías");
    fireEvent.keyDown(screen.getByRole("menu"), { key: "Tab" });
    expect(document.activeElement?.textContent).toBe("Pronóstico");
    fireEvent.keyDown(window, { key: "Escape" });
    await esperarFrame();
    expect(screen.getByRole("button", { name: /cambiar de módulo/ })).toBe(document.activeElement);
  });

  it("elegir un módulo avisa y cierra", () => {
    const alElegir = vi.fn();
    render(<Prueba alElegir={alElegir} />);
    fireEvent.click(screen.getByRole("button", { name: /cambiar de módulo/ }));
    fireEvent.click(screen.getByRole("menuitem", { name: "Calidad" }), { button: 0 });
    expect(alElegir).toHaveBeenCalledWith("/calidad");
  });

  it("Administración depende del rol", () => {
    expect(gruposPorRol("operador").map((g) => g.id)).not.toContain("administracion");
    expect(gruposPorRol("ingeniero").at(-1)?.modulos.map((m) => m.name)).toEqual(["Firma"]);
    expect(gruposPorRol("admin").at(-1)?.modulos.map((m) => m.name)).toEqual(["Firma", "Usuarios", "Accesos"]);
  });

  it("moduloDeRuta: '/' es el mapa y /overview el centro de operaciones", () => {
    const g = gruposPorRol("admin");
    expect(moduloDeRuta("/", g)?.name).toBe("Mapa");
    expect(moduloDeRuta("/overview", g)?.name).toBe("Centro de operaciones");
    expect(moduloDeRuta("/desconocido", g)).toBeNull();
  });

  it("F24d: el atajo marca el botón cuando ya escucha", () => {
    render(<Prueba />);
    expect(screen.getByRole("button", { name: "Telemetría: cambiar de módulo" }).getAttribute("data-atajo")).toBe("listo");
  });

  it("F24d: con movimiento reducido el primer cuadro ya es el final (sin opacidad 0)", () => {
    movimiento.reducir = true;
    render(<Prueba />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const menu = screen.getByRole("menu", { name: "Módulos" });
    // Sin esperar ningún cuadro: nada empieza transparente ni recortado
    const transparentes = [...menu.querySelectorAll<HTMLElement>("*"), menu].filter((e) => e.style.opacity === "0");
    expect(transparentes).toHaveLength(0);
    expect(menu.style.clipPath).not.toContain("100%");
  });
});
