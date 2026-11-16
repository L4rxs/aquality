import React from "react";
import AnadirRedPanel from "@/features/redes/AnadirRedPanel";

export const metadata = {
  title: "Añadir Red | Blue360 Platform",
  description: "Despliegue de un nuevo gemelo digital desde archivo .inp",
};

export default function AnadirRedPage() {
  return (
    <div className="h-full w-full bg-surface-base/80 pt-20 pb-4">
      <AnadirRedPanel />
    </div>
  );
}
