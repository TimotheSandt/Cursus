import { describe, expect, it } from "vitest";

import type { CloudJob } from "./api";
import { cloudBusy, formatEur } from "./cloud";

const job = (status: CloudJob["status"]) => ({ status }) as CloudJob;

describe("cloud", () => {
  it("dit si une tâche est encore en route", () => {
    expect(cloudBusy([job("done"), job("failed")])).toBe(false);
    expect(cloudBusy([job("done"), job("running")])).toBe(true);
    expect(cloudBusy([job("pending")])).toBe(true);
  });

  it("affiche les petites sommes en millièmes", () => {
    expect(formatEur(0.0128)).toBe("0,013 € HT");
    expect(formatEur(1.5)).toBe("1,50 € HT");
    expect(formatEur(0)).toBe("0,00 € HT");
  });
});
