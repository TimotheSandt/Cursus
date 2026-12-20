"use client";

import { useEffect, useState } from "react";
import type { ImageSpec } from "@/lib/blocks";

/** Adresse acceptée : miniature de Wikimedia Commons seulement (comme le serveur). */
export function commonsUrl(image: ImageSpec): string | null {
  return image.url && image.url.startsWith("https://upload.wikimedia.org/") ? image.url : null;
}

/** Vraie image avec son crédit (auteur, licence, page Commons) ; un clic l'agrandit. */
export function RealImage({ image, caption }: { image: ImageSpec; caption?: string }) {
  const [zoomed, setZoomed] = useState(false);
  const url = commonsUrl(image);

  useEffect(() => {
    if (!zoomed) return;
    const close = (e: KeyboardEvent) => e.key === "Escape" && setZoomed(false);
    window.addEventListener("keydown", close);
    return () => window.removeEventListener("keydown", close);
  }, [zoomed]);

  if (!url)
    return (
      <p className="rounded-lg border border-dashed border-zinc-400 p-4 text-sm text-zinc-500">
        Image introuvable : {image.alt}
      </p>
    );

  return (
    <figure className="grid gap-2">
      <button
        type="button"
        className="cursor-zoom-in overflow-hidden rounded-lg"
        onClick={() => setZoomed(true)}
        aria-label={`Agrandir l'image : ${image.alt}`}
      >
        {/* Image distante de Commons, affichée telle quelle (pas d'optimisation Next). */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={url}
          alt={image.alt}
          width={image.width ?? undefined}
          height={image.height ?? undefined}
          loading="lazy"
          referrerPolicy="no-referrer"
          className="mx-auto h-auto max-h-[70vh] w-auto max-w-full"
        />
      </button>
      <figcaption className="text-sm">
        {caption && <p>{caption}</p>}
        <p className="text-xs text-zinc-500">
          {image.author ?? "Auteur inconnu"} ·{" "}
          {image.license_url ? (
            <a href={image.license_url} target="_blank" rel="noreferrer" className="underline">
              {image.license ?? "Licence libre"}
            </a>
          ) : (
            (image.license ?? "Licence libre")
          )}
          {image.page_url && (
            <>
              {" · "}
              <a href={image.page_url} target="_blank" rel="noreferrer" className="underline">
                Wikimedia Commons
              </a>
            </>
          )}
        </p>
      </figcaption>
      {zoomed && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label={image.alt}
          className="fixed inset-0 z-50 flex cursor-zoom-out items-center justify-center bg-black/85 p-4"
          onClick={() => setZoomed(false)}
        >
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={url} alt={image.alt} referrerPolicy="no-referrer" className="max-h-full max-w-full" />
        </div>
      )}
    </figure>
  );
}
