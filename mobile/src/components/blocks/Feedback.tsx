import { Text, View } from "react-native";
import { fonts, useTheme } from "@/theme";
import { Markdown } from "../Markdown";

/** `given` : la réponse donnée, en texte (pour le carnet d'erreurs). */
export type OnAnswered = (correct: boolean, given: string) => void;
export type ExerciseProps<B> = { block: B; onAnswered: OnAnswered };

export function Feedback({ correct, explanation }: { correct: boolean; explanation: string }) {
  const t = useTheme();
  return (
    <View
      accessibilityLiveRegion="polite"
      style={{
        marginTop: 12,
        gap: 6,
        padding: 14,
        borderRadius: 14,
        borderWidth: 1,
        backgroundColor: correct ? t.mossSoft : t.sunSoft,
        borderColor: correct ? t.moss : t.sun,
      }}
    >
      <Text
        style={{ fontFamily: fonts.serif, fontWeight: "700", fontSize: 19, color: correct ? t.moss : t.text }}
      >
        {correct ? "Bravo, c'est juste !" : "Pas encore. Jamais grave : relis l'explication."}
      </Text>
      {!!explanation && <Markdown text={explanation} />}
    </View>
  );
}
