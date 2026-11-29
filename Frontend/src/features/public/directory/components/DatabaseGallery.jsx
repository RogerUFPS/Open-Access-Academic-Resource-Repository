"use client";

import { useEffect, useRef, useState } from "react";
import DatabaseCard from "@/features/public/directory/components/DatabaseCard";

export default function DatabaseGallery({ resources }) {
  const [openId, setOpenId] = useState(null);
  const cardRefs = useRef(new Map());
  const buttonRefs = useRef(new Map());

  useEffect(() => {
    if (openId === null) return undefined;

    const handleKeyDown = (event) => {
      if (event.key !== "Escape") return;
      const closedId = openId;
      setOpenId(null);
      buttonRefs.current.get(closedId)?.focus();
    };

    const handlePointerDown = (event) => {
      const openCard = cardRefs.current.get(openId);
      if (openCard && !openCard.contains(event.target)) {
        setOpenId(null);
      }
    };

    document.addEventListener("keydown", handleKeyDown);
    document.addEventListener("pointerdown", handlePointerDown);

    return () => {
      document.removeEventListener("keydown", handleKeyDown);
      document.removeEventListener("pointerdown", handlePointerDown);
    };
  }, [openId]);

  return (
    <ul className="mt-5 grid grid-cols-1 gap-5 sm:grid-cols-2 lg:grid-cols-3">
      {resources.map((resource) => {
        const isOpen = openId === resource.id;

        return (
          <li className={isOpen ? "relative z-30" : "relative z-0"} key={`database-${resource.id}`}>
            <DatabaseCard
              isOpen={isOpen}
              onToggle={() => setOpenId((current) => (current === resource.id ? null : resource.id))}
              registerButtonRef={(node) => {
                if (node) buttonRefs.current.set(resource.id, node);
                else buttonRefs.current.delete(resource.id);
              }}
              registerCardRef={(node) => {
                if (node) cardRefs.current.set(resource.id, node);
                else cardRefs.current.delete(resource.id);
              }}
              resource={resource}
            />
          </li>
        );
      })}
    </ul>
  );
}
