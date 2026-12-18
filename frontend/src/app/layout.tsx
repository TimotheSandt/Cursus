import type { Metadata } from "next";
import { Caveat, Fraunces, JetBrains_Mono, Newsreader, Plus_Jakarta_Sans } from "next/font/google";
import { Suspense } from "react";
import { AuthProvider } from "@/components/AuthProvider";
import "./globals.css";

// Style « Carnet lumineux » (maquette M00) : titres, lecture, interface, notes en marge, code.
const display = Fraunces({ variable: "--font-fraunces", subsets: ["latin"] });
const reading = Newsreader({ variable: "--font-newsreader", subsets: ["latin"] });
const ui = Plus_Jakarta_Sans({ variable: "--font-jakarta", subsets: ["latin"] });
const hand = Caveat({ variable: "--font-caveat", subsets: ["latin"] });
const mono = JetBrains_Mono({ variable: "--font-jetbrains", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Cursus",
  description: "Ton carnet d'explorateur : des cours interactifs générés par IA",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="fr"
      className={`${display.variable} ${reading.variable} ${ui.variable} ${hand.variable} ${mono.variable} h-full antialiased`}
    >
      <body className="flex min-h-full flex-col">
        <Suspense fallback={null}>
          <AuthProvider>{children}</AuthProvider>
        </Suspense>
      </body>
    </html>
  );
}
