import * as Linking from "expo-linking";
import { Body, Button, Card, Muted, Screen, Title } from "@/components/ui";
import { useSession } from "@/lib/session";

/** Compte : adresse du serveur, site, déconnexion. */
export default function Compte() {
  const { user, server, signOut } = useSession();
  return (
    <Screen>
      <Card style={{ gap: 6 }}>
        <Title size={20}>Mon compte</Title>
        <Body>{user?.email ?? "…"}</Body>
        <Muted>Serveur : {server}</Muted>
      </Card>
      <Card style={{ gap: 10 }}>
        <Muted>
          Créer un cours, régler les IA, le carnet d&apos;erreurs, la carte du savoir et la Culture G se font
          sur le site pour l&apos;instant.
        </Muted>
        <Button label="Ouvrir le site" tone="ghost" onPress={() => server && void Linking.openURL(server)} />
      </Card>
      <Button label="Se déconnecter" tone="rust" onPress={() => void signOut()} />
    </Screen>
  );
}
