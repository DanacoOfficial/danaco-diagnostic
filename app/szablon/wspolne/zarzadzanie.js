import { app } from "./stale.js";
import { h } from "./drzewo-dom.js";
import { OPISY } from "./opisy.js";
import { komunikat, pustyKomunikat } from "../komponenty/komunikat/komunikat.js";
import { dziennikKontenera, pobierzDziennikKontenera, pobierzMontowania } from "../komponenty/kontenery/kontenery.js";
import { KONTEKSTY_ZARZADZANIA, ODCZYTY_OBSZAROW, ODCZYTY_PIERWSZE } from "./rejestry-zarzadzania.js";
import { zapytaniePlikow } from "../komponenty/eksplorator/eksplorator.js";
import { odswiezWidok } from "./rysowanie-widoku.js";
import { dataGodzina, godzina, pobierz, tekstLub } from "./formatowanie.js";
import { wylaczony } from "./serwery.js";

/* ---------- Zarządzanie serwerem: wspólne ---------- */
const ODSWIEZANIE_ZARZADZANIA_MS = 60000;

export const LIMIT_ZARZADZANIA_MS = 100000;

export function wpisZarzadzania(klucz) {
  if (!app.zarzadzanie[klucz]) app.zarzadzanie[klucz] = { dane: null, blad: null, trwa: false, pobrano: 0 };
  return app.zarzadzanie[klucz];
}

export function formularzZarzadzania(klucz, poczatkowy) {
  if (!app.formularze[klucz]) app.formularze[klucz] = Object.assign({}, poczatkowy);
  return app.formularze[klucz];
}

export async function pobierzOdczytZarzadzania(serwer, odczyt, parametry, klucz) {
  const w = wpisZarzadzania(klucz);
  if (w.trwa) return w;
  w.trwa = true;
  const r = await zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer, odczyt, parametry: parametry || {} }, LIMIT_ZARZADZANIA_MS);
  w.trwa = false;
  w.pobrano = Date.now();
  if (r.ok) { w.dane = r.dane; w.blad = null; } else w.blad = r.blad || "Nie udało się pobrać danych z serwera.";
  odswiezWidok();
  return w;
}

export function pobierzObszarZarzadzania(t, wymus) {
  if (!t || !app.sesja || app.tryb !== "na-zywo" || !app.adres) return;
  /* Wyłączony serwer nie ma czego odczytać: widok mówi o tym sam, a zapytanie kończyło się 404 i czerwonym błędem w konsoli. */
  if (wylaczony(pobierz(app.stan, "serwery", t.serwer))) return;
  if (t.widok === "kontener") {
    if (dziennikKontenera(t.serwer, t.id).w.pobrano === 0) pobierzDziennikKontenera(t.serwer, t.id);
    const montowania = wpisZarzadzania(t.serwer + "|kontenery-montowania");
    if (montowania.pobrano === 0 && !montowania.trwa) pobierzMontowania(t.serwer);
    return;
  }
  if (t.widok !== "obszar") return;
  const odczyt = ODCZYTY_OBSZAROW[t.obszar];
  if (odczyt) {
    const klucz = t.serwer + "|" + odczyt;
    const w = wpisZarzadzania(klucz);
    if (!w.trwa && (wymus || Date.now() - w.pobrano >= ODSWIEZANIE_ZARZADZANIA_MS)) pobierzOdczytZarzadzania(t.serwer, odczyt, {}, klucz);
    return;
  }
  const poczatkowy = ODCZYTY_PIERWSZE[t.obszar];
  if (poczatkowy && wpisZarzadzania(t.serwer + "|" + t.obszar).pobrano === 0 && !wpisZarzadzania(t.serwer + "|" + t.obszar).trwa) poczatkowy(t.serwer);
}

/* Akapit „trwa pobieranie” w obszarach zarządzania i w widokach Danaco Config: jedna implementacja (`ladowanie` z `elementy-config.js` ją woła). */
export function ladowanieZarzadzania(tekst, klucz) {
  return h("p", { klasa: "ladowanie", rola: "status", klucz }, h("span", { klasa: "ladowanie-kolko" }), tekst);
}

/* Przycisk „Spróbuj ponownie” pod komunikatem o nieudanym pobraniu danych z serwera; `onclick` robi ponowne pobranie. */
export function przyciskPonow(onclick, klucz) {
  return h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", klucz, opis: OPISY.zarzadzanie.przyciski.ponow, onclick }, "Spróbuj ponownie");
}

/* ---------- Dziennik w obszarach zarządzania: jeden blok i jeden format wiersza dla usługi, kontenera i przebiegu zadania ---------- */
const ZNACZNIKI_POZIOMU_DZIENNIKA = { blad: "[błąd] ", uwaga: "[uwaga] " };

/* Czas wpisu: data i godzina z sekundami, z „dziś” i „wczoraj” jak w reszcie strony (dziennik kontenera sięga kilku dni wstecz). */
function czasWpisuDziennika(iso) {
  const data = dataGodzina(iso);
  const sekundy = godzina(iso, true);
  if (!data || !sekundy) return "—";
  return data.endsWith(sekundy.slice(0, 5)) ? data.slice(0, -5) + sekundy : data;
}

/* Przewijany blok z wierszami dziennika, dla czytnika ekranu region. Wpis: `{ czas, poziom, tekst, znacznik }`; `poziom` (`blad` albo `uwaga`) nadaje kolor i znacznik
   „[błąd]”/„[uwaga]”, a `znacznik` zastępuje domyślny (np. „[błędy] ” dla strumienia błędów kontenera). `o`: `klucz` bloku i `etykieta` regionu. */
export function dziennikZadania(wpisy, o) {
  return h("pre", { klasa: "blok-polecenia dziennik-zadania", tabindex: "0", rola: "region", etykieta: o.etykieta, klucz: o.klucz },
    wpisy.map((x, i) => h("span", {
      klasa: ["dziennik-zadania-wiersz", x.poziom === "blad" && "tekst-krytyczne", x.poziom === "uwaga" && "tekst-uwaga"], klucz: o.klucz + "|" + i,
    }, czasWpisuDziennika(x.czas) + "  " + (x.znacznik === undefined ? ZNACZNIKI_POZIOMU_DZIENNIKA[x.poziom] || "" : x.znacznik) + tekstLub(x.tekst, ""))));
}

export function wstepZarzadzania(ctx, odczyt, teksty) {
  const w = wpisZarzadzania(ctx.nazwa + "|" + odczyt);
  if (app.tryb !== "na-zywo") return { w, wstep: pustyKomunikat(teksty.bezPolaczenia, "info") };
  if (!w.dane) {
    const ponow = przyciskPonow(() => { if (teksty.ponow) teksty.ponow(); else pobierzObszarZarzadzania(app.trasa, true); odswiezWidok(); });
    return { w, wstep: w.blad ? komunikat("uwaga", w.blad, ponow) : ladowanieZarzadzania(teksty.ladowanie, "zarz|ladowanie|" + odczyt) };
  }
  return { w, wstep: w.blad ? komunikat("uwaga", w.blad + " Pokazuję dane sprzed chwili.") : null };
}

export function kontekstZarzadzania(akcja, serwer, cel, kicker, fakty) {
  return Object.assign({ serwer, akcja, cel: cel || {}, kicker, tytulSukcesu: "Gotowe", tytulBledu: "Nie wykonano", fakty: fakty || [["Serwer", serwer]], ostrzezenia: [] }, KONTEKSTY_ZARZADZANIA[akcja]);
}

export function poleTekstowe(o) {
  const idPola = "zarz-" + o.klucz.replace(/[^a-z0-9-]/gi, "-");
  return h("div", { klasa: "pole", klucz: "zarz|pole|" + o.klucz },
    h("label", { for: idPola }, o.etykieta),
    h("input", {
      id: idPola, type: o.typ || "text", list: o.lista || null, klucz: "zarz|wejscie|" + o.klucz, wartosc: o.wartosc, autocomplete: "off", autocapitalize: "off", spellcheck: "false",
      inputmode: o.tryb || null, "aria-describedby": o.podpowiedz ? idPola + "-opis" : null, opis: o.opis, maxlength: o.maks || null,
      oninput: (e) => o.zmiana(e.target.value),
    }),
    o.podpowiedz ? h("p", { klasa: "pole-podpowiedz", id: idPola + "-opis" }, o.podpowiedz) : null);
}

export function poleWyboru(o) {
  const idPola = "zarz-" + o.klucz.replace(/[^a-z0-9-]/gi, "-");
  return h("div", { klasa: "pole", klucz: "zarz|pole|" + o.klucz },
    h("label", { for: idPola }, o.etykieta),
    h("select", { id: idPola, klucz: "zarz|wybor|" + o.klucz, opis: o.opis, onchange: (e) => o.zmiana(e.target.value) },
      o.opcje.map(([wartosc, tekst]) => h("option", { value: wartosc, selected: wartosc === o.wartosc ? true : null, klucz: "zarz|opcja|" + o.klucz + "|" + wartosc }, tekst))));
}
