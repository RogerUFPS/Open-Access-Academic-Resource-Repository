import localFont from "next/font/local";

// Archivos originales de https://github.com/google/fonts (ofl/sourcesans3 y
// ofl/opensans). Las licencias OFL se conservan junto a las fuentes.
// Al servirlas localmente, el build no depende de las respuestas de Google Fonts.
export const sourceSans = localFont({
  src: "./SourceSans3.ttf",
  variable: "--font-source-sans",
  weight: "200 900",
  style: "normal",
  display: "swap",
});

export const openSans = localFont({
  src: "./OpenSans.ttf",
  weight: "300 800",
  style: "normal",
  display: "swap",
});
