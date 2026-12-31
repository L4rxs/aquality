// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React, { useState } from "react";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import type { ModuleAttention } from "@/hooks/useModuleAttention";

const motionPreference = vi.hoisted(() => ({ reduce: false }));
vi.mock("framer-motion", async (orig) => {
  const real = await orig<typeof import("framer-motion")>();
  return { ...real, useReducedMotion: () => motionPreference.reduce };
});
const attention = vi.hoisted(() => ({
  value: {} as { data?: ModuleAttention; isError: boolean; refetch: () => void },
}));
vi.mock("@/hooks/useModuleAttention", () => ({ useModuleAttention: () => attention.value }));
vi.mock("next/link", () => ({
  default: React.forwardRef<HTMLAnchorElement, React.AnchorHTMLAttributes<HTMLAnchorElement>>(function L(p, ref) {
    // jsdom does not navigate: stop the default action after the component's onClick
    return <a ref={ref} {...p} onClick={(e) => { p.onClick?.(e); e.preventDefault(); }} />;
  }),
}));
import ModuleLauncher from "./ModuleLauncher";
import { filterGroups, groupsForRole, moduleForPath } from "./modules";

beforeEach(() => {
  vi.restoreAllMocks();
  motionPreference.reduce = false;
  attention.value = { data: { network_id: 1, items: [], unavailable: [] }, isError: false, refetch: vi.fn() };
});

function Launcher({ role = "admin", onSelect = vi.fn() }: { role?: string; onSelect?: (p: string) => void }) {
  const groups = groupsForRole(role);
  const [open, setOpen] = useState(false);
  return (
    <ModuleLauncher
      groups={groups}
      active={moduleForPath("/telemetry", groups)}
      open={open}
      onOpenChange={setOpen}
      onSelect={(m) => {
        onSelect(m.path);
        setOpen(false);
      }}
      networkId={1}
      networkName="Red de prueba"
    />
  );
}

const nextFrame = () => act(() => new Promise((r) => requestAnimationFrame(() => r(null))));
const focusedName = () => document.activeElement?.getAttribute("aria-label");
async function openBoard(props = {}) {
  render(<Launcher {...props} />);
  fireEvent.keyDown(window, { key: "k", ctrlKey: true });
  await nextFrame();
  return screen.getByRole("dialog", { name: "Tablero de turno" });
}

describe("ModuleLauncher", () => {
  it("en reposo solo muestra el módulo actual; al abrir, el tablero con todos los grupos", () => {
    render(<Launcher />);
    const pill = screen.getByRole("button", { name: "Telemetría: cambiar de módulo" });
    expect(pill.getAttribute("aria-expanded")).toBe("false");
    expect(pill.getAttribute("data-shortcut")).toBe("ready");
    expect(screen.queryByRole("dialog")).toBeNull();
    fireEvent.click(pill);
    const menu = screen.getByRole("menu", { name: "Módulos" });
    for (const name of ["Operación", "Campo", "Gestión", "Modelo", "Administración"])
      expect(within(menu).getByRole("group", { name })).toBeTruthy();
    expect(within(menu).getAllByRole("menuitem")).toHaveLength(20);
    expect(screen.getByRole("menuitem", { name: "Telemetría" }).getAttribute("aria-current")).toBe("page");
    expect(screen.getByText(/Red de prueba/)).toBeTruthy();
  });

  it("Ctrl+K enfoca el módulo actual, las flechas navegan y Esc devuelve el foco", async () => {
    // jsdom has no layout: tiles in two columns, as the first group of the board
    vi.spyOn(Element.prototype, "getBoundingClientRect").mockImplementation(function (this: Element) {
      const at = [...document.querySelectorAll('[role="menuitem"]')].indexOf(this);
      return new DOMRect((at % 2) * 100, Math.floor(at / 2) * 50, 90, 40);
    });
    await openBoard();
    expect(focusedName()).toBe("Telemetría");
    fireEvent.keyDown(document.activeElement!, { key: "ArrowRight" });
    expect(focusedName()).toBe("Anomalías");
    fireEvent.keyDown(document.activeElement!, { key: "ArrowDown" });
    expect(focusedName()).toBe("Escenarios");
    fireEvent.keyDown(document.activeElement!, { key: "Home" });
    expect(focusedName()).toBe("Centro de operaciones");
    fireEvent.keyDown(document.activeElement!, { key: "ArrowLeft" });
    expect(focusedName()).toBe("Accesos");
    fireEvent.keyDown(window, { key: "Escape" });
    await nextFrame();
    expect(focusedName()).toBe("Telemetría: cambiar de módulo");
  });

  it("el foco no sale del tablero con Tab en ningún sentido", async () => {
    await openBoard();
    const search = screen.getByRole("textbox", { name: "Buscar módulo" });
    fireEvent.keyDown(document.activeElement!, { key: "Tab" });
    expect(document.activeElement).toBe(search);
    fireEvent.keyDown(search, { key: "Tab", shiftKey: true });
    expect(focusedName()).toBe("Telemetría");
    // Also from a tile reached with the arrows, which is not the tab stop
    fireEvent.keyDown(document.activeElement!, { key: "End" });
    fireEvent.keyDown(document.activeElement!, { key: "Tab" });
    expect(document.activeElement).toBe(search);
  });

  it("escribir lleva al buscador, filtra sin tildes y Enter elige el primero", async () => {
    const onSelect = vi.fn();
    await openBoard({ onSelect });
    const search = screen.getByRole("textbox", { name: "Buscar módulo" });
    fireEvent.keyDown(document.activeElement!, { key: "c" });
    expect(document.activeElement).toBe(search);
    fireEvent.change(search, { target: { value: "CALIBRACION" } });
    expect(screen.getAllByRole("menuitem")).toHaveLength(1);
    fireEvent.change(search, { target: { value: "zzz" } });
    expect(screen.getByText("Ningún módulo coincide con “zzz”.")).toBeTruthy();
    fireEvent.change(search, { target: { value: "cloro" } });
    fireEvent.keyDown(search, { key: "Enter" });
    expect(onSelect).toHaveBeenCalledWith("/quality");
  });

  it("lo pendiente se dice con forma y texto, y enciende la ficha del módulo", async () => {
    attention.value.data = {
      network_id: 1,
      items: [
        { module: "map", level: "alarm", count: 2, message: "2 alertas sin atender", details: [{ title: "Presión baja · nodo J-12", note: "3 mca", network: "Red A", since: null }] },
        { module: "remote-control", level: "notice", count: 1, message: "1 orden por decidir", details: [] },
        { module: "quality", level: "no_data", count: null, message: "Sin datos de cloro residual", details: [] },
      ],
      unavailable: ["stumpy"],
    };
    const onSelect = vi.fn();
    await openBoard({ onSelect });
    const panel = within(screen.getByRole("region", { name: /Requiere atención/ }));
    const cards = panel.getAllByRole("listitem");
    expect(cards.map((c) => c.firstElementChild!.textContent)).toEqual([
      "Alarma: ■ 2 alertas sin atenderMapaIr al módulo",
      "Pendiente: 1 orden por decidirTelecontrolIr al módulo",
      "Sin datos: Sin datos de cloro residualCalidadIr al módulo",
    ]);
    // Short by default; the details open on demand and say what is left in the module
    const toggle = panel.getByRole("button", { name: /2 alertas sin atender/ });
    expect(panel.getAllByRole("button")).toHaveLength(1);
    expect(toggle.getAttribute("aria-expanded")).toBe("false");
    const details = document.getElementById(toggle.getAttribute("aria-controls")!)!;
    expect(details.hidden).toBe(true);
    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(details.hidden).toBe(false);
    // The network is only named when all of them are shown at once
    expect(details.textContent).toBe("Presión baja · nodo J-123 mcaHay 1 más en el módulo.");
    expect(panel.getByText(/No se pudo consultar: Anomalías/)).toBeTruthy();
    const tile = screen.getByRole("menuitem", { name: "Mapa: 2 alertas sin atender" });
    expect(tile.style.getPropertyValue("--icon-accent")).toBe("var(--status-alarm)");
    // A routine task or missing data is not abnormal: no colour
    expect(screen.getByRole("menuitem", { name: "Telecontrol" }).style.getPropertyValue("--icon-accent")).toBe("");
    fireEvent.click(panel.getByRole("link", { name: "Ir al módulo Telecontrol" }), { button: 0 });
    expect(onSelect).toHaveBeenCalledWith("/remote-control");
  });

  it("distingue sin pendientes, cargando y error; nunca da por sano lo que no pudo consultar", async () => {
    await openBoard();
    expect(screen.getByText("No hay nada pendiente.")).toBeTruthy();
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    attention.value = { data: undefined, isError: false, refetch: vi.fn() };
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    expect(screen.queryByText("Consultando los módulos…")).toBeTruthy();
  });

  it("si falla la consulta se puede reintentar y los módulos siguen disponibles", async () => {
    attention.value = { data: undefined, isError: true, refetch: vi.fn() };
    await openBoard();
    fireEvent.click(screen.getByRole("button", { name: "Reintentar" }));
    expect(attention.value.refetch).toHaveBeenCalled();
    expect(screen.queryByText("No hay nada pendiente.")).toBeNull();
    expect(screen.getAllByRole("menuitem")).toHaveLength(20);
  });

  it("con movimiento reducido el primer cuadro ya es el final", () => {
    motionPreference.reduce = true;
    render(<Launcher />);
    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const board = screen.getByRole("dialog");
    expect([board, ...board.querySelectorAll<HTMLElement>("*")].filter((e) => e.style?.opacity === "0")).toHaveLength(0);
  });
});

describe("catálogo de módulos", () => {
  it("Administración y Herramientas dependen del rol", () => {
    expect(groupsForRole("operador").map((g) => g.id)).not.toContain("administration");
    expect(groupsForRole("operador")[0]?.modules.map((m) => m.name)).not.toContain("Herramientas");
    expect(groupsForRole("ingeniero")[0]?.modules.map((m) => m.name)).toContain("Herramientas");
    expect(groupsForRole("admin")[0]?.modules.map((m) => m.name)).toContain("Herramientas");
    expect(groupsForRole("ingeniero").at(-1)?.modules.map((m) => m.name)).toEqual(["Firma"]);
    expect(groupsForRole("admin").at(-1)?.modules.map((m) => m.name)).toEqual(["Firma", "Usuarios", "Accesos"]);
  });

  it("reconoce el módulo de cada ruta; '/' es el mapa", () => {
    const g = groupsForRole("admin");
    expect(moduleForPath("/", g)?.name).toBe("Mapa");
    expect(moduleForPath("/overview", g)?.name).toBe("Centro de operaciones");
    expect(moduleForPath("/audits/3", g)?.name).toBe("Auditoría");
    expect(moduleForPath("/desconocido", g)).toBeNull();
  });

  it("una búsqueda vacía no filtra", () => {
    const g = groupsForRole("admin");
    expect(filterGroups(g, "  ")).toBe(g);
  });
});
