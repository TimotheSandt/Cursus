import { View } from "react-native";
import { checkNumeric } from "@shared/answers";
import type { NumericBlock } from "@shared/blocks";
import { Markdown } from "../Markdown";
import { AnswerInput } from "./AnswerInput";
import type { ExerciseProps } from "./Feedback";

export function NumericView({ block, onAnswered }: ExerciseProps<NumericBlock>) {
  return (
    <View style={{ gap: 10 }}>
      <Markdown text={block.prompt} />
      <AnswerInput
        keyboardType="numbers-and-punctuation"
        unit={block.unit}
        expected={block.unit ? `${block.answer} ${block.unit}` : String(block.answer)}
        explanation={block.explanation}
        check={(value) => checkNumeric(value, block.answer, block.tolerance)}
        onAnswered={onAnswered}
      />
    </View>
  );
}
