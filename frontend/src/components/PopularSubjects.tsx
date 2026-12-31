import { type CultureSubject, type Popular, subjectNote, THEME_INFO } from "@/lib/culture";

/**
 * Sujets précis mis en avant (CUL-16) : joués par plusieurs comptes aujourd'hui, puis ces 30
 * derniers jours, complétés par des idées quand il y a peu de parties.
 */
export function PopularSubjects({
  popular,
  disabled,
  onPlay,
}: {
  popular: Popular;
  disabled: boolean;
  onPlay: (subject: string) => void;
}) {
  const groups = [
    { title: "Aujourd'hui", subjects: popular.today },
    { title: "Ces 30 derniers jours", subjects: popular.month },
    { title: "À essayer aujourd'hui", subjects: popular.ideas },
  ].filter((g) => g.subjects.length > 0);
  if (groups.length === 0) return null;
  const quiet = popular.today.length + popular.month.length === 0;

  return (
    <section className="card grid gap-4" aria-labelledby="populaires">
      <div className="grid gap-1">
        <h2 id="populaires" className="text-2xl font-bold">
          🔥 Sujets populaires
        </h2>
        {quiet && (
          <p className="text-sm text-zinc-500">
            Un sujet devient populaire quand plusieurs joueurs l&apos;ont fini. En attendant, voici des idées.
          </p>
        )}
      </div>
      {groups.map((g) => (
        <div key={g.title} className="grid gap-2">
          <h3 className="eyebrow [font-family:inherit]">{g.title}</h3>
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {g.subjects.map((s) => (
              <li key={s.subject}>
                <SubjectButton subject={s} disabled={disabled} onPlay={() => onPlay(s.subject)} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </section>
  );
}

function SubjectButton({
  subject: s,
  disabled,
  onPlay,
}: {
  subject: CultureSubject;
  disabled: boolean;
  onPlay: () => void;
}) {
  return (
    <button
      type="button"
      className="flex h-full w-full items-center gap-3 rounded-xl border-[1.5px] border-[var(--line)] px-3 py-2 text-left hover:bg-[var(--soft)] disabled:opacity-50"
      disabled={disabled}
      onClick={onPlay}
    >
      <span aria-hidden className="text-2xl">
        {THEME_INFO[s.theme]?.icon ?? "❓"}
      </span>
      <span className="grid min-w-0">
        <span className="font-semibold break-words">{s.subject}</span>
        <span className="text-sm text-zinc-500">{subjectNote(s)}</span>
      </span>
    </button>
  );
}
