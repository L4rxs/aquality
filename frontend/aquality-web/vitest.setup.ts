// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
// Unmounts each screen when its test ends. Testing Library only does it by itself with the Vitest
// globals active; without this, React may keep working when jsdom has already closed and the run
// fails with "window is not defined".
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(() => cleanup());
