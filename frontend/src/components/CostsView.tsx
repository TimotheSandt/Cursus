"use client";

import Link from "next/link";
import { useCallback, useState, type FormEvent } from "react";
import { api, type CostSummary, type CostTotals, LEVEL_LABELS } from "@/lib/api";
import {
  EMPTY_TOTALS,
  fillDays,
  formatCo2,
  formatEnergy,
  formatTokens,
  formatUsd,
  KIND_LABELS,
  spent,
  totalsLine,
} from "@/lib/costs";
import { useResource } from "@/lib/useResource";
import { buttonClass } from "./blocks/Feedback";
import { ErrorBox } from "./ErrorBox";

const PERIODS: { days: number | null; label: string }[] = [
  { days: 7, label: "7 jours" },
  { days: 30, label: "30 jours" },
  { days: null, label: "Tout" },
];
const card = "rounded-xl border border-zinc-200 p-4 dark:border-zinc-800";
const input =
  "min-w-0 rounded-lg border border-zinc-300 px-3 py-1.5 text-sm dark:border-zinc-700 dark:bg-zinc-900";

/** Page Coûts : dépenses d'IA par fournisseur, modèle, cours, niveau et usage. */
export function CostsView() {
  const [days, setDays] = useState<number | null>(30);
  const { data, error, reload } = useResource(useCallback(() => api.costs(days ?? undefined), [days]));

  return (
    <>
      <header className="grid gap-2">
        <h1 className="text-3xl font-bold tracking-tight">Coûts des IA</h1>
        <p className="text-zinc-600 dark:text-zinc-400">
          Ce que tes générations ont consommé, en jetons et en dollars (la monnaie des fournisseurs), avec une
          estimation de leur impact carbone.
        </p>
        <div className="flex gap-2 text-sm" role="group" aria-label="Période">
          {PERIODS.map((p) => (
            <button
              key={p.label}
              type="button"
              aria-pressed={days === p.days}
              onClick={() => setDays(p.days)}
              className={`rounded-full border px-3 py-1 ${
                days === p.days
                  ? "border-indigo-600 bg-indigo-600 text-white"
                  : "border-zinc-300 hover:border-indigo-400 dark:border-zinc-700"
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>
      </header>
      {error && <ErrorBox message={error} onRetry={reload} />}
      {!data && !error && <p className="text-zinc-500">Chargement…</p>}
      {data && <Summary data={data} />}
      {data && data.shared.length > 0 && <SharedCosts data={data} />}
      {data && <Carbon data={data} />}
      <Prices onChange={reload} />
    </>
  );
}

function Summary({ data }: { data: CostSummary }) {
  const t = data.total;
  if (t.calls === 0)
    return (
      <p className="text-zinc-500">
        Aucun appel d&apos;IA {data.days ? `ces ${data.days} derniers jours` : "pour l'instant"}. Les coûts
        apparaissent ici dès la prochaine génération.
      </p>
    );
  return (
    <>
      <section
        className={`grid grid-cols-2 gap-3 sm:grid-cols-3 ${t.offered_usd > 0 ? "" : "lg:grid-cols-5"}`}
        aria-label="Total"
      >
        <Tile label="Dépensé (clés API)" value={formatUsd(t.cost_usd)} />
        <Tile
          label="Inclus dans l'abonnement"
          value={formatUsd(t.included_usd)}
          hint="équivalent au tarif de l'API"
        />
        {t.offered_usd > 0 && (
          <Tile
            label="Offert par un ami"
            value={formatUsd(t.offered_usd)}
            hint="avec une IA partagée avec toi"
          />
        )}
        <Tile label="Appels" value={String(t.calls)} />
        <Tile
          label="Jetons"
          value={formatTokens(t.input_tokens + t.output_tokens)}
          hint={`${formatTokens(t.input_tokens)} lus, ${formatTokens(t.output_tokens)} écrits`}
        />
        <Tile
          label="Impact carbone (estimation)"
          value={`≈ ${formatCo2(t.co2_g)}`}
          hint={`≈ ${formatEnergy(t.energy_wh)} d'électricité`}
        />
      </section>
      {data.unpriced_models.length > 0 && (
        <p className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-sm dark:border-amber-800 dark:bg-amber-950">
          ⚠️ {t.unpriced_calls} appel{t.unpriced_calls > 1 ? "s" : ""} sans prix : pas de tarif connu pour{" "}
          {data.unpriced_models.join(", ")}.{" "}
          <a href="#tarifs" className="text-indigo-600 hover:underline">
            Indiquer un tarif
          </a>{" "}
          (le total se met à jour, historique compris).
        </p>
      )}
      <Daily data={data} />

      <section className="sheet">
        <h2 className="sheet-title">Par fournisseur et modèle</h2>
        {data.providers.map((p) => (
          <div key={p.connection_id ?? `${p.kind}/${p.connection}`} className={card}>
            <p className="font-medium">
              {p.connection || KIND_LABELS[p.kind] || p.kind}
              <span className="text-sm font-normal text-zinc-500">
                {" "}
                · {KIND_LABELS[p.kind] ?? p.kind}
                {p.subscription && " (déjà payé : coût indicatif)"}
              </span>
            </p>
            <p className="text-sm text-zinc-600 dark:text-zinc-400">{totalsLine(p.totals)}</p>
            <TotalsTable rows={p.models.map((m) => ({ key: m.model, label: m.model, totals: m.totals }))} />
          </div>
        ))}
      </section>

      <section className="sheet">
        <h2 className="sheet-title">Par cours et par niveau</h2>
        {data.courses.length === 0 && <p className="text-zinc-500">Aucun cours généré sur cette période.</p>}
        {data.courses.map((c) => (
          <details key={c.course_id} className={card}>
            <summary className="cursor-pointer">
              <span className="font-medium">{c.title}</span>
              {!c.exists && <span className="text-sm text-zinc-500"> (supprimé)</span>}
              <span className="ml-2 text-sm text-zinc-600 dark:text-zinc-400">
                {formatUsd(spent(c.totals))}
              </span>
            </summary>
            <div className="mt-2 grid gap-3 text-sm">
              <p className="text-zinc-600 dark:text-zinc-400">{totalsLine(c.totals)}</p>
              {c.exists && (
                <Link href={`/courses/${c.course_id}`} className="w-fit text-indigo-600 hover:underline">
                  Ouvrir le cours →
                </Link>
              )}
              <TotalsTable
                caption="Par niveau"
                rows={c.levels.map((lv) => ({
                  key: String(lv.level_id),
                  label: lv.level ? `${lv.title} (${LEVEL_LABELS[lv.level]})` : lv.title,
                  totals: lv.totals,
                }))}
              />
              <TotalsTable
                caption="Par usage"
                rows={c.purposes.map((p) => ({ key: p.purpose, label: p.label, totals: p.totals }))}
              />
            </div>
          </details>
        ))}
        {data.outside_courses.calls > 0 && (
          <p className="text-sm text-zinc-600 dark:text-zinc-400">
            Hors cours (cadrage avant création, assistant, tuteur sans cours…) :{" "}
            {totalsLine(data.outside_courses)}
          </p>
        )}
      </section>

      <section className="sheet">
        <h2 className="sheet-title">Par usage</h2>
        <TotalsTable
          rows={data.purposes.map((p) => ({ key: p.purpose, label: p.label, totals: p.totals }))}
        />
      </section>
    </>
  );
}

/** Dépenses des autres avec les connexions du compte : les montants, pas ce qu'ils ont demandé. */
function SharedCosts({ data }: { data: CostSummary }) {
  return (
    <section className="sheet" id="partages">
      <h2 className="sheet-title">Dépensé par d&apos;autres avec tes clés</h2>
      <p className="text-sm text-zinc-500">
        En plus de ton total ci-dessus. Pour changer une limite ou arrêter :{" "}
        <Link href="/settings#partage" className="text-indigo-600 hover:underline">
          Partager une IA
        </Link>
        .
      </p>
      <ul className="grid gap-2 text-sm">
        {data.shared.map((s) => (
          <li key={`${s.username}/${s.connection}`} className="flex flex-wrap justify-between gap-2">
            <span>
              <strong>{s.username}</strong> avec {s.connection}
            </span>
            <span className="tabular-nums">
              {formatUsd(s.cost_usd)} · {s.calls} appel{s.calls > 1 ? "s" : ""}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Méthode de l'estimation carbone : hypothèses et sources, pour juger le chiffre. */
function Carbon({ data }: { data: CostSummary }) {
  const c = data.carbon;
  const fr = (n: number) => n.toLocaleString("fr-FR");
  return (
    <section id="carbone" className="sheet text-sm">
      <h2 className="sheet-title">Impact carbone : comment c&apos;est estimé</h2>
      <p className="text-zinc-600 dark:text-zinc-400">
        Les fournisseurs ne publient pas la consommation de chaque appel : ce chiffre est un{" "}
        <strong>ordre de grandeur</strong> (souvent 2 à 3 fois plus ou moins), pas une mesure. Il sert à
        comparer les modèles et les cours entre eux.
      </p>
      <ul className="list-disc pl-5 text-zinc-600 dark:text-zinc-400">
        <li>
          Énergie par millier de jetons écrits, centre de données compris, selon la taille du modèle devinée
          d&apos;après son nom : petit {fr(c.wh_per_ktok.small)} Wh, moyen {fr(c.wh_per_ktok.medium)} Wh,
          grand {fr(c.wh_per_ktok.large)} Wh. Un jeton lu compte pour {fr(c.input_share * 100)} % d&apos;un
          jeton écrit.
        </li>
        <li>
          Électricité à {fr(c.grid_g_per_kwh)} g CO₂e par kWh (moyenne mondiale 2025). Les grands fournisseurs
          annoncent souvent moins : l&apos;estimation est plutôt haute pour eux.
        </li>
        <li>Un modèle local (Ollama) est compté de la même façon : ton ordinateur consomme aussi.</li>
      </ul>
      <p className="text-xs text-zinc-500">
        Sources (méthode du {c.method_date}) :{" "}
        {c.sources.map((s, i) => (
          <span key={s.url}>
            {i > 0 && " · "}
            <a href={s.url} target="_blank" rel="noreferrer" className="text-indigo-600 hover:underline">
              {s.title}
            </a>
          </span>
        ))}
      </p>
    </section>
  );
}

function Tile({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className={card}>
      <p className="text-xs text-zinc-500">{label}</p>
      <p className="text-2xl font-semibold tabular-nums">{value}</p>
      {hint && <p className="text-xs text-zinc-500">{hint}</p>}
    </div>
  );
}

function TotalsTable({
  rows,
  caption,
}: {
  rows: { key: string; label: string; totals: CostTotals }[];
  caption?: string;
}) {
  return (
    <table className="w-full text-left text-sm">
      {caption && <caption className="mb-1 text-left text-xs text-zinc-500">{caption}</caption>}
      <thead>
        <tr className="text-xs text-zinc-500">
          <th className="font-normal" />
          <th className="font-normal">Coût</th>
          <th className="font-normal">Appels</th>
          <th className="font-normal">Jetons lus</th>
          <th className="font-normal">Jetons écrits</th>
          <th className="font-normal">CO₂e (estim.)</th>
        </tr>
      </thead>
      <tbody className="tabular-nums">
        {rows.map((r) => (
          <tr key={r.key} className="border-t border-zinc-100 dark:border-zinc-900">
            <td className="py-1 pr-2">{r.label}</td>
            <td>
              {formatUsd(spent(r.totals))}
              {r.totals.included_usd > 0 && <span className="text-xs text-zinc-500"> (abonnement)</span>}
              {r.totals.offered_usd > 0 && <span className="text-xs text-zinc-500"> (offert)</span>}
              {r.totals.unpriced_calls > 0 && <span className="text-xs text-amber-700"> + ?</span>}
            </td>
            <td>{r.totals.calls}</td>
            <td>{formatTokens(r.totals.input_tokens)}</td>
            <td>{formatTokens(r.totals.output_tokens)}</td>
            <td>{formatCo2(r.totals.co2_g)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

/** Dépense par jour (30 derniers jours au plus) : barres, détail au survol. */
function Daily({ data }: { data: CostSummary }) {
  const days = fillDays(data.daily, Math.min(data.days ?? 30, 30), data.today, EMPTY_TOTALS);
  const max = Math.max(...days.map((d) => spent(d.totals)), 0);
  if (max === 0) return null;
  return (
    <section className="sheet">
      <h2 className="sheet-title">Par jour</h2>
      <div
        className="flex h-32 items-end gap-0.5 border-b border-zinc-300 dark:border-zinc-700"
        role="img"
        aria-label={`Dépense par jour, maximum ${formatUsd(max)}`}
      >
        {days.map((d) => {
          const value = spent(d.totals);
          return (
            <div
              key={d.day}
              className="group flex h-full flex-1 items-end"
              title={`${d.day} : ${formatUsd(value)} · ${d.totals.calls} appel${d.totals.calls > 1 ? "s" : ""}`}
            >
              <div
                className="w-full rounded-t bg-indigo-600 group-hover:bg-indigo-400"
                style={{ height: value > 0 ? `max(2px, ${(value / max) * 100}%)` : 0 }}
              />
            </div>
          );
        })}
      </div>
      <p className="flex justify-between text-xs text-zinc-500">
        <span>{days[0].day}</span>
        <span>max {formatUsd(max)} / jour</span>
        <span>{days[days.length - 1].day}</span>
      </p>
    </section>
  );
}

/** Tarifs saisis par le compte (prioritaires) et tarifs connus, relevés automatiquement. */
function Prices({ onChange }: { onChange: () => void }) {
  const { data, error, reload, setData } = useResource(useCallback(() => api.prices(), []));
  const [model, setModel] = useState("");
  const [inPrice, setInPrice] = useState("");
  const [outPrice, setOutPrice] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

  const act = async (action: () => Promise<Awaited<ReturnType<typeof api.prices>>>) => {
    setActionError(null);
    try {
      setData(await action());
      onChange();
      return true;
    } catch (e) {
      setActionError(e instanceof Error ? e.message : String(e));
      return false;
    }
  };

  const save = async (e: FormEvent) => {
    e.preventDefault();
    const input_per_mtok = Number(inPrice.replace(",", "."));
    const output_per_mtok = Number(outPrice.replace(",", "."));
    if (!model.trim() || Number.isNaN(input_per_mtok) || Number.isNaN(output_per_mtok)) {
      setActionError("Indique le modèle et ses deux prix (nombres).");
      return;
    }
    if (await act(() => api.savePrice({ model: model.trim(), input_per_mtok, output_per_mtok }))) {
      setModel("");
      setInPrice("");
      setOutPrice("");
    }
  };

  return (
    <section id="tarifs" className="sheet">
      <h2 className="sheet-title">Tarifs</h2>
      <p className="text-sm text-zinc-600 dark:text-zinc-400">
        En dollars par million de jetons. Les tarifs de Claude, Gemini, OpenAI et Mistral se mettent à jour
        tout seuls. Le tarif que tu saisis ici passe avant : utile pour un modèle inconnu (service compatible
        OpenAI…) ou sorti à l&apos;instant.
      </p>
      {(error || actionError) && <ErrorBox message={(actionError ?? error) as string} onRetry={reload} />}
      {data && data.custom.length > 0 && (
        <ul className="grid gap-1 text-sm">
          {data.custom.map((p) => (
            <li key={p.model} className="flex items-center gap-3">
              <span className="font-mono">{p.model}</span>
              <span className="text-zinc-600 dark:text-zinc-400">
                {p.input_per_mtok} $ lus · {p.output_per_mtok} $ écrits
              </span>
              <button
                type="button"
                className="text-red-600 hover:underline"
                onClick={() => act(() => api.deletePrice(p.model))}
              >
                Retirer
              </button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={save} className="flex flex-wrap items-end gap-2">
        <input
          aria-label="Modèle"
          placeholder="Modèle (ex. llama-4-70b)"
          value={model}
          onChange={(e) => setModel(e.target.value)}
          className={input}
        />
        <input
          aria-label="Prix des jetons lus"
          placeholder="$ / M lus"
          inputMode="decimal"
          value={inPrice}
          onChange={(e) => setInPrice(e.target.value)}
          className={`${input} w-28`}
        />
        <input
          aria-label="Prix des jetons écrits"
          placeholder="$ / M écrits"
          inputMode="decimal"
          value={outPrice}
          onChange={(e) => setOutPrice(e.target.value)}
          className={`${input} w-28`}
        />
        <button type="submit" className={buttonClass}>
          Enregistrer
        </button>
      </form>
      {data && (
        <details className="text-sm">
          <summary className="cursor-pointer text-zinc-600 dark:text-zinc-400">
            {data.automatic ? "Tarifs connus, mis à jour le" : "Tarifs livrés avec Cursus, relevés le"}{" "}
            {data.prices_date}
          </summary>
          <table className="mt-2 w-full text-left tabular-nums">
            <thead>
              <tr className="text-xs text-zinc-500">
                <th className="font-normal">Modèle</th>
                <th className="font-normal">$ / M lus</th>
                <th className="font-normal">$ / M écrits</th>
              </tr>
            </thead>
            <tbody>
              {data.builtin.map((p) => (
                <tr key={p.model}>
                  <td className="font-mono">{p.model}</td>
                  <td>{p.input_per_mtok}</td>
                  <td>{p.output_per_mtok}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </section>
  );
}
