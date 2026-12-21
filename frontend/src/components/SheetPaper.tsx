import katex from "katex";
import { forwardRef, type ReactNode } from "react";
import type { CoachImportance, SheetDoc } from "@/lib/api";
import { IMPORTANCES } from "@/lib/coach";
import { inlineParts, PAGE_WIDTH } from "@/lib/sheet";

/** Une ligne de la fiche : texte, **gras** et formules $...$. */
function Inline({ text }: { text: string }) {
  return (
    <>
      {inlineParts(text).map((p, i) =>
        p.kind === "math" ? (
          <span
            key={i}
            dangerouslySetInnerHTML={{ __html: katex.renderToString(p.value, { throwOnError: false }) }}
          />
        ) : p.kind === "bold" ? (
          <strong key={i} className="font-bold text-[#1e3a5f]">
            {p.value}
          </strong>
        ) : (
          <span key={i}>{p.value}</span>
        ),
      )}
    </>
  );
}

const IMPORTANCE_STYLE: Record<CoachImportance, string> = {
  essentiel: "bg-[#b5532a] text-white",
  important: "bg-[#1e3a5f] text-white",
  moyen: "bg-[#dbe4ee] text-[#1e3a5f]",
  secondaire: "bg-[#ececec] text-[#52525b]",
};

/** Case d'un coin, comme sur une fiche faite à la main. */
function Corner({ title, tone, items }: { title: string; tone: "green" | "red"; items: string[] }) {
  const style =
    tone === "green"
      ? "border-[#2f7a55] bg-[#eef7f1] [--accent:#2f7a55]"
      : "border-[#b5532a] bg-[#fdf1ea] [--accent:#b5532a]";
  return (
    <div className={`rounded-md border-2 px-3 py-2 ${style}`}>
      <p className="font-hand text-[22px] leading-none text-[var(--accent)]">{title}</p>
      <ul className="mt-1.5 grid gap-1 text-[11px] leading-snug">
        {items.map((item, i) => (
          <li key={i} className="flex gap-1.5">
            <span className="text-[var(--accent)]">•</span>
            <span>
              <Inline text={item} />
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function Box({ title, className, children }: { title: string; className: string; children: ReactNode }) {
  return (
    <div className={`rounded-md border-2 px-3.5 py-2.5 ${className}`}>
      <p className="font-hand text-[21px] leading-none">{title}</p>
      <div className="mt-1.5">{children}</div>
    </div>
  );
}

/**
 * La fiche de révision dessinée comme une feuille A4 (toujours en clair, pour le PDF) : coins
 * en haut à gauche et à droite, parties numérotées, formules encadrées, cases de fin. Chaque
 * case porte `data-unit` : le découpage en pages ne la coupe pas.
 */
export const SheetPaper = forwardRef<HTMLDivElement, { doc: SheetDoc; course: string; date: string }>(
  function SheetPaper({ doc, course, date }, ref) {
    return (
      <div
        ref={ref}
        style={{ width: PAGE_WIDTH }}
        className="grid gap-4 bg-white px-12 font-sans text-[12px] leading-normal text-[#27272a]"
      >
        <header data-unit className="grid grid-cols-[176px_1fr_176px] items-start gap-4">
          <Corner title="L'essentiel" tone="green" items={doc.corner_left.items} />
          <div className="grid justify-items-center gap-1 pt-1 text-center">
            <p className="text-[10px] font-semibold tracking-[0.18em] text-[#b5532a] uppercase">
              Fiche de révision
            </p>
            <h1 className="font-display text-[27px] leading-tight font-bold text-[#1e3a5f]">{doc.title}</h1>
            {doc.subtitle && <p className="text-[12px] text-[#52525b]">{doc.subtitle}</p>}
            <p className="text-[10px] text-[#a1a1aa]">
              {course} · {date}
            </p>
            <span className="mt-1 h-[3px] w-24 rounded bg-[#b5532a]" />
          </div>
          <Corner title="⚠ Pièges" tone="red" items={doc.corner_right.items} />
        </header>

        {doc.sections.map((s, n) => (
          <section key={n} data-unit className="grid gap-1.5 border-t border-[#e4e4e7] pt-3">
            <div className="flex items-center gap-2.5">
              <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-[#1e3a5f] text-[12px] font-bold text-white">
                {n + 1}
              </span>
              <h2 className="font-display flex-1 text-[17px] font-bold text-[#1e3a5f]">{s.title}</h2>
              <span
                className={`rounded-full px-2 py-0.5 text-[9px] font-semibold tracking-wider uppercase ${IMPORTANCE_STYLE[s.importance]}`}
              >
                {IMPORTANCES[s.importance].label}
              </span>
            </div>
            <div className={`grid gap-3 pl-[34px] ${s.formulas.length ? "grid-cols-[1fr_auto]" : ""}`}>
              <ul className="grid content-start gap-1">
                {s.points.map((p, i) => (
                  <li key={i} className="flex gap-2">
                    <span className="text-[#b5532a]">▸</span>
                    <span>
                      <Inline text={p} />
                    </span>
                  </li>
                ))}
              </ul>
              {s.formulas.length > 0 && (
                <div className="grid content-start gap-1.5">
                  {s.formulas.map((f, i) => (
                    <div
                      key={i}
                      className="rounded border-2 border-[#1e3a5f] bg-[#f3f6fa] px-3 py-1.5 text-center text-[13px]"
                      dangerouslySetInnerHTML={{ __html: katex.renderToString(f, { throwOnError: false }) }}
                    />
                  ))}
                </div>
              )}
            </div>
            {s.example && (
              <p className="ml-[34px] border-l-[3px] border-[#d9a441] bg-[#fbf7ec] px-2.5 py-1 text-[11px]">
                <span className="mr-1.5 font-semibold tracking-wider text-[#a26f12] uppercase">Exemple</span>
                <Inline text={s.example} />
              </p>
            )}
          </section>
        ))}

        {(doc.by_heart.length > 0 || doc.self_check.length > 0) && (
          <footer data-unit className="grid grid-cols-2 gap-4 border-t border-[#e4e4e7] pt-3">
            {doc.by_heart.length > 0 && (
              <Box
                title="À savoir par cœur"
                className="border-dashed border-[#a26f12] bg-[#fff8db] text-[#3f3f46]"
              >
                <ul className="grid gap-1 text-[11px]">
                  {doc.by_heart.map((b, i) => (
                    <li key={i} className="flex gap-1.5">
                      <span className="text-[#a26f12]">★</span>
                      <span>
                        <Inline text={b} />
                      </span>
                    </li>
                  ))}
                </ul>
              </Box>
            )}
            {doc.self_check.length > 0 && (
              <Box title="Teste-toi" className="border-[#1e3a5f] bg-[#f3f6fa] text-[#1e3a5f]">
                <ul className="grid gap-1 text-[11px] text-[#27272a]">
                  {doc.self_check.map((q, i) => (
                    <li key={i} className="flex gap-1.5">
                      <span>☐</span>
                      <span>
                        <Inline text={q} />
                      </span>
                    </li>
                  ))}
                </ul>
              </Box>
            )}
          </footer>
        )}
      </div>
    );
  },
);
