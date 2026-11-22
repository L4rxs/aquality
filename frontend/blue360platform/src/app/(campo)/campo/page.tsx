import { Suspense } from "react";
import CampoPage from "@/features/campo/CampoPage";

export default function Page() {
  return (
    <Suspense fallback={null}>
      <CampoPage />
    </Suspense>
  );
}
