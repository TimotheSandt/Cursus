/** Lecteur de leçon : les blocs apparaissent un par un ; un exercice se vérifie avant de continuer. */

import * as Linking from "expo-linking";
import { useRouter } from "expo-router";
import { useRef, useState } from "react";
import { ScrollView, Text, View, type ScrollViewInstance } from "react-native";
import { isExercise } from "@shared/blocks";
import { answerResults, formatXp } from "@shared/learning";
import type { Lesson } from "@/lib/api";
import { hasWebOnlyExercise, isNative, passed, scoredIndexes } from "@/lib/lesson";
import { webLessonUrl } from "@/lib/server";
import { useApi, useSession } from "@/lib/session";
import { fonts, useTheme } from "@/theme";
import { BlockView } from "./blocks/BlockView";
import { Button, Card, Muted, Progress } from "./ui";

const FINISHED: Record<Exclude<Lesson["kind"], "lesson">, string> = {
  test: "Test terminé",
  exam: "Examen du niveau terminé",
  recap: "Résumé express terminé",
};

export function LessonPlayer({ lesson }: { lesson: Lesson }) {
  const t = useTheme();
  const api = useApi();
  const { server } = useSession();
  const router = useRouter();
  const scroll = useRef<ScrollViewInstance>(null);
  const blocks = lesson.blocks ?? [];
  const [revealed, setRevealed] = useState(1);
  const [answers, setAnswers] = useState<Record<number, { correct: boolean; given: string }>>({});
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<Lesson | null>(null);
  const [error, setError] = useState<string | null>(null);

  const current = revealed - 1;
  const waiting = isExercise(blocks[current]) && isNative(blocks[current]) && !(current in answers);
  const finished = revealed >= blocks.length && !waiting;
  const scored = scoredIndexes(blocks);
  const total = scored.length;
  const correct = scored.filter((i) => answers[i]?.correct).length;
  const webUrl = webLessonUrl(server ?? "", lesson.id);
  // L'API veut une réponse par exercice : un mini-jeu noté ne se valide que sur le site.
  const webOnlyExercise = hasWebOnlyExercise(blocks);

  const finish = async () => {
    setSaving(true);
    setError(null);
    try {
      setSaved(await api.recordProgress(lesson.id, correct, total, answerResults(answers)));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  return (
    <ScrollView
      ref={scroll}
      style={{ flex: 1, backgroundColor: t.paper }}
      contentContainerStyle={{ padding: 18, gap: 22, paddingBottom: 60 }}
      contentInsetAdjustmentBehavior="automatic"
      keyboardShouldPersistTaps="handled"
      onContentSizeChange={() => revealed > 1 && scroll.current?.scrollToEnd({ animated: true })}
    >
      <View style={{ gap: 6 }}>
        <Muted>
          {lesson.course_title} · {lesson.module_title}
        </Muted>
        <Text style={{ fontFamily: fonts.serif, fontWeight: "700", fontSize: 26, color: t.ink }}>
          {lesson.title}
        </Text>
        <Progress value={blocks.length ? (finished ? 1 : current / blocks.length) : 0} color={t.rust} />
      </View>

      {blocks.slice(0, revealed).map((block, i) => (
        <BlockView
          key={i}
          block={block}
          webUrl={webUrl}
          onAnswered={(ok, given) => setAnswers((a) => (i in a ? a : { ...a, [i]: { correct: ok, given } }))}
        />
      ))}

      {!finished && !waiting && <Button label="Continuer" onPress={() => setRevealed((r) => r + 1)} />}

      {finished && webOnlyExercise && (
        <Card style={{ backgroundColor: t.sunSoft, borderColor: t.sun, gap: 10 }}>
          <Text style={{ fontWeight: "700", fontSize: 18, color: t.text }}>Fin de l&apos;étape</Text>
          <Muted>
            Elle contient un mini-jeu noté que l&apos;app ne sait pas encore jouer : termine-la sur le site
            pour enregistrer ton score.
          </Muted>
          <Button label="Terminer sur le site" onPress={() => void Linking.openURL(webUrl)} />
        </Card>
      )}

      {finished && !webOnlyExercise && !saved && (
        <Card style={{ backgroundColor: t.mossSoft, borderColor: t.moss, gap: 10 }}>
          {lesson.kind === "lesson" ? (
            <>
              <Text style={{ fontFamily: fonts.serif, fontWeight: "700", fontSize: 22, color: t.moss }}>
                Leçon terminée
              </Text>
              {total > 0 && (
                <Muted>
                  {correct} / {total} exercice{total > 1 ? "s" : ""} réussi{correct > 1 ? "s" : ""} du premier
                  coup.
                </Muted>
              )}
            </>
          ) : (
            <>
              <Text style={{ fontWeight: "700", fontSize: 18, color: t.text }}>
                {FINISHED[lesson.kind]} : {correct} / {total} (
                {total ? Math.round((correct / total) * 100) : 0} %)
              </Text>
              <Muted>
                {passed(correct, total)
                  ? "Réussi ✅"
                  : "Pas encore : 70 % de bonnes réponses sont demandés. Revois les leçons, puis retente."}
              </Muted>
            </>
          )}
          <Button
            label={lesson.kind === "lesson" ? "Valider la leçon" : "Enregistrer mon score"}
            tone="moss"
            busy={saving}
            onPress={() => void finish()}
          />
          {error && <Text style={{ color: t.rust }}>{error}</Text>}
        </Card>
      )}

      {saved && (
        <View style={{ gap: 12 }}>
          {saved.reward && (
            <Card style={{ gap: 6 }}>
              <Text style={{ fontFamily: fonts.serif, fontWeight: "700", fontSize: 22, color: t.sun }}>
                +{formatXp(saved.reward.xp)} XP
              </Text>
              {saved.reward.gains.map((g) => (
                <Muted key={g.reason}>
                  {g.label} : +{g.amount}
                </Muted>
              ))}
              <Muted>
                Aujourd&apos;hui : {saved.reward.today.xp} / {saved.reward.today.goal} XP · série de{" "}
                {saved.reward.streak.current} jour{saved.reward.streak.current > 1 ? "s" : ""}
                {saved.reward.streak_extended ? " 🔥" : ""}
              </Muted>
              {saved.reward.new_badges.map((b) => (
                <Text key={b.code} style={{ color: t.text, fontSize: 16 }}>
                  {b.icon} Nouveau badge : {b.title}
                </Text>
              ))}
              {saved.reward.new_mistakes > 0 && (
                <Muted>
                  {saved.reward.new_mistakes} erreur{saved.reward.new_mistakes > 1 ? "s" : ""} ajoutée
                  {saved.reward.new_mistakes > 1 ? "s" : ""} au carnet (à revoir sur le site).
                </Muted>
              )}
            </Card>
          )}
          {saved.next_lesson_id ? (
            <Button label="Suivant →" onPress={() => router.replace(`/lecon/${saved.next_lesson_id}`)} />
          ) : (
            <Text style={{ fontWeight: "700", fontSize: 18, color: t.text }}>Tu as fini le cours ! 🏆</Text>
          )}
          <Button
            label="Retour au cours"
            tone="ghost"
            onPress={() => router.replace(`/cours/${saved.course_id}`)}
          />
        </View>
      )}
    </ScrollView>
  );
}
