import * as Linking from "expo-linking";
import { Text, View } from "react-native";
import { isExercise, type Block } from "@shared/blocks";
import { blockTitle, WEB_ONLY_LABELS } from "@/lib/lesson";
import { fonts, useTheme } from "@/theme";
import { Markdown } from "../Markdown";
import { Button, Card, Muted } from "../ui";
import type { OnAnswered } from "./Feedback";
import { FillBlankView } from "./FillBlankView";
import { NumericView } from "./NumericView";
import { OrderingView } from "./OrderingView";
import { QuizView } from "./QuizView";
import { RealImage } from "./RealImage";

/** Bloc que l'app n'affiche pas encore : on le nomme et on propose la leçon sur le site. */
function WebOnly({ block, webUrl }: { block: Block; webUrl: string }) {
  const t = useTheme();
  const title = blockTitle(block);
  const scored = isExercise(block);
  return (
    <Card style={{ borderStyle: "dashed", gap: 10 }}>
      <Text style={{ fontWeight: "700", fontSize: 16, color: t.ink }}>
        {WEB_ONLY_LABELS[block.type] ?? "Bloc interactif"}
        {title ? ` : ${title}` : ""}
      </Text>
      <Muted>
        {scored
          ? "Cet exercice se fait sur le site : c'est là que se valide cette étape."
          : "Ce bloc s'affiche sur le site pour l'instant."}
      </Muted>
      <Button label="Ouvrir la leçon sur le site" tone="ghost" onPress={() => void Linking.openURL(webUrl)} />
    </Card>
  );
}

export function BlockView({
  block,
  webUrl,
  onAnswered,
}: {
  block: Block;
  webUrl: string;
  onAnswered: OnAnswered;
}) {
  const t = useTheme();
  switch (block.type) {
    case "text":
      return <Markdown text={block.markdown} />;
    case "math":
      return (
        <View style={{ gap: 6 }}>
          <Text
            selectable
            style={{
              fontFamily: fonts.mono,
              fontSize: 16,
              color: t.ink,
              textAlign: "center",
              paddingVertical: 8,
            }}
          >
            {block.latex}
          </Text>
          {!!block.caption && <Muted>{block.caption}</Muted>}
        </View>
      );
    case "image":
      return <RealImage image={block.image} caption={block.caption} />;
    case "quiz":
      return <QuizView block={block} onAnswered={onAnswered} />;
    case "numeric":
      return <NumericView block={block} onAnswered={onAnswered} />;
    case "fill_blank":
      return <FillBlankView block={block} onAnswered={onAnswered} />;
    case "ordering":
      return <OrderingView block={block} onAnswered={onAnswered} />;
    default:
      return <WebOnly block={block} webUrl={webUrl} />;
  }
}
