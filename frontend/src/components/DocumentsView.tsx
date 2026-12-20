"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { api } from "@/lib/api";
import { uploadAll } from "@/lib/fileDrop";
import { useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";
import { FileDropZone } from "./FileDropZone";
import { UrlImport } from "./UrlImport";

function size(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} Ko`
    : `${(bytes / 1024 / 1024).toFixed(1)} Mo`;
}

export function DocumentsView() {
  const {
    data: documents,
    error: loadError,
    reload,
  } = useResource(useCallback(() => api.listDocuments(), []));
  const [uploading, setUploading] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const upload = async (files: File[]) => {
    setError(null);
    const { errors } = await uploadAll(files, api.uploadDocument, setUploading);
    setUploading(null);
    if (errors.length) setError(errors.join("\n"));
    reload();
  };

  const remove = async (id: number, filename: string) => {
    if (!window.confirm(`Supprimer « ${filename} » ? Les cours déjà créés sont conservés.`)) return;
    try {
      await api.deleteDocument(id);
      reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    }
  };

  return (
    <>
      <header className="grid gap-2">
        <h1 className="text-3xl font-bold tracking-tight">Mes documents</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Importe tes cours (PDF, Word, texte ou Markdown) ou des pages web. Tu pourras ensuite créer un
          parcours à partir d&apos;eux, et le tuteur s&apos;appuiera dessus pour te répondre.
        </p>
      </header>

      <FileDropZone onFiles={upload} busy={uploading} />
      <section className="grid gap-2">
        <h2 className="font-medium">🌐 Ou une page web</h2>
        <p className="text-sm text-zinc-500">
          Colle l&apos;adresse d&apos;un article, d&apos;une page Wikipédia ou d&apos;un PDF en ligne : son
          texte est lu une fois et gardé comme document.
        </p>
        <UrlImport onImported={reload} disabled={uploading !== null} />
      </section>
      {error && <ErrorBox message={error} />}
      {loadError && <ErrorBox message={loadError} onRetry={reload} />}

      <ul className="grid gap-2" data-testid="documents">
        {documents?.length === 0 && <li className="text-zinc-500">Aucun document pour l&apos;instant.</li>}
        {documents?.map((d) => (
          <li
            key={d.id}
            className="flex items-center gap-3 rounded-lg border border-zinc-200 p-3 dark:border-zinc-800"
          >
            <span className="text-xl">
              {d.source_url ? "🌐" : d.kind === "pdf" ? "📕" : d.kind === "docx" ? "📘" : "📝"}
            </span>
            <span className="min-w-0 flex-1">
              <span className="block font-medium">{d.filename}</span>
              {d.source_url && (
                <a
                  href={d.source_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="block truncate text-sm text-indigo-600 hover:underline"
                >
                  {d.source_url}
                </a>
              )}
              <span className="text-sm text-zinc-500">
                {size(d.size)}
                {d.page_count ? ` · ${d.page_count} pages` : ""} · {d.chunk_count} passages
              </span>
            </span>
            <button
              type="button"
              onClick={() => remove(d.id, d.filename)}
              className="text-sm text-red-600 hover:underline"
            >
              Supprimer
            </button>
          </li>
        ))}
      </ul>
      {documents && documents.length > 0 && (
        <Link href="/" className={`${buttonClass} w-fit`}>
          Créer un cours avec ces documents →
        </Link>
      )}
    </>
  );
}
