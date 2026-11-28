import { Suspense } from "react";
import DirectoryExplorer from "@/features/public/directory/components/DirectoryExplorer";

export const metadata = { title: "Directorio | Biblioteca" };

export default function DirectoryPage() {
  return (
    <Suspense fallback={<div className="mx-auto w-full max-w-7xl flex-1 px-5 py-8 text-sm text-[#5c5252] sm:px-8">Cargando directorio…</div>}>
      <DirectoryExplorer />
    </Suspense>
  );
}