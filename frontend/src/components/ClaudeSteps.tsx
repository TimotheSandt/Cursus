import type { ReactNode } from "react";
import { AI_APPS, type AIAppId, CLAUDE_CONNECTORS_URL } from "@/lib/claudeApp";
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

/** Choix de l'app, puis comment y ajouter Cursus (une seule fois par app). */
export function ConnectSteps({
  url,
  app,
  onChoose,
}: {
  url: string;
  app: AIAppId;
  onChoose: (app: AIAppId) => void;
}) {
  const Steps = STEPS[app];
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-4 text-sm">
      <div role="group" aria-label="Ton app" className="flex flex-wrap gap-2">
        {AI_APPS.map(({ id, name }) => (
          <button
            key={id}
            type="button"
            aria-pressed={app === id}
            onClick={() => onChoose(id)}
            className={`rounded-full border px-3 py-1.5 font-semibold ${
              app === id
                ? "border-indigo-600 bg-indigo-600 text-white"
                : "border-zinc-300 hover:border-indigo-400 dark:border-zinc-700"
            }`}
          >
            {name}
          </button>
        ))}
      </div>
      <div className="grid grid-cols-[minmax(0,1fr)] gap-3">
        <Steps url={url} />
      </div>
    </div>
  );
}

const STEPS: Record<AIAppId, (props: { url: string }) => ReactNode> = {
  claude: ClaudeSteps,
  codex: CodexSteps,
  gemini: GeminiSteps,
  mistral: MistralSteps,
  autre: OtherSteps,
};

function Address({ url }: { url: string }) {
  return (
    <>
      <p>Copie cette adresse :</p>
      <CopyLine text={url} label="Adresse du connecteur Cursus" />
    </>
  );
}

function List({ children }: { children: ReactNode }) {
  return <ol className="grid list-decimal gap-1.5 pl-5">{children}</ol>;
}

function More({ title, children }: { title: string; children: ReactNode }) {
  return (
    <details className="text-zinc-500">
      <summary className="cursor-pointer">{title}</summary>
      <div className="mt-2 grid grid-cols-[minmax(0,1fr)] gap-2">{children}</div>
    </details>
  );
}

function ClaudeSteps({ url }: { url: string }) {
  return (
    <>
      <Address url={url} />
      <List>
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
      </List>
      <More title="Quel abonnement, et avec Claude Code ?">
        <p>
          Tous les abonnements conviennent. Le compte gratuit n&apos;a droit qu&apos;à un connecteur
          personnalisé, et ses limites d&apos;usage sont vite atteintes en écrivant des leçons. Dans une
          équipe, c&apos;est le propriétaire qui ajoute le connecteur.
        </p>
        <p>Avec Claude Code :</p>
        <CopyLine text={`claude mcp add --transport http cursus ${url}`} label="Commande Claude Code" />
        <p>Puis tape « /mcp » dans Claude Code et choisis Cursus pour te connecter.</p>
      </More>
    </>
  );
}

function CodexSteps({ url }: { url: string }) {
  return (
    <>
      <p>Dans un terminal, avec Codex installé :</p>
      <CopyLine text={`codex mcp add cursus --url ${url}`} label="Commande Codex" />
      <p>Codex ouvre cette page dans ton navigateur : accepte, c&apos;est fini.</p>
      <More title="Avec l'app de bureau ou l'extension">
        <List>
          <li>Dans les réglages, ouvre « MCP servers », puis « Add server ».</li>
          <li>Choisis « Streamable HTTP » et colle l&apos;adresse :</li>
        </List>
        <CopyLine text={url} label="Adresse du connecteur Cursus" />
        <p>Enregistre, redémarre l&apos;app, puis clique sur « Authenticate » et accepte ici.</p>
      </More>
      <More title="Quel abonnement, et avec ChatGPT ?">
        <p>
          Codex est compris dans ChatGPT à partir de Plus. Les offres Free et Go n&apos;y ont qu&apos;un accès
          réduit, dans l&apos;app de bureau.
        </p>
        <p>
          ChatGPT lui-même (site et téléphone) ne peut pas encore écrire tes cours avec un abonnement
          personnel : OpenAI le réserve aux offres Business, Enterprise et Edu, sur le site. Passe par Codex,
          c&apos;est le même abonnement.
        </p>
      </More>
    </>
  );
}

function GeminiSteps({ url }: { url: string }) {
  return (
    <>
      <p>
        Avec Antigravity, l&apos;app de Google pour ton compte Gemini (gratuit ou AI Pro). Copie cette adresse
        :
      </p>
      <CopyLine text={url} label="Adresse du connecteur Cursus" />
      <List>
        <li>Dans « MCP Servers », clique sur « + », puis « Custom ».</li>
        <li>Colle l&apos;adresse dans « Server URL », continue, puis « Add ».</li>
        <li>Clique sur « Authenticate », accepte ici, puis colle dans Antigravity le code affiché.</li>
      </List>
      <More title="Avec Gemini CLI">
        <CopyLine
          text={`gemini mcp add --scope user --transport http cursus ${url}`}
          label="Commande Gemini CLI"
        />
        <p>Puis tape « /mcp auth cursus » dans Gemini CLI et accepte ici.</p>
        <p>
          Il faut une clé API Gemini ou un compte d&apos;entreprise : Google a fermé Gemini CLI aux comptes
          personnels en juin 2026.
        </p>
      </More>
      <More title="Avec l'app Gemini (site et téléphone)">
        <p>
          Google n&apos;ouvre les connecteurs personnalisés qu&apos;aux États-Unis, en anglais, à partir de 18
          ans. Si tu y as droit : sur gemini.google.com, Settings, « Connected Apps », « Add a custom app »,
          puis colle l&apos;adresse.
        </p>
      </More>
    </>
  );
}

function MistralSteps({ url }: { url: string }) {
  return (
    <>
      <Address url={url} />
      <List>
        <li>Dans Mistral (Le Chat, devenu Vibe), sur le web, ouvre « Connectors ».</li>
        <li>« Add Connector », puis l&apos;onglet « Custom MCP Connector ».</li>
        <li>Nomme-le « cursus », colle l&apos;adresse, clique sur « Connect » et accepte ici.</li>
      </List>
      <p className="text-zinc-500">
        Tous les abonnements conviennent, gratuit compris. Dans une équipe, c&apos;est l&apos;administrateur
        qui l&apos;ajoute.
      </p>
    </>
  );
}

function OtherSteps({ url }: { url: string }) {
  return (
    <>
      <p>
        Cursor, VS Code ou une autre : il faut une app qui gère les serveurs MCP à distance. Copie cette
        adresse :
      </p>
      <CopyLine text={url} label="Adresse du connecteur Cursus" />
      <List>
        <li>Dans ses réglages, cherche « MCP » ou « connecteurs », et ajoute un serveur.</li>
        <li>Type « HTTP » (ou « Streamable HTTP »), nom « cursus », puis colle l&apos;adresse.</li>
        <li>Connexion « OAuth », sans clé ni identifiant à saisir. L&apos;app ouvre cette page : accepte.</li>
      </List>
      <p className="text-zinc-500">
        Si elle demande une clé ou n&apos;accepte que des programmes locaux, elle ne peut pas se connecter à
        Cursus.
      </p>
    </>
  );
}
