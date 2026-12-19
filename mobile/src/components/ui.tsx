/** Briques d'interface au style « Carnet lumineux ». */

import type { ReactNode } from "react";
import {
  ActivityIndicator,
  Pressable,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  View,
  type StyleProp,
  type TextStyle,
  type ViewStyle,
} from "react-native";
import { fonts, useTheme } from "@/theme";

export function Screen({
  children,
  refreshing,
  onRefresh,
}: {
  children: ReactNode;
  refreshing?: boolean;
  onRefresh?: () => void;
}) {
  const t = useTheme();
  return (
    <ScrollView
      style={{ flex: 1, backgroundColor: t.paper }}
      contentContainerStyle={styles.screen}
      contentInsetAdjustmentBehavior="automatic"
      keyboardShouldPersistTaps="handled"
      refreshControl={
        onRefresh ? (
          <RefreshControl refreshing={!!refreshing} onRefresh={onRefresh} tintColor={t.ink} />
        ) : undefined
      }
    >
      {children}
    </ScrollView>
  );
}

export function Card({ children, style }: { children: ReactNode; style?: StyleProp<ViewStyle> }) {
  const t = useTheme();
  return (
    <View style={[styles.card, { backgroundColor: t.card, borderColor: t.line }, style]}>{children}</View>
  );
}

export function Title({ children, size = 26 }: { children: ReactNode; size?: number }) {
  const t = useTheme();
  return (
    <Text
      accessibilityRole="header"
      style={{ fontFamily: fonts.serif, fontWeight: "700", fontSize: size, color: t.ink }}
    >
      {children}
    </Text>
  );
}

export function Body({ children, style }: { children: ReactNode; style?: StyleProp<TextStyle> }) {
  const t = useTheme();
  return <Text style={[{ fontSize: 17, lineHeight: 25, color: t.text }, style]}>{children}</Text>;
}

export function Muted({ children }: { children: ReactNode }) {
  const t = useTheme();
  return <Text style={{ fontSize: 15, lineHeight: 21, color: t.muted }}>{children}</Text>;
}

type Tone = "ink" | "rust" | "moss" | "ghost";

export function Button({
  label,
  onPress,
  tone = "ink",
  disabled,
  busy,
}: {
  label: string;
  onPress: () => void;
  tone?: Tone;
  disabled?: boolean;
  busy?: boolean;
}) {
  const t = useTheme();
  const bg = tone === "ghost" ? "transparent" : t[tone];
  const fg = tone === "ghost" ? t.ink : t.onAccent;
  return (
    <Pressable
      accessibilityRole="button"
      accessibilityState={{ disabled: !!disabled || !!busy }}
      disabled={disabled || busy}
      onPress={onPress}
      style={({ pressed }) => [
        styles.button,
        {
          backgroundColor: bg,
          borderColor: tone === "ghost" ? t.line : bg,
          opacity: disabled ? 0.5 : 1,
          transform: [{ translateY: pressed ? 2 : 0 }],
          borderBottomWidth: pressed || tone === "ghost" ? 1 : 3,
        },
      ]}
    >
      {busy ? (
        <ActivityIndicator color={fg} />
      ) : (
        <Text style={[styles.buttonText, { color: fg }]}>{label}</Text>
      )}
    </Pressable>
  );
}

export function Loading() {
  const t = useTheme();
  return (
    <View style={styles.center}>
      <ActivityIndicator color={t.ink} size="large" />
    </View>
  );
}

export function ErrorText({ message, onRetry }: { message: string; onRetry?: () => void }) {
  const t = useTheme();
  return (
    <Card style={{ backgroundColor: t.rustSoft, borderColor: t.rust, gap: 10 }}>
      <Text style={{ color: t.rust, fontSize: 16 }}>{message}</Text>
      {onRetry && <Button label="Réessayer" tone="ghost" onPress={onRetry} />}
    </Card>
  );
}

/** Barre de progression fine (objectif du jour, cours). */
export function Progress({ value, color }: { value: number; color?: string }) {
  const t = useTheme();
  const width = `${Math.round(Math.max(0, Math.min(1, value)) * 100)}%` as const;
  return (
    <View style={[styles.track, { backgroundColor: t.line }]}>
      <View style={[styles.fill, { width, backgroundColor: color ?? t.moss }]} />
    </View>
  );
}

const styles = StyleSheet.create({
  screen: { padding: 18, gap: 16, paddingBottom: 48 },
  card: { borderWidth: 1, borderRadius: 16, padding: 16, gap: 8 },
  button: {
    minHeight: 50,
    borderRadius: 14,
    borderWidth: 1,
    paddingHorizontal: 18,
    alignItems: "center",
    justifyContent: "center",
  },
  buttonText: { fontSize: 17, fontWeight: "700" },
  center: { flex: 1, alignItems: "center", justifyContent: "center", padding: 32 },
  track: { height: 8, borderRadius: 4, overflow: "hidden" },
  fill: { height: 8, borderRadius: 4 },
});
