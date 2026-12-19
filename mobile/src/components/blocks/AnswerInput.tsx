import { useState } from "react";
import { Text, TextInput, View, type KeyboardTypeOptions } from "react-native";
import { useTheme } from "@/theme";
import { Button } from "../ui";
import { Feedback } from "./Feedback";

/** Champ de réponse + « Vérifier », pour les exercices numériques et à trou. */
export function AnswerInput({
  check,
  explanation,
  expected,
  unit,
  keyboardType = "default",
  onAnswered,
}: {
  check: (value: string) => boolean;
  explanation: string;
  /** Bonne réponse affichée après une erreur. */
  expected: string;
  unit?: string | null;
  keyboardType?: KeyboardTypeOptions;
  onAnswered: (correct: boolean, given: string) => void;
}) {
  const t = useTheme();
  const [value, setValue] = useState("");
  const [result, setResult] = useState<boolean | null>(null);
  const submit = () => {
    if (!value.trim() || result !== null) return;
    const ok = check(value);
    setResult(ok);
    onAnswered(ok, unit ? `${value.trim()} ${unit}` : value.trim());
  };
  return (
    <View style={{ gap: 10 }}>
      <View style={{ flexDirection: "row", alignItems: "center", gap: 8 }}>
        <TextInput
          accessibilityLabel="Ta réponse"
          value={value}
          onChangeText={setValue}
          editable={result === null}
          keyboardType={keyboardType}
          autoCapitalize="none"
          autoCorrect={false}
          returnKeyType="done"
          onSubmitEditing={submit}
          placeholder="Ta réponse"
          placeholderTextColor={t.muted}
          style={{
            flex: 1,
            fontSize: 18,
            color: t.text,
            borderWidth: 2,
            borderColor: result === null ? t.line : result ? t.moss : t.sun,
            backgroundColor: t.card,
            borderRadius: 12,
            paddingHorizontal: 12,
            paddingVertical: 10,
          }}
        />
        {!!unit && <Text style={{ fontSize: 17, color: t.muted }}>{unit}</Text>}
      </View>
      {result === null ? (
        <Button label="Vérifier" disabled={!value.trim()} onPress={submit} />
      ) : (
        <Feedback
          correct={result}
          explanation={result ? explanation : `Réponse attendue : **${expected}**\n\n${explanation}`}
        />
      )}
    </View>
  );
}
