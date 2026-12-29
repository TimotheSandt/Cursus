import { Stack, ThemeProvider } from "expo-router";
import { StatusBar } from "expo-status-bar";
import { Loading } from "@/components/ui";
import { SessionProvider, useSession } from "@/lib/session";
import { useNavigationTheme, useTheme } from "@/theme";

function RootStack() {
  const { ready, token } = useSession();
  const t = useTheme();
  const navigationTheme = useNavigationTheme();
  if (!ready) return <Loading />;
  return (
    <ThemeProvider value={navigationTheme}>
      <StatusBar style="auto" />
      <Stack
        screenOptions={{
          headerStyle: { backgroundColor: t.paper },
          headerTintColor: t.ink,
          headerTitleStyle: { color: t.ink },
          contentStyle: { backgroundColor: t.paper },
          headerBackButtonDisplayMode: "minimal",
          headerShadowVisible: false,
        }}
      >
        <Stack.Protected guard={!!token}>
          <Stack.Screen name="(onglets)" options={{ headerShown: false }} />
          <Stack.Screen name="cours/[id]" options={{ title: "Cours" }} />
          <Stack.Screen name="lecon/[id]" options={{ title: "Leçon" }} />
          <Stack.Screen name="cartes/[id]" options={{ title: "Cartes", presentation: "modal" }} />
        </Stack.Protected>
        <Stack.Protected guard={!token}>
          <Stack.Screen name="connexion" options={{ headerShown: false }} />
        </Stack.Protected>
      </Stack>
    </ThemeProvider>
  );
}

export default function RootLayout() {
  return (
    <SessionProvider>
      <RootStack />
    </SessionProvider>
  );
}
