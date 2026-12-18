import { describe, expect, it } from "vitest";
import type { CourseSource, SourceTier } from "./api";
import { FOLDED_FROM, sourceUsage, splitSources } from "./sources";

const src = (key: string, tier: SourceTier = "autre"): CourseSource => ({
  key,
  kind: "paper",
  title: key,
  url: null,
  paper: null,
  tier,
  note: null,
  base: false,
  cited_in: [],
  suggested_in: [],
  reasons: [],
});
const keys = (list: CourseSource[]) => list.map((s) => s.key);

describe("sources", () => {
  it("shows essentials then gems first, and folds the others when there are many", () => {
    const others = Array.from({ length: FOLDED_FROM }, (_, i) => src(`o${i}`));
    const { shown, folded } = splitSources([src("g", "pepite"), src("e", "essentielle"), ...others]);
    expect(keys(shown)).toEqual(["e", "g"]);
    expect(keys(folded)).toEqual(keys(others));
  });

  it("keeps everything visible when there are few others", () => {
    const { shown, folded } = splitSources([src("e", "essentielle"), src("a"), src("b")]);
    expect(keys(shown)).toEqual(["e", "a", "b"]);
    expect(folded).toEqual([]);
  });

  it("shows the first ones when nothing is ranked", () => {
    const list = ["a", "b", "c", "d", "e"].map((k) => src(k));
    const { shown, folded } = splitSources(list);
    expect(keys(shown)).toEqual(["a", "b", "c"]);
    expect(keys(folded)).toEqual(["d", "e"]);
  });

  it("describes how the course uses a source", () => {
    const s = {
      ...src("x"),
      base: true,
      cited_in: [
        { id: 1, title: "A" },
        { id: 2, title: "B" },
      ],
    };
    expect(sourceUsage(s)).toBe("base du cours · citée dans 2 leçons");
    expect(sourceUsage({ ...src("y"), suggested_in: [{ id: 3, title: "C" }] })).toBe("proposée dans 1 leçon");
  });
});
