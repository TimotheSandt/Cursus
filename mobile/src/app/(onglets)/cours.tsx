import { useRouter } from "expo-router";
import { Pressable, Text, View } from "react-native";
import type { CourseSummary } from "@/lib/api";
import { Body, Card, ErrorText, Loading, Muted, Progress, Screen } from "@/components/ui";
import { useApi } from "@/lib/session";
import { useResource } from "@/lib/useResource";
import { fonts, useTheme } from "@/theme";

function statusLine(c: CourseSummary): string {
  if (c.status === "planning") return "L'IA prépare le plan…";
  if (c.status === "failed") return "Échec de la création (voir le site)";
  if (c.next_lesson_id === null && c.lessons_completed > 0) return "Terminé 🏆";
  const levels = `${c.levels_validated} / ${c.levels_total} niveau${c.levels_total > 1 ? "x" : ""}`;
  return `${c.lessons_completed} / ${c.lessons_total} étapes · ${levels} validé${c.levels_validated > 1 ? "s" : ""}`;
}

/** Mes cours (MOB-04) : ceux que j'ai créés et ceux que je suis. */
export default function Cours() {
  const t = useTheme();
  const api = useApi();
  const router = useRouter();
  const res = useResource(() => api.listCourses(), [api]);

  if (!res.data && res.loading) return <Loading />;
  return (
    <Screen refreshing={res.loading} onRefresh={res.reload}>
      {res.error && <ErrorText message={res.error} onRetry={res.reload} />}
      {res.data?.length === 0 && (
        <Card>
          <Body>Pas encore de cours. Crée ton premier cours sur le site.</Body>
        </Card>
      )}
      {res.data?.map((c) => (
        <Pressable
          key={c.id}
          accessibilityRole="button"
          onPress={() => router.push(`/cours/${c.id}`)}
          style={({ pressed }) => ({ opacity: pressed ? 0.7 : 1 })}
        >
          <Card>
            <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 8 }}>
              <Text
                style={{ flex: 1, fontFamily: fonts.serif, fontWeight: "700", fontSize: 19, color: t.ink }}
              >
                {c.title}
              </Text>
              {c.role !== "owner" && <Muted>suivi</Muted>}
            </View>
            <Progress value={c.lessons_total ? c.lessons_completed / c.lessons_total : 0} color={t.ink} />
            <Muted>{statusLine(c)}</Muted>
          </Card>
        </Pressable>
      ))}
    </Screen>
  );
}
