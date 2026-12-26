// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import type { Metadata } from "next";
import PublicVisit from "@/features/visits/PublicVisit";

export const metadata: Metadata = {
  title: "Plan de visita · AQUALITY",
  // A link with a token must not be indexed nor send its URL as the referrer
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

export default function Page() {
  return <PublicVisit />;
}
