import { tablica } from "../../wspolne/formatowanie.js";
import { wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { trescObszaruZPakietu } from "../../wspolne/pakiet-na-zadanie.js";

/* ---------- Danaco Too w programie głównym: ocena kafla z ostatnio pobranego stanu; widok obszaru (danaco-too.js) jest w pakiecie na żądanie „obszary”. ---------- */
const SERWER_OCENY_TOO = "danaco-server";
const STAN_OCENY_TOO = "/api/danaco-too/stan";

export function ocenaObszaruDanacoToo(ctx) {
  if (ctx.nazwa !== SERWER_OCENY_TOO) return { poziom: "neutralna", fakt: "Danaco Too działa na danaco-server" };
  const d = wpisZasobu(STAN_OCENY_TOO).dane;
  if (!d) return { poziom: "neutralna", fakt: "Otwórz, aby sprawdzić rdzeń Too" };
  const glowna = tablica(d.jednostki).find((j) => j.jednostka === "danaco-too.service");
  if (!d.zdrowie || !d.zdrowie.ok || !glowna || glowna.stan !== "active") return { poziom: "krytyczne", fakt: "Rdzeń Too nie odpowiada" };
  const konta = d.rdzen && d.rdzen.modelAccounts;
  if (konta && konta.mode === "zdegradowany") return { poziom: "uwaga", fakt: "Brak dostępnego konta modelu" };
  return { poziom: "ok", fakt: "Rdzeń " + (d.zdrowie.version || "") + ", wydanie " + ((d.wydania && d.wydania.wersja) || "—") };
}

export function trescDanacoTooLadowanie(ctx) { return trescObszaruZPakietu(ctx, "trescDanacoToo", "Danaco Too", "danaco-too"); }
