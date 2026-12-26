import { useRouter } from "expo-router";
import { Pressable, Text, View } from "react-native";
import { Body, Card, ErrorText, Loading, Muted, Screen, Title } from "@/components/ui";
import { useApi } from "@/lib/session";
import { useResource } from "@/lib/useResource";
import { useTheme } from "@/theme";

/** Révisions (MOB-06) : paquets de cartes de mémorisation, à revoir d'abord. */
export default function Revisions() {
  const t = useTheme();
  const api = useApi();
  const router = useRouter();
  const res = useResource(() => api.listDecks(), [api]);

  if (!res.data && res.loading) return <Loading />;
  const decks = [...(res.data?.decks ?? [])].sort((a, b) => b.due + b.new - (a.due + a.new));
  return (
    <Screen refreshing={res.loading} onRefresh={res.reload}>
      {res.error && <ErrorText message={res.error} onRetry={res.reload} />}
      <Title>Cartes de mémorisation</Title>
      <Muted>
        {res.data?.due
          ? `${res.data.due} carte${res.data.due > 1 ? "s" : ""} à revoir aujourd'hui.`
          : "Rien à revoir pour l'instant : tu peux découvrir de nouvelles cartes."}
      </Muted>
      {decks.length === 0 && (
        <Card>
          <Body>Aucun paquet. Les cartes se créent depuis la page d&apos;un cours, sur le site.</Body>
        </Card>
      )}
      {decks.map((d) => (
        <Pressable
          key={d.course_id}
          accessibilityRole="button"
          onPress={() => router.push(`/cartes/${d.course_id}`)}
          style={({ pressed }) => ({ opacity: pressed ? 0.7 : 1 })}
        >
          <Card>
            <Text style={{ fontWeight: "700", fontSize: 18, color: t.ink }}>{d.course_title}</Text>
            <View style={{ flexDirection: "row", gap: 14 }}>
              <Text style={{ color: d.due ? t.rust : t.muted, fontWeight: "600" }}>{d.due} à revoir</Text>
              <Text style={{ color: t.muted }}>{d.new} nouvelles</Text>
              <Text style={{ color: t.moss }}>{d.known} maîtrisées</Text>
            </View>
          </Card>
        </Pressable>
      ))}
    </Screen>
  );
}
