import { describe, expect, it } from "vitest";
import { repairMermaid } from "./mermaid";

describe("repairMermaid", () => {
  it("remplace les guillemets échappés à l'anglaise par #quot;", () => {
    const src = 'flowchart LR\n  M -->|"game.run(\\"menu\\")"| A';
    expect(repairMermaid(src)).toBe('flowchart LR\n  M -->|"game.run(#quot;menu#quot;)"| A');
  });

  it("laisse intact un diagramme correct", () => {
    const src = 'flowchart LR\n  M["main.cpp<br/>Game"] --> S["scenes.cpp"]';
    expect(repairMermaid(src)).toBe(src);
  });
});
