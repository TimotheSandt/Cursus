import { useState } from "react";
import { Pressable, Text, View } from "react-native";
import { checkOrdering, shuffleDeterministic } from "@shared/answers";
import type { OrderingBlock } from "@shared/blocks";
import { useTheme } from "@/theme";
import { Markdown } from "../Markdown";
import { Button } from "../ui";
import { Feedback, type ExerciseProps } from "./Feedback";

/** Remettre dans l'ordre : flèches monter / descendre (plus sûr au doigt qu'un glisser-déposer). */
export function OrderingView({ block, onAnswered }: ExerciseProps<OrderingBlock>) {
  const t = useTheme();
  const [order, setOrder] = useState(() => shuffleDeterministic(block.items, block.prompt));
  const [result, setResult] = useState<boolean | null>(null);

  const move = (from: number, to: number) =>
    setOrder((items) => {
      if (to < 0 || to >= items.length) return items;
      const next = [...items];
      [next[from], next[to]] = [next[to], next[from]];
      return next;
    });

  return (
    <View style={{ gap: 10 }}>
      <Markdown text={block.prompt} />
      {order.map((item, i) => (
        <View
          key={item}
          style={{
            flexDirection: "row",
            alignItems: "center",
            gap: 8,
            borderWidth: 2,
            borderRadius: 12,
            padding: 8,
            borderColor: result === null ? t.line : item === block.items[i] ? t.moss : t.sun,
            backgroundColor: t.card,
          }}
        >
          <Text style={{ color: t.rust, fontWeight: "700", width: 22, textAlign: "center" }}>{i + 1}</Text>
          <View style={{ flex: 1 }}>
            <Markdown text={item} />
          </View>
          {result === null && (
            <View style={{ gap: 4 }}>
              {[
                { label: "↑", to: i - 1, a11y: "Monter" },
                { label: "↓", to: i + 1, a11y: "Descendre" },
              ].map((arrow) => (
                <Pressable
                  key={arrow.label}
                  accessibilityRole="button"
                  accessibilityLabel={`${arrow.a11y} « ${item} »`}
                  disabled={arrow.to < 0 || arrow.to >= order.length}
                  onPress={() => move(i, arrow.to)}
                  hitSlop={6}
                  style={{
                    width: 36,
                    height: 30,
                    borderRadius: 8,
                    borderWidth: 1,
                    borderColor: t.line,
                    alignItems: "center",
                    justifyContent: "center",
                    opacity: arrow.to < 0 || arrow.to >= order.length ? 0.3 : 1,
                  }}
                >
                  <Text style={{ color: t.ink, fontSize: 18 }}>{arrow.label}</Text>
                </Pressable>
              ))}
            </View>
          )}
        </View>
      ))}
      {result === null ? (
        <Button
          label="Vérifier"
          onPress={() => {
            const ok = checkOrdering(order, block.items);
            setResult(ok);
            onAnswered(ok, order.join(" → "));
          }}
        />
      ) : (
        <Feedback
          correct={result}
          explanation={
            result ? block.explanation : `Ordre attendu : ${block.items.join(" → ")}\n\n${block.explanation}`
          }
        />
      )}
    </View>
  );
}
