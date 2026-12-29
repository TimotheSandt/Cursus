import { useState } from "react";
import { KeyboardAvoidingView, Platform, Text, TextInput, View } from "react-native";
import { Body, Button, Card, Screen, Title } from "@/components/ui";
import { normalizeServer } from "@/lib/server";
import { useSession } from "@/lib/session";
import { fonts, useTheme } from "@/theme";

/** Connexion (MOB-02) : adresse du serveur Cursus, e-mail et mot de passe du compte. */
export default function Connexion() {
  const t = useTheme();
  const { server: saved, signIn } = useSession();
  const [server, setServer] = useState(saved ?? "");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const input = {
    fontSize: 17,
    color: t.text,
    borderWidth: 1,
    borderColor: t.line,
    backgroundColor: t.paper,
    borderRadius: 12,
    paddingHorizontal: 12,
    paddingVertical: 12,
  };

  const submit = async () => {
    const address = normalizeServer(server);
    if (!address) {
      setError("Adresse invalide (ex. cursus.exemple.fr). http:// n'est accepté que sur le réseau local.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await signIn(address, email, password);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
      setBusy(false);
    }
  };

  return (
    <KeyboardAvoidingView style={{ flex: 1 }} behavior={Platform.OS === "ios" ? "padding" : undefined}>
      <Screen>
        <View style={{ marginTop: 48, gap: 6 }}>
          <Text style={{ fontFamily: fonts.serif, fontSize: 44, fontWeight: "700", color: t.ink }}>
            Cursus
          </Text>
          <Body style={{ color: t.muted }}>Ton carnet d&apos;apprentissage, dans la poche.</Body>
        </View>
        <Card style={{ gap: 12 }}>
          <Title size={22}>Connexion</Title>
          <Text style={{ color: t.muted }}>Adresse du serveur</Text>
          <TextInput
            value={server}
            onChangeText={setServer}
            placeholder="cursus.exemple.fr"
            placeholderTextColor={t.muted}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            style={input}
          />
          <Text style={{ color: t.muted }}>E-mail</Text>
          <TextInput
            value={email}
            onChangeText={setEmail}
            placeholder="moi@exemple.fr"
            placeholderTextColor={t.muted}
            autoCapitalize="none"
            autoComplete="email"
            keyboardType="email-address"
            textContentType="username"
            style={input}
          />
          <Text style={{ color: t.muted }}>Mot de passe</Text>
          <TextInput
            value={password}
            onChangeText={setPassword}
            secureTextEntry
            autoComplete="current-password"
            textContentType="password"
            onSubmitEditing={() => void submit()}
            style={input}
          />
          {error && <Text style={{ color: t.rust, fontSize: 15 }}>{error}</Text>}
          <Button
            label="Se connecter"
            busy={busy}
            disabled={!server.trim() || !email.trim() || !password}
            onPress={() => void submit()}
          />
        </Card>
        <Text style={{ color: t.muted, fontSize: 14, lineHeight: 20 }}>
          Pas encore de compte ? Crée-le sur le site, puis reviens ici. La création de cours et les réglages
          des IA se font aussi sur le site.
        </Text>
      </Screen>
    </KeyboardAvoidingView>
  );
}
