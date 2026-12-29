import path from "node:path";
import { defineConfig } from "vitest/config";

// Tests des fonctions pures de l'app (src/lib), sans React Native.
export default defineConfig({
  resolve: {
    alias: {
      "@shared": path.resolve(import.meta.dirname, "../frontend/src/lib"),
      "@": path.resolve(import.meta.dirname, "src"),
    },
  },
  test: { include: ["src/**/*.test.ts"] },
});
