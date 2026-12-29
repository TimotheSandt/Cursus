import { Stack, useLocalSearchParams, useRouter } from "expo-router";
import { Pressable, Text, View } from "react-native";
import { stepStatus } from "@shared/steps";
import type { Course } from "@/lib/api";
import { Card, ErrorText, Loading, Muted, Progress, Screen, Title } from "@/components/ui";
import { useApi } from "@/lib/session";
import { useResource } from "@/lib/useResource";
import { fonts, useTheme } from "@/theme";

type Step = Course["levels"][number]["modules"][number]["lessons"][number];

/** Une étape s'ouvre sauf l'examen fermé ; une étape pas écrite propose de la faire écrire. */
function openable(l: Step): boolean {
  return !l.locked;
}

/** Page d'un cours (MOB-04) : niveaux, modules et étapes, dans l'ordre du chemin. */
export default function CoursPage() {
  const t = useTheme();
  const api = useApi();
  const router = useRouter();
  const { id } = useLocalSearchParams<{ id: string }>();
  const res = useResource(() => api.getCourse(Number(id)), [api, id]);

  if (!res.data && res.loading) return <Loading />;
  const course = res.data;
  return (
    <Screen refreshing={res.loading} onRefresh={res.reload}>
      <Stack.Screen options={{ title: course?.title ?? "Cours" }} />
      {res.error && <ErrorText message={res.error} onRetry={res.reload} />}
      {course && (
        <>
          <Title>{course.title}</Title>
          {!!course.description && <Muted>{course.description}</Muted>}
          {course.levels.map((level) => (
            <Card key={level.id} style={{ gap: 10 }}>
              <View style={{ flexDirection: "row", justifyContent: "space-between", gap: 8 }}>
                <Text
                  style={{ flex: 1, fontFamily: fonts.serif, fontWeight: "700", fontSize: 20, color: t.ink }}
                >
                  {level.title}
                </Text>
                {level.validated && <Text style={{ color: t.moss, fontWeight: "700" }}>Validé ✓</Text>}
              </View>
              <Progress
                value={level.lessons_total ? level.lessons_completed / level.lessons_total : 0}
                color={level.validated ? t.moss : t.ink}
              />
              {level.status !== "ready" && (
                <Muted>
                  {level.status === "planning" ? "L'IA prépare ce niveau…" : "Niveau à préparer sur le site."}
                </Muted>
              )}
              {level.modules.map((mod) => (
                <View key={mod.id} style={{ gap: 4 }}>
                  <Text style={{ fontWeight: "700", color: t.muted, marginTop: 6 }}>
                    {mod.title}
                    {mod.branch ? ` · branche ${mod.branch}` : ""}
                  </Text>
                  {mod.lessons.map((l) => {
                    const status = stepStatus(l, course.role);
                    const now = l.id === level.next_lesson_id;
                    return (
                      <Pressable
                        key={l.id}
                        accessibilityRole="button"
                        accessibilityState={{ disabled: !openable(l) }}
                        disabled={!openable(l)}
                        onPress={() => router.push(`/lecon/${l.id}`)}
                        style={({ pressed }) => ({
                          flexDirection: "row",
                          gap: 10,
                          alignItems: "center",
                          paddingVertical: 10,
                          paddingHorizontal: 10,
                          borderRadius: 12,
                          backgroundColor: now ? t.rustSoft : "transparent",
                          borderWidth: now ? 1 : 0,
                          borderColor: t.rust,
                          opacity: !openable(l) ? 0.55 : pressed ? 0.7 : 1,
                        })}
                      >
                        <Text style={{ fontSize: 18, width: 26, textAlign: "center" }}>
                          {now ? "▶" : status.icon}
                        </Text>
                        <View style={{ flex: 1 }}>
                          <Text style={{ fontSize: 16, color: t.text }}>{l.title}</Text>
                          {status.note && <Text style={{ fontSize: 13, color: t.muted }}>{status.note}</Text>}
                        </View>
                      </Pressable>
                    );
                  })}
                </View>
              ))}
            </Card>
          ))}
        </>
      )}
    </Screen>
  );
}
