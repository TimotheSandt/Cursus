import { useState } from "react";
import { Pressable, View } from "react-native";
import type { QuizBlock } from "@shared/blocks";
import { useTheme } from "@/theme";
import { Markdown } from "../Markdown";
import { Button } from "../ui";
import { Feedback, type ExerciseProps } from "./Feedback";

export function QuizView({ block, onAnswered }: ExerciseProps<QuizBlock>) {
  const t = useTheme();
  const [selected, setSelected] = useState<number | null>(null);
  const [checked, setChecked] = useState(false);
  const correct = selected === block.correct_index;

  return (
    <View style={{ gap: 10 }}>
      <Markdown text={block.question} />
      {block.choices.map((choice, i) => {
        const border = !checked
          ? selected === i
            ? t.ink
            : t.line
          : i === block.correct_index
            ? t.moss
            : i === selected
              ? t.sun
              : t.line;
        const background =
          checked && i === block.correct_index ? t.mossSoft : checked && i === selected ? t.sunSoft : t.card;
        return (
          <Pressable
            key={i}
            accessibilityRole="radio"
            accessibilityState={{ checked: selected === i, disabled: checked }}
            disabled={checked}
            onPress={() => setSelected(i)}
            style={{
              borderWidth: 2,
              borderColor: border,
              backgroundColor: background,
              borderRadius: 12,
              padding: 12,
              opacity: checked && i !== block.correct_index && i !== selected ? 0.6 : 1,
            }}
          >
            <Markdown text={choice} />
          </Pressable>
        );
      })}
      {!checked ? (
        <Button
          label="Vérifier"
          disabled={selected === null}
          onPress={() => {
            setChecked(true);
            onAnswered(correct, selected === null ? "" : block.choices[selected]);
          }}
        />
      ) : (
        <Feedback correct={correct} explanation={block.explanation} />
      )}
    </View>
  );
}
