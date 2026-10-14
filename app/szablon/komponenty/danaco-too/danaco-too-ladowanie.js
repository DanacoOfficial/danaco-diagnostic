import { h } from "../../wspolne/drzewo-dom.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { ladowanie, bladPobierania } from "../../wspolne/elementy-config.js";
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../wspolne/pakiet-na-zadanie.js";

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

export function trescDanacoTooLadowanie(ctx) {
  const api = pakietNaZadanieGotowy("obszary");
  if (api) return api.trescDanacoToo(ctx);
  zaladujPakietNaZadanie("obszary");
  const blad = pakietNaZadanieBlad("obszary");
  return { tresc: [blad ? bladPobierania("Nie udało się wczytać obszaru Danaco Too: " + blad, () => ponowPakietNaZadanie("obszary"), "danaco-too|pakiet-blad")
    : h("div", { klucz: "danaco-too|pakiet" }, ladowanie("Wczytuję obszar Danaco Too…", "danaco-too|pakiet-ladowanie"))] };
}
