const lowercaseConnectors = new Set([
  "de",
  "del",
  "la",
  "las",
  "el",
  "los",
  "y",
  "e",
  "o",
  "u",
  "en",
  "a",
  "con",
  "para",
  "por",
  "of",
  "the",
  "and",
  "in",
  "for",
  "on",
]);

export function capitalizeWords(text) {
  if (typeof text !== "string") return text;

  let wordIndex = 0;
  return text.replace(/\p{L}[\p{L}\p{M}\p{N}'’]*/gu, (word) => {
    const isConnector = wordIndex > 0 && lowercaseConnectors.has(word.toLocaleLowerCase("en"));
    wordIndex += 1;
    return isConnector ? word : `${word[0].toLocaleUpperCase("es")}${word.slice(1)}`;
  });
}

export function formatResourceName(value) {
  if (typeof value !== "string" || !value.trim()) return value;

  const trimmed = value.trim();
  const normalized = trimmed.toLocaleLowerCase("es");

  if (normalized === "doaj") return "DOAJ";
  if (normalized === "openalex") return "OpenAlex";
  if (/^cc\b/i.test(trimmed)) {
    return trimmed.replace(/\b(cc|by|nc|nd|sa)\b/gi, (part) => part.toLocaleUpperCase("en"));
  }
  if (trimmed !== normalized) return trimmed;

  let wordIndex = 0;
  return trimmed.replace(/\p{L}[\p{L}\p{M}\p{N}'’]*/gu, (word) => {
    const isFirstWord = wordIndex === 0;
    wordIndex += 1;
    if (!isFirstWord) return word.toLocaleLowerCase("es");
    return `${word[0].toLocaleUpperCase("es")}${word.slice(1)}`;
  });
}
