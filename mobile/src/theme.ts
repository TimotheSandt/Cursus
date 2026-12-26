/** Couleurs du style « Carnet lumineux » du site (frontend/src/app/globals.css), clair et nuit. */

import { DarkTheme, DefaultTheme } from "expo-router";
import { useColorScheme } from "react-native";

const light = {
  paper: "#f6f1e6",
  card: "#faf6ee",
  line: "#ddd3bf",
  ink: "#1f3a5f",
  text: "#22201c",
  muted: "#5f574c",
  rust: "#b4532a",
  rustSoft: "#fbf1eb",
  moss: "#4d7a3e",
  mossSoft: "#f1f6ec",
  sun: "#d19f1c",
  sunSoft: "#fdf8e8",
  onAccent: "#ffffff",
};

const dark: typeof light = {
  paper: "#171512",
  card: "#22201c",
  line: "#4a443b",
  ink: "#8ea6c6",
  text: "#efe7d6",
  muted: "#a89f8e",
  rust: "#d4875f",
  rustSoft: "#331609",
  moss: "#8fb27a",
  mossSoft: "#162413",
  sun: "#e8b730",
  sunSoft: "#2a1f02",
  onAccent: "#171512",
};

export type Palette = typeof light;

export function useTheme(): Palette {
  return useColorScheme() === "dark" ? dark : light;
}

export const fonts = {
  serif: "serif",
  mono: "monospace",
};

/** Thème de la navigation (en-têtes, barre d'onglets, bordures) aux couleurs du carnet. */
export function useNavigationTheme() {
  const dark = useColorScheme() === "dark";
  const t = useTheme();
  const base = dark ? DarkTheme : DefaultTheme;
  return {
    ...base,
    colors: {
      ...base.colors,
      primary: t.rust,
      background: t.paper,
      card: t.paper,
      text: t.ink,
      border: t.line,
      notification: t.rust,
    },
  };
}
