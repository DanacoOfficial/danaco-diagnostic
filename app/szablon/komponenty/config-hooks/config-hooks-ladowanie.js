import { app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";
import { serweryRaportu } from "../../wspolne/config-model.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { kontekstZapisuZasobu } from "../../wspolne/config-zasoby-akcje.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi, otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { widokRoznic } from "../roznice/roznice.js";

/* ---------- Karta „Hooki”: ładowanie na żądanie. Kod karty (moduły config-hooks.js i config-hooks-data.js oraz arkusz) nie jest częścią strony głównej:
   usługa składa go w pakiet `/config-hooks.js`, a strona pobiera go przy pierwszym wejściu na kartę i wstawia jako skrypt o dokładnie tej treści
   (polityka treści zna jego skrót). Pakiet dostaje od strony obiekt `api` z funkcjami, które importuje z reszty programu. ---------- */
function hooksApi() {
  return {
    app, h, tablica, zadanieJson, serweryRaportu, pobierzZasob, podgladZasobu, wpisZasobu, kontekstZapisuZasobu, bladPobierania, ladowanie, odswiezWidok, wylogujLokalnie,
    blok, komunikat, KOMUNIKATY_BLEDOW, bladZOdpowiedzi, otworzOknoAkcji, plakietka, widokRoznic,
  };
}

const hooksLoader = { module: null, loading: false, error: null };

async function hooksLoadPackage() {
  hooksLoader.loading = true;
  hooksLoader.error = null;
  try {
    const odp = await fetch(app.adres + "/config-hooks.js", { credentials: "omit", referrerPolicy: "no-referrer", cache: "no-cache" });
    if (!odp.ok) throw new Error("Usługa odpowiedziała kodem " + odp.status + ".");
    const skrypt = document.createElement("script");
    skrypt.textContent = await odp.text();
    document.head.appendChild(skrypt);
    if (typeof window.DanacoConfigHooks !== "function") throw new Error("Pakiet karty nie został wykonany (polityka treści odrzuciła skrypt).");
    hooksLoader.module = window.DanacoConfigHooks(hooksApi());
  } catch (blad) {
    hooksLoader.error = blad && blad.message ? blad.message : "Nie udało się pobrać pakietu karty.";
  }
  hooksLoader.loading = false;
  odswiezWidok();
}

export function hooksCardContent(raport) {
  if (hooksLoader.module) return hooksLoader.module.hooksContent(raport);
  if (!hooksLoader.loading && !hooksLoader.error) hooksLoadPackage();
  if (hooksLoader.error) {
    return [bladPobierania("Nie udało się wczytać karty Hooki: " + hooksLoader.error, () => { hooksLoader.error = null; odswiezWidok(); }, "hooks|pakiet-blad")];
  }
  return [h("div", { klucz: "hooks|pakiet" }, ladowanie("Wczytuję kartę Hooki…", "hooks|pakiet-ladowanie"))];
}
