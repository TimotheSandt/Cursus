import { describe, expect, it } from "vitest";
import { branchState, layoutTree, shownBranches, type TreeSpec } from "./pathTree";

const branch = (key: string, extra: Partial<TreeSpec> = {}): TreeSpec => ({
  key,
  items: [{ state: "open" }, { state: "open" }],
  branches: [],
  ...extra,
});
const trunk = (...branches: TreeSpec[]): TreeSpec => ({
  key: "",
  items: [{ state: "done" }, { state: "done" }],
  branches,
});
const many = (extra: Record<string, Partial<TreeSpec>> = {}) =>
  ["a", "b", "c", "d", "e"].map((k) => branch(k, extra[k]));
const round = (n: number) => Math.round(n * 10) / 10;
const keys = (specs: { key: string }[]) => specs.map((s) => s.key);

describe("shownBranches", () => {
  it("montre tout ce qui tient", () => {
    expect(keys(shownBranches([branch("a"), branch("b")], 3, []))).toEqual(["a", "b"]);
  });

  it("trop de branches : rien n'est déplié d'office, puis la branche suivie et celles ouvertes", () => {
    expect(shownBranches(many(), 3, [])).toEqual([]);
    const chosen = many({ d: { started: true, chosen: true } });
    expect(keys(shownBranches(chosen, 3, []))).toEqual(["d"]);
    expect(keys(shownBranches(chosen, 3, ["a"]))).toEqual(["a", "d"]);
    // Une seule place (téléphone) : la dernière ouverte passe devant.
    expect(keys(shownBranches(chosen, 2, ["a", "b"]))).toEqual(["b"]);
  });
});

describe("layoutTree", () => {
  const from = (p: { x: number; y: number }) => `M${p.x} ${p.y}C`;

  it("fait partir les deux branches du dernier nœud du tronc", () => {
    const done = branch("a", { items: [{ state: "done" }], started: true });
    const t = layoutTree(trunk(done, branch("b")), 720);
    const starts = t.segments.filter((s) => s.d.startsWith(from(t.nodes[""][1])));
    expect(starts.map((s) => s.walked)).toEqual([true, false]);
    expect(starts[0].d.endsWith(` ${t.nodes.a[0].x} ${t.nodes.a[0].y}`)).toBe(true);
    expect(t.names.map((n) => n.key)).toEqual(["a", "b"]);
    expect([t.starts, t.others]).toEqual([[], []]);
  });

  it("garde un tracé qui oscille, même sur une branche", () => {
    const long = branch("a", { items: Array(5).fill({ state: "open" }) });
    const t = layoutTree(trunk(long, branch("b")), 720);
    const xs = t.nodes.a.map((p) => p.x);
    expect(new Set(xs).size).toBe(3);
    for (const s of t.segments) expect(s.d).toContain("C");
  });

  it("trop de branches : seulement les départs, en éventail ou le long du trait", () => {
    const wide = layoutTree(trunk(...many()), 720);
    expect(keys(wide.starts)).toEqual(["a", "b", "c", "d", "e"]);
    expect(wide.starts.every((s) => s.below)).toBe(true);
    expect(Object.keys(wide.nodes)).toEqual([""]);
    const phone = layoutTree(trunk(...many()), 342);
    expect(phone.starts.every((s) => !s.below)).toBe(true);
    expect(new Set(phone.starts.map((s) => s.y)).size).toBe(5);
  });

  it("range les autres sur le côté une fois la branche choisie, et les rouvre", () => {
    const tree = trunk(...many({ b: { started: true, chosen: true } }));
    const t = layoutTree(tree, 720);
    expect(t.others.map((o) => o.keys)).toEqual([["a", "c", "d", "e"]]);
    expect(Object.keys(t.nodes)).toEqual(["", "b"]);
    const open = layoutTree(tree, 720, { opened: [], listed: [""] });
    expect(keys(open.starts)).toEqual(["a", "c", "d", "e"]);
    expect(open.others).toEqual([]);
    // La branche suivie passe sous la liste.
    expect(open.nodes.b[0].y).toBeGreaterThan(open.starts[3].y);
  });

  it("une branche peut se séparer à son tour, chaque séparation se replie à part", () => {
    const small = trunk(branch("a"), branch("b", { branches: [branch("b1"), branch("b2")] }));
    expect(Object.keys(layoutTree(small, 720).nodes).sort()).toEqual(["", "a", "b", "b1", "b2"]);
    // Plus étroit : une séparation à la fois.
    expect(keys(layoutTree(small, 342).starts)).toEqual(["a", "b"]);
    const opened = layoutTree(small, 342, { opened: ["b"], listed: [] });
    expect(Object.keys(opened.nodes).sort()).toEqual(["", "b", "b1", "b2"]);
    expect(opened.others.map((o) => o.keys)).toEqual([["a"]]);
    const next = ["b1", "b2", "b3", "b4"].map((k) => branch(k));
    const big = trunk(...many({ b: { started: true, chosen: true, branches: next } }));
    const t = layoutTree(big, 720);
    expect(t.others.map((o) => o.fork)).toEqual([""]);
    expect(keys(t.starts)).toEqual(["b1", "b2", "b3", "b4"]);
  });

  it("rejoint la suite commune, sous la plus longue branche", () => {
    const t = layoutTree(trunk(branch("a"), branch("b", { items: [{ state: "open" }] })), 720, undefined, [
      { state: "lock" },
    ]);
    const end = t.nodes.tail[0];
    expect(t.segments.filter((s) => s.d.endsWith(` ${round(end.x)} ${round(end.y)}`))).toHaveLength(2);
    expect(end.y).toBeGreaterThan(t.nodes.a[1].y);
  });

  it("reste dans la largeur donnée, de 280 à 900 pixels", () => {
    const next = ["b1", "b2", "b3", "b4"].map((k) => branch(k));
    const trees = [
      trunk(branch("a"), branch("b")),
      trunk(branch("a"), branch("b", { branches: next.slice(0, 2) })),
      trunk(...many({ b: { started: true, chosen: true, branches: next }, c: { started: true } })),
    ];
    for (const width of [280, 342, 480, 640, 900])
      for (const tree of trees)
        for (const listed of [[], ["", "b"]]) {
          const t = layoutTree(tree, width, { opened: [], listed });
          for (const p of [...Object.values(t.nodes).flat(), ...t.starts, ...t.others]) {
            const [left, right] = p.below
              ? [p.x - p.labelWidth / 2, p.x + p.labelWidth / 2]
              : [p.x - 28, p.x + 40 + p.labelWidth];
            expect(left).toBeGreaterThanOrEqual(-10);
            expect(right, `${width} ${JSON.stringify(p)}`).toBeLessThanOrEqual(width + 10);
          }
        }
  });
});

describe("branchState", () => {
  it("résume une branche repliée en un nœud", () => {
    expect(branchState(branch("a", { items: [{ state: "done" }], started: true }))).toBe("done");
    expect(branchState(branch("a", { started: true }))).toBe("now");
    expect(branchState(branch("a"))).toBe("open");
    expect(branchState(branch("a", { items: [{ state: "lock" }] }))).toBe("lock");
  });
});
