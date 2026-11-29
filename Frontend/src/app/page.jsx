import Image from "next/image";
import Link from "next/link";
import PublicLayout from "@/shared/layouts/PublicLayout";
import HomeSearch from "@/features/public/home/components/HomeSearch";

const collectionCardClass =
  "group rounded-lg border border-[#e7dfd9] bg-white p-5 transition hover:border-[#a3141c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]";

export default function HomePage() {
  return (
    <PublicLayout>
      <main className="flex-1">
        <section className="relative isolate flex w-full items-center justify-center overflow-hidden bg-[#1a0609] px-5 py-10 sm:px-8 sm:py-12 lg:min-h-[560px]">
          <Image
            src="/brand/biblioteca-banner.png"
            alt=""
            fill
            priority
            sizes="100vw"
            className="object-cover object-center"
          />
          <div
            aria-hidden="true"
            className="absolute inset-0 bg-gradient-to-b from-[#160508]/70 via-[#24080d]/64 to-[#140407]/72"
          />
          <div className="relative z-10 mx-auto flex w-full max-w-4xl flex-col items-center text-center">
            <div className="-my-8 flex justify-center sm:-my-10">
              <Image
                src="/brand/biblioteca_logo.png"
                alt="Biblioteca Eduardo Cote Lamus"
                width={1024}
                height={1024}
                priority
                className="h-auto w-[190px] object-contain drop-shadow-[0_2px_10px_rgba(0,0,0,0.45)] sm:w-[240px]"
              />
            </div>
            <h1 className="mt-2 text-3xl font-bold leading-tight tracking-tight text-white drop-shadow-[0_2px_8px_rgba(0,0,0,0.45)] sm:text-4xl lg:text-[2.625rem]">
              Universidad Francisco de Paula Santander
            </h1>
            <p className="mt-2.5 max-w-2xl text-base font-medium leading-7 text-white/95 drop-shadow-[0_1px_6px_rgba(0,0,0,0.45)] sm:text-lg">
              Bases de datos académicas para la Comunidad Institucional
            </p>
            <HomeSearch />
            <Link
              href="/directorio"
              className="mt-4 inline-flex min-h-11 items-center rounded-sm px-2 text-sm font-semibold text-white underline decoration-[#c9a45c] underline-offset-4 transition hover:text-white/85 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-white"
            >
              Explorar todo el directorio <span aria-hidden="true" className="ml-2">→</span>
            </Link>
          </div>
        </section>
        <section aria-label="Colecciones" className="mx-auto grid max-w-7xl gap-4 px-5 pt-10 pb-12 sm:grid-cols-2 sm:px-8 sm:pt-12 lg:grid-cols-3 lg:pt-14 lg:pb-16">
          <Link
            href="/directorio?tipo=bases"
            className={collectionCardClass}
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-7 w-7 text-[#a3141c]" fill="none" stroke="currentColor" strokeWidth="1.7">
              <ellipse cx="12" cy="5" rx="8" ry="3" />
              <path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3" />
            </svg>
            <span className="mt-4 block text-xs font-bold uppercase tracking-widest text-[#a3141c]">01 / Colección</span>
            <h2 className="mt-2 text-xl font-bold text-[#1f1a1a] group-hover:text-[#a3141c]">Bases de datos</h2>
            <p className="mt-2 text-sm leading-6 text-[#5c5252]">Fuentes especializadas para tu trabajo académico.</p>
          </Link>
          <Link
            href="/directorio?tipo=revistas"
            className={collectionCardClass}
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-7 w-7 text-[#a3141c]" fill="none" stroke="currentColor" strokeWidth="1.7">
              <path d="M5 3.5h14v17H5zM8 7h8M8 10h8M8 13h6M8 17h8" />
            </svg>
            <span className="mt-4 block text-xs font-bold uppercase tracking-widest text-[#a3141c]">02 / Colección</span>
            <h2 className="mt-2 text-xl font-bold text-[#1f1a1a] group-hover:text-[#a3141c]">Revistas</h2>
            <p className="mt-2 text-sm leading-6 text-[#5c5252]">Publicaciones para mantenerte al día.</p>
          </Link>
          <Link
            href="/asistente"
            className={`${collectionCardClass} sm:col-span-2 lg:col-span-1`}
          >
            <svg aria-hidden="true" viewBox="0 0 24 24" className="h-7 w-7 text-[#c9a45c]" fill="none" stroke="currentColor" strokeWidth="1.7">
              <path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z" />
              <path d="M8 9h8M8 13h5" />
            </svg>
            <span className="mt-4 block text-xs font-bold uppercase tracking-widest text-[#a3141c]">03 / Asistente IA</span>
            <h2 className="mt-2 text-xl font-bold text-[#1f1a1a] group-hover:text-[#a3141c]">Asistente de búsqueda</h2>
            <p className="mt-2 text-sm leading-6 text-[#5c5252]">Describe tu tema y obtén cadenas de búsqueda adaptadas a las plataformas del directorio.</p>
          </Link>
        </section>
      </main>
    </PublicLayout>
  );
}