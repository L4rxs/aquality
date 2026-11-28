// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import type { Metadata } from "next";
import VisitaPublica from "@/features/visitas/VisitaPublica";

export const metadata: Metadata = {
  title: "Plan de visita · AQUALITY",
  // Un enlace con token no debe indexarse ni enviar la URL como referente
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default function Page() {
  return <VisitaPublica />;
}
