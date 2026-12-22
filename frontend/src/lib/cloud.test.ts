import { describe, expect, it } from "vitest";

import type { CloudJob, GpuFlavor, GpuModel } from "./api";
import { cloudBusy, formatEur, formatMinutes, gpuEstimate, gpuFits, gpuSessionOf } from "./cloud";

const job = (status: CloudJob["status"], extra: Partial<CloudJob> = {}) => ({ status, ...extra }) as CloudJob;

describe("cloud", () => {
  it("dit si une tâche est encore en route ou à valider", () => {
    expect(cloudBusy([job("done"), job("failed"), job("rejected"), job("expired")])).toBe(false);
    expect(cloudBusy([job("done"), job("running")])).toBe(true);
    expect(cloudBusy([job("proposed")])).toBe(true);
    expect(cloudBusy([job("stopping")])).toBe(true);
  });

  it("retrouve la session GPU d'une connexion", () => {
    const jobs = [
      job("done", { purpose: "gpu", connection_id: 3 }),
      job("creating", { purpose: "gpu", connection_id: 3, id: 9 }),
      job("running", { purpose: "gpu", connection_id: 4 }),
    ];
    expect(gpuSessionOf(jobs, 3)?.id).toBe(9);
    expect(gpuSessionOf(jobs, 5)).toBeUndefined();
  });

  it("compte le démarrage d'une session GPU", () => {
    expect(gpuEstimate(2, 2.8)).toBeCloseTo(7);
    expect(gpuEstimate(1, 2.8, 15)).toBeCloseTo(3.5);
  });

  it("dit si un GPU peut porter le modèle", () => {
    const h100 = { vram_gb: 80 } as GpuFlavor;
    expect(gpuFits(h100, { need_gb: 79 } as GpuModel)).toBe(true);
    expect(gpuFits(h100, { need_gb: 81 } as GpuModel)).toBe(false);
    expect(gpuFits(h100, undefined)).toBe(true);
  });

  it("affiche durées et petites sommes", () => {
    expect(formatMinutes(25)).toBe("25 min");
    expect(formatMinutes(80)).toBe("1 h 20");
    expect(formatMinutes(120)).toBe("2 h");
    expect(formatEur(0.0128)).toBe("0,013 € HT");
    expect(formatEur(1.5)).toBe("1,50 € HT");
    expect(formatEur(0)).toBe("0,00 € HT");
  });
});
