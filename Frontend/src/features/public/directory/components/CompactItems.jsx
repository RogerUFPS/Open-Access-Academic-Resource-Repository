"use client";

import { useState } from "react";

const visibleLimit = 3;

export default function CompactItems({ items, label, renderItem, itemClassName = "", className = "" }) {
  const [expanded, setExpanded] = useState(false);
  if (!items?.length) return null;

  const visibleItems = expanded ? items : items.slice(0, visibleLimit);
  const remainingCount = Math.max(0, items.length - visibleLimit);

  return (
    <div className={`flex flex-wrap items-center gap-2 ${className}`}>
      {visibleItems.map((item, index) => (
        <span className="inline-flex max-w-full" key={item.id ?? item.name ?? item.value ?? index}>
          {renderItem ? renderItem(item, index) : (
            <span className={itemClassName}>{item.name}</span>
          )}
        </span>
      ))}
      {remainingCount > 0 && (
        <button
          aria-expanded={expanded}
          aria-label={expanded ? `Mostrar menos ${label}` : `Mostrar ${remainingCount} más en ${label}`}
          className="inline-flex min-h-9 items-center rounded-full border border-[#e2dcd7] px-3 text-sm font-semibold text-[#7f1218] transition hover:border-[#c9a45c] hover:bg-[#faf7f4] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#a3141c]"
          onClick={() => setExpanded((current) => !current)}
          type="button"
        >
          {expanded ? "Mostrar menos" : `+${remainingCount}`}
        </button>
      )}
    </div>
  );
}
