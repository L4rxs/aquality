// Copyright (c) 2026 Aquality S.A.S. (en constitución). Todos los derechos reservados.
import React from "react";
import AddNetworkPanel from "@/features/networks/AddNetworkPanel";

export const metadata = {
  title: "Añadir Red | Aquality",
  description: "Despliegue de un nuevo gemelo digital desde archivo .inp",
};

export default function AddNetworkPage() {
  return (
    <div className="h-full w-full bg-surface-base/80 pt-20 pb-4">
      <AddNetworkPanel />
    </div>
  );
}
