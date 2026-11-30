import { Search } from "lucide-react";

export default function SearchBar({ defaultValue, type }) {
  const placeholder = type === "journal" ? "Buscar por título o ISSN" : "Buscar por nombre";

  return (
    <label className="flex min-h-12 flex-1 items-center gap-3 rounded-md border border-[#e2dcd7] bg-white px-4 focus-within:border-[#a3141c] focus-within:ring-2 focus-within:ring-[#a3141c]/20">
      <Search aria-hidden="true" className="h-5 w-5 shrink-0 text-[#5c5252]" />
      <input
        aria-label={placeholder}
        className="w-full bg-transparent text-sm text-[#1f1a1a] outline-none placeholder:text-[#8a807b] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
        defaultValue={defaultValue}
        name="search"
        placeholder={placeholder}
        type="search"
      />
    </label>
  );
}