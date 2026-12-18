import { MASTERY_LABELS, type Mastery } from "@/lib/api";

const CLASSES: Record<Mastery, string> = {
  a_venir: "tag",
  decouverte: "tag tag-sun",
  competent: "tag tag-teal",
  maitrise: "tag tag-moss",
};

/** Étiquette de maîtrise d'une notion (M05) : à venir, découverte, compétent, maîtrisé. */
export function MasteryTag({ mastery }: { mastery: Mastery }) {
  return <span className={CLASSES[mastery]}>{MASTERY_LABELS[mastery]}</span>;
}
