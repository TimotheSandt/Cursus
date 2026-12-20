import * as Linking from "expo-linking";
import { Image, Text, View } from "react-native";
import type { ImageSpec } from "@shared/blocks";
import { aspectRatio, commonsUrl, credit } from "@/lib/image";
import { useTheme } from "@/theme";
import { Muted } from "../ui";

/** Vraie image avec son crédit (auteur, licence, page Commons). */
export function RealImage({ image, caption }: { image: ImageSpec; caption?: string }) {
  const t = useTheme();
  const url = commonsUrl(image);
  if (!url) return <Muted>Image introuvable : {image.alt}</Muted>;
  return (
    <View style={{ gap: 6 }}>
      <Image
        source={{ uri: url }}
        accessibilityLabel={image.alt}
        resizeMode="contain"
        style={{ width: "100%", aspectRatio: aspectRatio(image), borderRadius: 10, backgroundColor: t.line }}
      />
      {!!caption && <Text style={{ fontSize: 15, color: t.text }}>{caption}</Text>}
      <Text style={{ fontSize: 12, color: t.muted }}>
        {credit(image)}
        {image.page_url && (
          <Text
            accessibilityRole="link"
            style={{ textDecorationLine: "underline" }}
            onPress={() => image.page_url && void Linking.openURL(image.page_url)}
          >
            {" · Wikimedia Commons"}
          </Text>
        )}
      </Text>
    </View>
  );
}
