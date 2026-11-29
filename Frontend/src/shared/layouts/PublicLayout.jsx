import Image from "next/image";
import { Source_Sans_3 } from "next/font/google";
import { Suspense } from "react";
import PublicNavigation from "@/shared/layouts/PublicNavigation";
import PublicChatWidget from "@/features/public/agent/PublicChatWidget";

const sourceSans = Source_Sans_3({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
});

const socialLinks = [
  {
    name: "Instagram",
    href: "https://www.instagram.com/bibliotecaufps",
    label: "Instagram de la Biblioteca Eduardo Cote Lamus",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
        <rect width="18" height="18" x="3" y="3" rx="5" />
        <circle cx="12" cy="12" r="4" />
        <circle cx="17.2" cy="6.8" r="1" fill="currentColor" stroke="none" />
      </svg>
    ),
  },
  {
    name: "Facebook",
    href: "https://www.facebook.com/bibliotecaufps/",
    label: "Facebook de la Biblioteca Eduardo Cote Lamus",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 24 24" className="h-6 w-6" fill="currentColor">
        <path d="M14.2 21v-8.2h2.75l.41-3.2H14.2V7.55c0-.93.26-1.56 1.59-1.56h1.7V3.13A22.7 22.7 0 0 0 15.02 3c-2.45 0-4.12 1.5-4.12 4.24V9.6H8.14v3.2h2.76V21h3.3Z" />
      </svg>
    ),
  },
  {
    name: "X",
    href: "https://x.com/bibliotecaUFPS",
    label: "X de la Biblioteca Eduardo Cote Lamus",
    icon: (
      <svg aria-hidden="true" viewBox="0 0 24 24" className="h-6 w-6" fill="currentColor">
        <path d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231 5.45-6.231Zm-1.161 17.52h1.833L7.084 4.126H5.117L17.083 19.77Z" />
      </svg>
    ),
  },
];

export default function PublicLayout({ children }) {
  return (
    <div className={`${sourceSans.className} flex min-h-screen flex-col bg-[#faf7f4] text-[#1f1a1a]`}>
      <header className="relative z-20 bg-[#7f1218] text-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-5 sm:px-8">
          <div className="flex items-center gap-3 py-2 sm:gap-4">
            <Image
              src="/brand/ufps_logo.png"
              alt="Universidad Francisco de Paula Santander"
              width={200}
              height={157}
              priority
              className="h-[34px] w-[44px] object-contain sm:h-[44px] sm:w-[56px]"
            />
            <span aria-hidden="true" className="h-8 w-px bg-white/45 sm:h-10" />
            <Image
              src="/brand/biblioteca_logo.png"
              alt="Biblioteca Eduardo Cote Lamus"
              width={1024}
              height={1024}
              priority
              className="h-[76px] w-[76px] object-contain sm:h-[92px] sm:w-[92px]"
            />
          </div>
          <Suspense fallback={null}>
            <PublicNavigation />
          </Suspense>
        </div>
      </header>
      {children}
      <footer
        className="mt-auto border-t-[3px] border-[#a3141c] bg-[#212121] text-[#d4d4d4]"
        style={{
          backgroundImage: "radial-gradient(circle, rgba(255,255,255,0.06) 0.8px, transparent 1px)",
          backgroundSize: "8px 8px",
        }}
      >
        <div className="mx-auto grid max-w-7xl grid-cols-1 items-center gap-8 px-5 pt-8 pb-24 text-center sm:px-8 lg:grid-cols-3 lg:gap-6 lg:pt-9 lg:pb-20 lg:text-left">
          <div className="flex items-center justify-center gap-4 lg:justify-start">
            <Image
              src="/brand/ufps_logo.png"
              alt="Universidad Francisco de Paula Santander"
              width={200}
              height={157}
              className="h-[38px] w-[48px] object-contain"
            />
            <Image
              src="/brand/biblioteca_logo.png"
              alt="Biblioteca Eduardo Cote Lamus"
              width={1024}
              height={1024}
              className="h-[72px] w-[72px] object-contain"
            />
          </div>

          <div className="flex flex-col items-center text-center">
            <p className="text-base font-bold text-white">Biblioteca Eduardo Cote Lamus</p>
            <p className="mt-1 text-sm text-[#d4d4d4]">Universidad Francisco de Paula Santander</p>
            <div className="mt-3 flex flex-col items-center gap-1 text-sm">
              <a
                href="mailto:adminbiblioteca@ufps.edu.co"
                className="rounded-sm px-1.5 py-0.5 text-[#d4d4d4] underline decoration-white/25 underline-offset-4 transition hover:text-white hover:decoration-[#c9a45c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                adminbiblioteca@ufps.edu.co
              </a>
              <a
                href="mailto:biblioteca@ufps.edu.co"
                className="rounded-sm px-1.5 py-0.5 text-[#d4d4d4] underline decoration-white/25 underline-offset-4 transition hover:text-white hover:decoration-[#c9a45c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
              >
                biblioteca@ufps.edu.co
              </a>
            </div>
          </div>

          <div className="flex flex-col items-center text-center lg:items-end lg:text-right">
            <p className="max-w-xs text-sm leading-6 text-[#d4d4d4]">
              Síguenos para conocer las novedades de nuestros servicios
            </p>
            <div className="mt-3 flex items-center gap-3">
              {socialLinks.map(({ name, href, label, icon }) => (
                <a
                  key={name}
                  href={href}
                  target="_blank"
                  rel="noopener noreferrer"
                  aria-label={label}
                  className="grid h-11 w-11 place-items-center rounded-full border border-white/15 bg-white/5 text-white transition hover:border-[#c9a45c] hover:bg-[#a3141c] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white"
                >
                  {icon}
                </a>
              ))}
            </div>
          </div>
        </div>
      </footer>
      <PublicChatWidget />
    </div>
  );
}