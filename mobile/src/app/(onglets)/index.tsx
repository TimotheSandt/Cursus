import { useRouter } from "expo-router";
import { Text, View } from "react-native";
import { resumeCourse } from "@shared/home";
import { formatXp, goalPercent } from "@shared/learning";
import { Body, Button, Card, ErrorText, Loading, Muted, Progress, Screen, Title } from "@/components/ui";
import { useApi } from "@/lib/session";
import { useResource } from "@/lib/useResource";
import { fonts, useTheme } from "@/theme";

/** Accueil (MOB-03) : série, objectif du jour, révisions dues et cours à reprendre. */
export default function Accueil() {
  const t = useTheme();
  const api = useApi();
  const router = useRouter();
  const res = useResource(() => Promise.all([api.getLearning(), api.listCourses()]), [api]);

  if (!res.data && res.loading) return <Loading />;
  if (!res.data)
    return <Screen>{res.error && <ErrorText message={res.error} onRetry={res.reload} />}</Screen>;

  const [stats, courses] = res.data;
  const resume = resumeCourse(courses);
  const reviews = stats.cards_due + stats.mistakes_due;

  return (
    <Screen refreshing={res.loading} onRefresh={res.reload}>
      {res.error && <ErrorText message={res.error} onRetry={res.reload} />}
      <View style={{ flexDirection: "row", gap: 12 }}>
        <Card style={{ flex: 1, alignItems: "center" }}>
          <Text style={{ fontSize: 30 }}>{stats.streak.active_today ? "🔥" : "🌱"}</Text>
          <Text style={{ fontFamily: fonts.serif, fontSize: 24, fontWeight: "700", color: t.rust }}>
            {stats.streak.current}
          </Text>
          <Muted>jour{stats.streak.current > 1 ? "s" : ""} de suite</Muted>
        </Card>
        <Card style={{ flex: 1, alignItems: "center" }}>
          <Text style={{ fontSize: 30 }}>⭐</Text>
          <Text style={{ fontFamily: fonts.serif, fontSize: 24, fontWeight: "700", color: t.sun }}>
            {formatXp(stats.total_xp)}
          </Text>
          <Muted>XP en tout</Muted>
        </Card>
      </View>

      <Card>
        <Title size={20}>Objectif du jour</Title>
        <Progress value={goalPercent(stats.today) / 100} />
        <Muted>
          {stats.today.reached
            ? `Atteint : ${stats.today.xp} XP aujourd'hui. Bravo !`
            : `${stats.today.xp} / ${stats.today.goal} XP aujourd'hui`}
        </Muted>
      </Card>

      {resume ? (
        <Card style={{ gap: 10 }}>
          <Muted>Reprendre</Muted>
          <Title size={22}>{resume.title}</Title>
          <Progress
            value={resume.lessons_total ? resume.lessons_completed / resume.lessons_total : 0}
            color={t.ink}
          />
          <Muted>
            {resume.lessons_completed} / {resume.lessons_total} étapes faites
          </Muted>
          <Button label="Continuer ▶" onPress={() => router.push(`/lecon/${resume.next_lesson_id}`)} />
        </Card>
      ) : (
        <Card>
          <Body>Aucun cours en attente. Crée un cours sur le site, il apparaîtra ici.</Body>
        </Card>
      )}

      <Card style={{ gap: 10 }}>
        <Title size={20}>Révisions</Title>
        <Muted>
          {reviews
            ? `${stats.cards_due} carte${stats.cards_due > 1 ? "s" : ""} et ${stats.mistakes_due} erreur${
                stats.mistakes_due > 1 ? "s" : ""
              } à revoir aujourd'hui.`
            : "Rien à revoir pour l'instant : tu peux découvrir de nouvelles cartes."}
        </Muted>
        <Button
          label={stats.cards_due > 0 ? "Réviser mes cartes" : "Mes cartes"}
          tone={stats.cards_due > 0 ? "moss" : "ghost"}
          onPress={() => router.push("/revisions")}
        />
      </Card>
    </Screen>
  );
}
