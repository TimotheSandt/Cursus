import { describe, expect, it } from "vitest";
import { cityLabel, countryName, localTime, parseGoal, utcOffset, zoneHint } from "./timezones";

const chicoutimi = { city: "Chicoutimi", country: "CA", timezone: "America/Toronto", reference: "Montréal" };
const winter = new Date("2026-12-19T23:15:00Z");

describe("timezones", () => {
  it("accepte un objectif libre au-delà de 200", () => {
    expect(parseGoal("750")).toBe(750);
    expect(parseGoal(" 1 ")).toBe(1);
    expect(parseGoal("100000")).toBe(100_000);
    for (const bad of ["0", "-5", "12.5", "abc", "", "100001"]) expect(parseGoal(bad)).toBeNull();
  });

  it("montre la ville, son pays et la grande ville à la même heure", () => {
    expect(countryName("CA")).toBe("Canada");
    expect(cityLabel(chicoutimi)).toBe("Chicoutimi, Canada");
    expect(zoneHint(chicoutimi, winter)).toBe("même heure que Montréal · UTC−5");
    expect(zoneHint({ ...chicoutimi, city: "Toronto", reference: null }, winter)).toBe("UTC−5");
  });

  it("donne le décalage et l'heure locale, sans planter sur un fuseau inconnu", () => {
    expect(utcOffset("Europe/Paris", winter)).toBe("UTC+1");
    expect(localTime("Europe/Paris", winter)).toBe("00:15");
    expect(utcOffset("Mars/Base", winter)).toBe("");
    expect(localTime("Mars/Base", winter)).toBe("");
  });
});
