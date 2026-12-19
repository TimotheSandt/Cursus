import { describe, expect, it } from "vitest";
import type { NotionState } from "./api";
import { masteryCounts, notionLabel, previewNotions } from "./notions";

describe("notions", () => {
  it("retire les renvois aux sources", () => {
    expect(notionLabel("Installer avec install.sh [S1]")).toBe("Installer avec install.sh");
    expect(notionLabel("Une scène [S4] [S2]")).toBe("Une scène");
    expect(notionLabel("Vulkan [S1, S3]")).toBe("Vulkan");
    expect(notionLabel("Tableau [i]")).toBe("Tableau [i]");
  });

  it("compte les notions par maîtrise", () => {
    const states: NotionState[] = [
      { notion: "a", mastery: "maitrise" },
      { notion: "b", mastery: "a_venir" },
      { notion: "c", mastery: "a_venir" },
    ];
    expect(masteryCounts(states)).toEqual({ maitrise: 1, competent: 0, decouverte: 0, a_venir: 2 });
  });

  it("montre d'abord les notions en cours d'apprentissage, dans l'ordre du cours", () => {
    const states: NotionState[] = [
      { notion: "a", mastery: "maitrise" },
      { notion: "b", mastery: "a_venir" },
      { notion: "c", mastery: "decouverte" },
      { notion: "d", mastery: "competent" },
      { notion: "e", mastery: "a_venir" },
    ];
    expect(previewNotions(states, 4).map((s) => s.notion)).toEqual(["c", "d", "b", "e"]);
  });
});
