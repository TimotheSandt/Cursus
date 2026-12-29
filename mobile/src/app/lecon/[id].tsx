import * as Linking from "expo-linking";
import { Stack, useLocalSearchParams } from "expo-router";
import { useEffect, useState } from "react";
import { Text } from "react-native";
import { LessonPlayer } from "@/components/LessonPlayer";
import { Body, Button, Card, ErrorText, Loading, Screen } from "@/components/ui";
import { webLessonUrl } from "@/lib/server";
import { useApi, useSession } from "@/lib/session";
import { useResource } from "@/lib/useResource";
import { useTheme } from "@/theme";

/** Suivi de l'écriture d'une étape par l'IA : nouvelle lecture toutes les 4 s. */
const POLL_MS = 4000;

/** Leçon, test, résumé express ou examen (MOB-05). */
export default function LeconPage() {
  const t = useTheme();
  const api = useApi();
  const { server } = useSession();
  const { id } = useLocalSearchParams<{ id: string }>();
  const res = useResource(() => api.getLesson(Number(id)), [api, id]);
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<string | null>(null);
  const generating = !!res.data?.generating;
  const { reload } = res;

  useEffect(() => {
    if (!generating) return;
    const timer = setInterval(reload, POLL_MS);
    return () => clearInterval(timer);
  }, [generating, reload]);

  if (!res.data && res.loading) return <Loading />;
  const lesson = res.data;
  if (!lesson) return <Screen>{res.error && <ErrorText message={res.error} onRetry={res.reload} />}</Screen>;

  if (!lesson.blocks?.length) {
    const canWrite = lesson.role === "owner" && !lesson.locked && !lesson.generating;
    const write = async () => {
      setStarting(true);
      setStartError(null);
      try {
        await api.generateLesson(lesson.id);
        reload();
      } catch (e) {
        setStartError(e instanceof Error ? e.message : String(e));
      } finally {
        setStarting(false);
      }
    };
    return (
      <Screen refreshing={res.loading} onRefresh={res.reload}>
        <Stack.Screen options={{ title: lesson.title }} />
        <Card style={{ gap: 10 }}>
          <Body>
            {lesson.locked
              ? "Cet examen s'ouvre une fois les étapes du niveau terminées."
              : lesson.generating
                ? "L'IA écrit cette étape… Elle s'affichera ici dès qu'elle sera prête."
                : lesson.role === "owner"
                  ? "Cette étape n'est pas encore écrite."
                  : "Cette étape n'est pas encore écrite par l'auteur du cours."}
          </Body>
          {lesson.generation_error && lesson.role === "owner" && !lesson.generating && (
            <Text style={{ color: t.rust }}>Échec de l&apos;écriture : {lesson.generation_error}</Text>
          )}
          {canWrite && <Button label="Faire écrire par l'IA" busy={starting} onPress={() => void write()} />}
          {startError && <Text style={{ color: t.rust }}>{startError}</Text>}
          {!lesson.locked && server && (
            <Button
              label="Ouvrir sur le site"
              tone="ghost"
              onPress={() => void Linking.openURL(webLessonUrl(server, lesson.id))}
            />
          )}
        </Card>
      </Screen>
    );
  }

  return (
    <>
      <Stack.Screen options={{ title: lesson.title }} />
      <LessonPlayer key={lesson.id} lesson={lesson} />
    </>
  );
}
