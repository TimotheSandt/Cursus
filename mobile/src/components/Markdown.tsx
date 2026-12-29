/** Rendu natif du Markdown des leçons (voir lib/markdown.ts). */

import { Fragment } from "react";
import { Text, View } from "react-native";
import { parseMarkdown, type Inline } from "@/lib/markdown";
import { fonts, useTheme, type Palette } from "@/theme";

function Inlines({ inlines, t }: { inlines: Inline[]; t: Palette }) {
  return (
    <>
      {inlines.map((part, i) => {
        switch (part.kind) {
          case "bold":
            return (
              <Text key={i} style={{ fontWeight: "700" }}>
                {part.text}
              </Text>
            );
          case "italic":
            return (
              <Text key={i} style={{ fontStyle: "italic" }}>
                {part.text}
              </Text>
            );
          case "code":
          case "math":
            return (
              <Text key={i} style={{ fontFamily: fonts.mono, color: t.ink, backgroundColor: t.line + "55" }}>
                {part.text}
              </Text>
            );
          default:
            return <Fragment key={i}>{part.text}</Fragment>;
        }
      })}
    </>
  );
}

export function Markdown({ text }: { text: string }) {
  const t = useTheme();
  const body = { fontSize: 17, lineHeight: 26, color: t.text };
  return (
    <View style={{ gap: 10 }}>
      {parseMarkdown(text).map((block, i) => {
        switch (block.kind) {
          case "heading":
            return (
              <Text
                key={i}
                accessibilityRole="header"
                style={{
                  fontFamily: fonts.serif,
                  fontWeight: "700",
                  color: t.ink,
                  fontSize: [24, 21, 18][block.level - 1],
                }}
              >
                <Inlines inlines={block.inlines} t={t} />
              </Text>
            );
          case "list":
            return (
              <View key={i} style={{ gap: 4 }}>
                {block.items.map((item, j) => (
                  <View key={j} style={{ flexDirection: "row", gap: 8 }}>
                    <Text style={[body, { color: t.rust }]}>{block.ordered ? `${j + 1}.` : "•"}</Text>
                    <Text style={[body, { flex: 1 }]}>
                      <Inlines inlines={item} t={t} />
                    </Text>
                  </View>
                ))}
              </View>
            );
          case "quote":
            return (
              <View key={i} style={{ borderLeftWidth: 3, borderLeftColor: t.sun, paddingLeft: 12 }}>
                <Text style={[body, { fontStyle: "italic" }]}>
                  <Inlines inlines={block.inlines} t={t} />
                </Text>
              </View>
            );
          case "code":
          case "math":
            return (
              <Text
                key={i}
                selectable
                style={{
                  fontFamily: fonts.mono,
                  fontSize: 15,
                  color: t.ink,
                  backgroundColor: t.line + "55",
                  padding: 10,
                  borderRadius: 8,
                  textAlign: block.kind === "math" ? "center" : "left",
                }}
              >
                {block.text}
              </Text>
            );
          default:
            return (
              <Text key={i} style={body}>
                <Inlines inlines={block.inlines} t={t} />
              </Text>
            );
        }
      })}
    </View>
  );
}
