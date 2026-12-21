import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createAutoSaver, saveStatusText, type SaveStatus } from "./autosave";

describe("createAutoSaver", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("n'enregistre que la dernière valeur tapée pendant le délai", async () => {
    const saved: number[] = [];
    const statuses: SaveStatus[] = [];
    const save = async (v: number) => {
      saved.push(v);
      return true;
    };
    const saver = createAutoSaver<number>((s) => statuses.push(s));
    saver.schedule(1, save, 500);
    saver.schedule(2, save, 500);
    await vi.advanceTimersByTimeAsync(499);
    expect(saved).toEqual([]);
    await vi.advanceTimersByTimeAsync(1);
    expect(saved).toEqual([2]);
    expect(statuses.at(-1)).toBe("saved");
  });

  it("ne double jamais un enregistrement en cours : la valeur suivante part après", async () => {
    const saved: number[] = [];
    let release: () => void = () => {};
    const save = (v: number) =>
      new Promise<boolean>((resolve) => {
        saved.push(v);
        release = () => resolve(true);
      });
    const saver = createAutoSaver<number>(() => {});
    saver.schedule(1, save);
    await vi.advanceTimersByTimeAsync(0);
    saver.schedule(2, save);
    await vi.advanceTimersByTimeAsync(0);
    expect(saved).toEqual([1]);
    release();
    await vi.advanceTimersByTimeAsync(0);
    expect(saved).toEqual([1, 2]);
  });

  it("signale un échec, et n'enregistre plus rien après cancel", async () => {
    const statuses: SaveStatus[] = [];
    const save = vi.fn(async () => false);
    const saver = createAutoSaver<number>((s) => statuses.push(s));
    saver.schedule(1, save);
    await vi.advanceTimersByTimeAsync(0);
    expect(statuses.at(-1)).toBe("error");
    saver.schedule(2, save, 100);
    saver.cancel();
    await vi.advanceTimersByTimeAsync(200);
    expect(save).toHaveBeenCalledTimes(1);
  });

  it("flushNow envoie tout de suite la valeur qui attend son délai", async () => {
    const save = vi.fn(async () => true);
    const saver = createAutoSaver<number>(() => {});
    saver.schedule(7, save, 700);
    saver.flushNow();
    await vi.advanceTimersByTimeAsync(0);
    expect(save).toHaveBeenCalledWith(7);
    await vi.advanceTimersByTimeAsync(1000);
    expect(save).toHaveBeenCalledTimes(1);
  });

  it("donne un texte pour chaque état", () => {
    expect(saveStatusText("saving")).toBe("Enregistrement…");
    expect(saveStatusText("saved")).toBe("✓ Enregistré");
    expect(saveStatusText("error")).toBe("⚠️ Pas enregistré");
  });
});
