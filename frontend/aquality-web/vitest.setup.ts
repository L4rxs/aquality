// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Desmonta cada pantalla al terminar su prueba. Testing Library solo lo hace sola
// con los globales de Vitest activos; sin esto, React puede seguir trabajando
// cuando jsdom ya cerró y la corrida falla con "window is not defined".
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => cleanup());
