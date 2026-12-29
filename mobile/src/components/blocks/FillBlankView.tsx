import { View } from "react-native";
import { checkFillBlank } from "@shared/answers";
import type { FillBlankBlock } from "@shared/blocks";
import { Markdown } from "../Markdown";
import { AnswerInput } from "./AnswerInput";
import type { ExerciseProps } from "./Feedback";

export function FillBlankView({ block, onAnswered }: ExerciseProps<FillBlankBlock>) {
  return (
    <View style={{ gap: 10 }}>
      <Markdown text={block.prompt} />
      <AnswerInput
        expected={block.answers[0] ?? ""}
        explanation={block.explanation}
        check={(value) => checkFillBlank(value, block.answers)}
        onAnswered={onAnswered}
      />
    </View>
  );
}
