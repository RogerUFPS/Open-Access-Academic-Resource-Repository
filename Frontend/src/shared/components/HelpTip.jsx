"use client";

import { useRef, useState } from "react";
import { Popover } from "radix-ui";

/**
 * Ayuda contextual: un signo de pregunta que al pasar el cursor o al hacer
 * clic muestra un texto breve. Se renderiza en un portal para no quedar
 * recortado dentro de tablas, modales o contenedores con scroll.
 */
export default function HelpTip({ text, side = "top", className = "", label = "Ayuda" }) {
  const [open, setOpen] = useState(false);
  const pinned = useRef(false);
  const closeTimer = useRef(null);
  // Abierto solo por hover: al cerrar no se devuelve el foco al botón,
  // para no sacar al usuario del campo en el que está escribiendo.
  const hoverOnly = useRef(false);

  if (!text) return null;

  const cancelClose = () => {
    if (closeTimer.current) clearTimeout(closeTimer.current);
    closeTimer.current = null;
  };
  const show = () => {
    cancelClose();
    if (!open) hoverOnly.current = true;
    setOpen(true);
  };
  const hide = () => {
    if (pinned.current) return;
    cancelClose();
    closeTimer.current = setTimeout(() => setOpen(false), 120);
  };

  return (
    <Popover.Root
      open={open}
      onOpenChange={(next) => {
        if (!next) pinned.current = false;
        setOpen(next);
      }}
    >
      <Popover.Trigger asChild>
        <button
          type="button"
          aria-label={label}
          onMouseEnter={show}
          onMouseLeave={hide}
          onClick={(event) => {
            event.preventDefault();
            event.stopPropagation();
            hoverOnly.current = false;
            pinned.current = !pinned.current || !open;
            setOpen(pinned.current);
          }}
          className={`inline-flex h-4 w-4 shrink-0 cursor-help items-center justify-center rounded-full border border-gray-300 bg-white align-middle text-[10px] font-bold leading-none normal-case tracking-normal text-gray-500 transition-all duration-150 hover:scale-125 hover:border-[#C8102E] hover:text-[#C8102E] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#C8102E] data-[state=open]:scale-125 data-[state=open]:border-[#C8102E] data-[state=open]:bg-[#C8102E] data-[state=open]:text-white ${className}`}
        >
          ?
        </button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          side={side}
          sideOffset={6}
          collisionPadding={12}
          onMouseEnter={cancelClose}
          onMouseLeave={hide}
          onOpenAutoFocus={(event) => event.preventDefault()}
          onCloseAutoFocus={(event) => {
            if (hoverOnly.current) event.preventDefault();
          }}
          onClick={(event) => event.stopPropagation()}
          className="z-[1000] max-w-64 rounded-lg bg-gray-900 px-3 py-2 text-left text-[11px] font-normal normal-case leading-snug tracking-normal text-white shadow-lg animate-in fade-in zoom-in-90 duration-150"
        >
          {text}
          <Popover.Arrow className="fill-gray-900" />
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  );
}

/** Coloca un HelpTip junto a una etiqueta existente sin alterar su semántica. */
export function WithHelp({ help, children, className = "" }) {
  return (
    <div className={`flex items-center gap-1.5 ${className}`}>
      {children}
      <HelpTip text={help} />
    </div>
  );
}
