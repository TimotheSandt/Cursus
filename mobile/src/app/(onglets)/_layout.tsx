import { Tabs } from "expo-router";
import { Text, type ColorValue } from "react-native";
import { useTheme } from "@/theme";

function Icon({ glyph, color }: { glyph: string; color: ColorValue }) {
  return <Text style={{ fontSize: 20, color }}>{glyph}</Text>;
}

export default function OngletsLayout() {
  const t = useTheme();
  return (
    <Tabs
      screenOptions={{
        headerStyle: { backgroundColor: t.paper },
        headerShadowVisible: false,
        headerTitleStyle: { color: t.ink },
        tabBarStyle: { backgroundColor: t.card, borderTopColor: t.line },
        tabBarActiveTintColor: t.rust,
        tabBarInactiveTintColor: t.muted,
        sceneStyle: { backgroundColor: t.paper },
      }}
    >
      <Tabs.Screen
        name="index"
        options={{ title: "Accueil", tabBarIcon: ({ color }) => <Icon glyph="⌂" color={color} /> }}
      />
      <Tabs.Screen
        name="cours"
        options={{ title: "Mes cours", tabBarIcon: ({ color }) => <Icon glyph="✎" color={color} /> }}
      />
      <Tabs.Screen
        name="revisions"
        options={{ title: "Révisions", tabBarIcon: ({ color }) => <Icon glyph="↻" color={color} /> }}
      />
      <Tabs.Screen
        name="compte"
        options={{ title: "Compte", tabBarIcon: ({ color }) => <Icon glyph="☺" color={color} /> }}
      />
    </Tabs>
  );
}
