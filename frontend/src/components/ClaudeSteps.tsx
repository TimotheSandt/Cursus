import { CLAUDE_CONNECTORS_URL } from "@/lib/claudeApp";
import { CopyButton } from "./CopyButton";

/** Texte à copier, toujours visible en entier. */
export function CopyLine({ text, label }: { text: string; label: string }) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <code
        aria-label={label}
        className="min-w-0 flex-1 basis-48 rounded-lg bg-zinc-100 px-3 py-2 text-sm break-words select-all dark:bg-zinc-800"
      >
        {text}
      </code>
      <CopyButton text={text} />
    </div>
  );
}

/** Ajouter Cursus à son Claude (une seule fois par compte Claude). */
export function ConnectSteps({ url }: { url: string }) {
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-3 text-sm">
      <p>Copie cette adresse :</p>
      <CopyLine text={url} label="Adresse du connecteur Cursus" />
      <ol className="grid list-decimal gap-1.5 pl-5">
        <li>
          Ouvre{" "}
          <a
            href={CLAUDE_CONNECTORS_URL}
            target="_blank"
            rel="noreferrer"
            className="font-semibold text-indigo-600 hover:underline dark:text-indigo-300"
          >
            les connecteurs de Claude ↗
          </a>{" "}
          dans un navigateur, puis choisis d&apos;ajouter un connecteur personnalisé (« custom connector »).
        </li>
        <li>Colle l&apos;adresse, valide, puis clique sur « Connecter ».</li>
        <li>Tu reviens ici pour accepter. Ensuite, Cursus marche aussi dans l&apos;app du téléphone.</li>
      </ol>
      <details className="text-zinc-500">
        <summary className="cursor-pointer">Quel abonnement, et avec Claude Code ?</summary>
        <div className="mt-2 grid grid-cols-[minmax(0,1fr)] gap-2">
          <p>
            Tous les abonnements conviennent. Le compte gratuit n&apos;a droit qu&apos;à un connecteur
            personnalisé, et ses limites d&apos;usage sont vite atteintes en écrivant des leçons. Dans une
            équipe, c&apos;est le propriétaire qui ajoute le connecteur.
          </p>
          <p>Avec Claude Code :</p>
          <CopyLine text={`claude mcp add --transport http cursus ${url}`} label="Commande Claude Code" />
        </div>
      </details>
    </div>
  );
}
