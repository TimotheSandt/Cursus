import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Image Docker légère : seuls les fichiers utilisés par le serveur (voir Dockerfile).
  output: "standalone",
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
