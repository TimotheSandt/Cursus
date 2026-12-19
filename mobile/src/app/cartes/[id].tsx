import { useLocalSearchParams, useRouter } from "expo-router";
import { useState } from "react";
import { Pressable, Text, View } from "react-native";
import { delayLabel, nextQueue } from "@shared/cards";
import type { CardGrade, Flashcard } from "@/lib/api";
import { Markdown } from "@/components/Markdown";
import { Body, Button, Card, ErrorText, Loading, Muted, Screen, Title } from "@/components/ui";
import { useApi } from "@/lib/session";
import { useResource } from "@/lib/useResource";
import { fonts, useTheme } from "@/theme";

const GRADES: { grade: CardGrade; label: string; tone: "rust" | "ghost" | "moss" }[] = [
  { grade: "again", label: "Je ne savais pas", tone: "rust" },
  { grade: "hard", label: "Hésitant", tone: "ghost" },
  { grade: "good", label: "Je savais", tone: "moss" },
];

function Session({ cards }: { cards: Flashcard[] }) {
  const t = useTheme();
  const api = useApi();
  const router = useRouter();
  const [queue, setQueue] = useState(cards);
  const [flipped, setFlipped] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [stats, setStats] = useState({ reviewed: 0, xp: 0 });
  const current = queue[0];

  const answer = (grade: CardGrade) => {
    if (!current || sending) return;
    setSending(true);
    setError(null);
    api.reviewCard(current.id, grade).then(
      (out) => {
        setSending(false);
        setFlipped(false);
        // « Je ne savais pas » : la carte revient plus loin dans la séance.
        setQueue((q) => nextQueue(q, out.card, grade === "again" && !out.practice));
        setStats((s) => ({ reviewed: s.reviewed + 1, xp: s.xp + out.xp }));
      },
      (e: unknown) => {
        setSending(false);
        setError(e instanceof Error ? e.message : String(e));
      },
    );
  };

  if (!current)
    return (
      <Screen>
        <Card style={{ gap: 10, alignItems: "flex-start" }}>
          <Title>Séance terminée</Title>
          <Body>
            {stats.reviewed} carte{stats.reviewed > 1 ? "s" : ""} revue{stats.reviewed > 1 ? "s" : ""}
            {stats.xp ? ` · +${stats.xp} XP` : ""}.
          </Body>
          <Button label="Fermer" onPress={() => router.back()} />
        </Card>
      </Screen>
    );

  return (
    <Screen>
      <Muted>
        {queue.length} carte{queue.length > 1 ? "s" : ""} dans la séance
      </Muted>
      <Pressable
        accessibilityRole="button"
        accessibilityHint={flipped ? "Montre la question" : "Montre la réponse"}
        onPress={() => setFlipped((f) => !f)}
      >
        <Card style={{ minHeight: 260, justifyContent: "center", gap: 12, padding: 22 }}>
          <Text style={{ color: flipped ? t.moss : t.rust, fontWeight: "700", letterSpacing: 1 }}>
            {flipped ? "RÉPONSE" : "QUESTION"}
          </Text>
          <Markdown text={flipped ? current.back : current.front} />
          {!flipped && !!current.hint && <Muted>Indice : {current.hint}</Muted>}
          {!flipped && <Muted>Touche la carte pour la retourner.</Muted>}
          {current.notion && (
            <Text style={{ fontFamily: fonts.serif, fontStyle: "italic", color: t.muted }}>
              {current.notion}
            </Text>
          )}
        </Card>
      </Pressable>
      {error && <ErrorText message={error} />}
      {flipped ? (
        <View style={{ gap: 8 }}>
          {GRADES.map((g) => (
            <Button
              key={g.grade}
              label={`${g.label} · ${delayLabel(current.next[g.grade])}`}
              tone={g.tone}
              disabled={sending}
              onPress={() => answer(g.grade)}
            />
          ))}
        </View>
      ) : (
        <Button label="Voir la réponse" onPress={() => setFlipped(true)} />
      )}
    </Screen>
  );
}

/** Séance de cartes d'un cours (MOB-06), comme la maquette M10 du site. */
export default function Cartes() {
  const api = useApi();
  const { id } = useLocalSearchParams<{ id: string }>();
  const res = useResource(() => api.getCardSession(Number(id)), [api, id]);
  if (!res.data && res.loading) return <Loading />;
  if (!res.data)
    return <Screen>{res.error && <ErrorText message={res.error} onRetry={res.reload} />}</Screen>;
  if (!res.data.cards.length)
    return (
      <Screen>
        <Card>
          <Body>Aucune carte à revoir dans ce paquet pour l&apos;instant.</Body>
        </Card>
      </Screen>
    );
  return <Session cards={res.data.cards} />;
}
