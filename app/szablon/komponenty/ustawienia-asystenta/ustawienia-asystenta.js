import { app } from "../../wspolne/stale.js";
import { dataGodzina, ilosc, pierwszaWielka, tablica, wiek, zakres } from "../../wspolne/formatowanie.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { uzgodnijZawartosc } from "../../wspolne/uzgadnianie.js";
import { adresMiejscaConfig } from "../../wspolne/trasy.js";
import { komunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { oglos, powiadom } from "../powiadomienie/powiadomienie.js";
import { KOMUNIKATY_BLEDOW } from "../okno-naprawy/okno-naprawy.js";
import {
  ASYST,
  ASYST_BLEDY,
  ASYST_DYKTOWANIE_MIN_B,
  ASYST_KROK_PRZESUNIECIA,
  ASYST_LIMITY,
  ASYST_SZEROKOSC,
  ASYST_ZALACZNIKI,
  asystBlad,
  asystBladMikrofonu,
  asystMikrofonMozliwy,
  asystMoznaWyslac,
  asystNowaRozmowa,
  asystOdswiezPrzyciskWyslij,
  asystPelnaSzerokosc,
  asystPlanujKontekst,
  asystPobierzStan,
  asystPolozenieBiezace,
  asystPrzelaczRozmoweGlosowa,
  asystPrzelaczSzczegolyPaska,
  asystPrzelaczZapisDuzy,
  asystPrzelaczTryb,
  asystPrzelaczWyciszenie,
  asystPrzerwijMowe,
  asystPrzesunOkno,
  asystPrzypnijWRogu,
  asystRozpoznaj,
  asystRysujRozmowe,
  asystRysujSterowanie,
  asystRysujSzczegolyPaska,
  asystRysujTranskrypcje,
  asystRysujWyborGlosu,
  asystSkroc,
  asystTypNagrania,
  asystUmiescOkno,
  asystUstawWidocznosc,
  asystWczytajGlosy,
  asystWiadomoscZHistorii,
  asystWybranyGlos,
  asystWyslij,
  asystZacznijPoGescie,
  asystZadanie,
  asystZakonczRozmoweGlosowa,
  asystZapamietajGlos,
  asystZapamietajRozmowe,
  asystZapiszUstawienia,
  asystZatrzymajOdpowiedz,
  asystZatrzymajRozmowe,
  asystZmienWidok,
  asystZwinPasek,
  zamaskujTekst,
} from "../asystent/asystent.js";
import { ASYST_GLOS } from "../../wspolne/asystent-stale.js";
import { PASEK_WIERZCH_OPIS, pasekWierzchDostepny, pasekWierzchPrzelacz, pasekWierzchZamknij } from "../pasek-wierzch/pasek-wierzch.js";

/* ---------- Ustawienia asystenta: okno z historią i pamięcią, głosem, mikrofonem, instrukcją systemową i podglądem modelu ---------- */
/* Historia, głos i instrukcja leżą na serwerze i obowiązują od następnego pytania; mikrofon dotyczy urządzenia, więc zostaje w tej przeglądarce. */
const USTAWIENIA_ASYSTENTA_DOMYSLNE = {
  pamietaj_rozmowy: true, retencja_dni: 30, maks_rozmow: 8, pamiec_modelu_dni: 30, glos: "", tempo: 1, czytaj_odpowiedzi: false, wypelniacz: true,
  koniec_po_ciszy_min: 0, pasek_na_wierzchu_automatycznie: true,
  glos_zdania_max: 4, glos_bez_sciezek: true, glos_bez_kodu: true, glos_bez_list: true, glos_szczegoly_na_prosbe: true,
};

const USTAWIENIA_ASYSTENTA_NAZWY = {
  pamietaj_rozmowy: "powrót do ostatniej rozmowy", retencja_dni: "czas przechowywania rozmów", maks_rozmow: "liczba zapamiętanych rozmów", pamiec_modelu_dni: "czas pamięci modelu",
  glos: "domyślny głos", tempo: "tempo mowy", czytaj_odpowiedzi: "czytanie odpowiedzi na pytania pisane", wypelniacz: "wypełniacz „Odpowiem za moment.”",
  koniec_po_ciszy_min: "koniec rozmowy głosowej", pasek_na_wierzchu_automatycznie: "samoczynny pasek na wierzchu",
  glos_zdania_max: "najdłuższa odpowiedź głosowa", glos_bez_sciezek: "bez ścieżek i poleceń", glos_bez_kodu: "bez kodu", glos_bez_list: "bez list i tabel",
  glos_szczegoly_na_prosbe: "szczegóły tylko na prośbę",
};

const USTAWIENIA_ASYSTENTA_ZAKLADKI = [["historia", "Historia i pamięć"], ["glos", "Głos"], ["mikrofon", "Mikrofon"], ["instrukcja", "Instrukcja"], ["model", "Model"], ["diagnoza", "Diagnoza"]];

const USTAWIENIA_ASYSTENTA_WYSILEK = { low: "niski", medium: "średni", high: "wysoki", xhigh: "bardzo wysoki", max: "najwyższy" };

const USTAWIENIA_ASYSTENTA_BRAK_POLACZENIA = "Brak połączenia z usługą diagnostyki. Sprawdź połączenie i spróbuj ponownie.";

const USTAWIENIA_ASYSTENTA_PROBKA = "Tak będę czytać odpowiedzi asystenta.";

const USTAWIENIA_ASYSTENTA_KLUCZ_MIKROFONU = "danaco-diagnostic-asystent-mikrofon";

/* Czułość 1–5 to próg poziomu mowy: 3 odpowiada dotychczasowemu progowi ASYST_GLOS.minProg; wyższa czułość słyszy cichszą mowę, ale też hałas. */
const USTAWIENIA_ASYSTENTA_PROGI_MOWY = [0.034, 0.025, ASYST_GLOS.minProg, 0.013, 0.009];

const USTAWIENIA_ASYSTENTA_NAZWY_CZULOSCI = ["bardzo niska", "niska", "średnia", "wysoka", "bardzo wysoka"];

const USTAWIENIA_ASYSTENTA_MIKROFON = { czulosc: 3, ciszaMs: ASYST_GLOS.koniecCiszyMs, ciszaMinMs: 600, ciszaMaksMs: 3000, urzadzenie: "" };

const USTAWIENIA_ASYSTENTA = {
  zakladka: "historia", zrodlo: null, laduje: false, blad: null, dane: null, rozmowy: null, bladRozmow: null, instrukcja: null, bladInstrukcji: null, szkic: null,
  bledyInstrukcji: [], konfliktInstrukcji: false, podglad: null, potwierdzenie: null, praca: null, komunikat: null, urzadzenia: null, mikrofon: null, odsluch: null, ostatniaCisza: 10,
  diagnoza: { laduje: false, serwer: null, blad: null, przegladarka: null, proba: null },
};

const oknoUstawienAsystenta = id("ustawienia-asystenta");

/* --- odczyty dla bloku asystenta --- */
export function ustawieniaAsystentaWartosc(nazwa) {
  const u = ASYST.stan && ASYST.stan.ustawienia;
  return u && Object.prototype.hasOwnProperty.call(u, nazwa) ? u[nazwa] : USTAWIENIA_ASYSTENTA_DOMYSLNE[nazwa];
}

export function ustawieniaAsystentaCzytajTekst() {
  return !!(ustawieniaAsystentaWartosc("czytaj_odpowiedzi") && ASYST.stan && ASYST.stan.mowa && ASYST.stan.mowa.synteza && !ASYST.glos.aktywna);
}

/* Ustawienia mikrofonu z tej przeglądarki; wynik jest trzymany w pamięci, bo pętla wykrywania mowy pyta o próg co 40 ms. */
export function ustawieniaAsystentaMikrofon() {
  if (!USTAWIENIA_ASYSTENTA.mikrofon) {
    const d = USTAWIENIA_ASYSTENTA_MIKROFON;
    let z = null;
    try { z = JSON.parse(window.localStorage.getItem(USTAWIENIA_ASYSTENTA_KLUCZ_MIKROFONU) || "null"); } catch (_) { z = null; }
    if (!z || typeof z !== "object") z = {};
    const czulosc = Number.isInteger(z.czulosc) && z.czulosc >= 1 && z.czulosc <= 5 ? z.czulosc : d.czulosc;
    const ciszaMs = Number.isFinite(z.ciszaMs) ? zakres(Math.round(z.ciszaMs / 100) * 100, d.ciszaMinMs, d.ciszaMaksMs) : d.ciszaMs;
    const urzadzenie = typeof z.urzadzenie === "string" && z.urzadzenie.length <= 200 ? z.urzadzenie : d.urzadzenie;
    USTAWIENIA_ASYSTENTA.mikrofon = { czulosc, ciszaMs, urzadzenie, prog: USTAWIENIA_ASYSTENTA_PROGI_MOWY[czulosc - 1] };
  }
  return USTAWIENIA_ASYSTENTA.mikrofon;
}

export function ustawieniaAsystentaAudio(podstawa) {
  const urzadzenie = ustawieniaAsystentaMikrofon().urzadzenie;
  return urzadzenie ? Object.assign({}, podstawa, { deviceId: { ideal: urzadzenie } }) : podstawa;
}

/* --- otwieranie, zamykanie i komunikacja z usługą --- */

/* zrodlo: element, na który wraca fokus po zamknięciu (pozycja menu albo panelu znika razem z nim, więc wołający podaje przycisk, który zostaje). */
export function ustawieniaAsystentaOtworz(zakladka, zrodlo) {
  if (!app.sesja) return;
  const u = USTAWIENIA_ASYSTENTA;
  if (!oknoUstawienAsystenta.open) u.zrodlo = zrodlo || document.activeElement;
  if (zakladka) u.zakladka = zakladka;
  u.potwierdzenie = null;
  u.komunikat = null;
  ustawieniaAsystentaRysuj();
  if (!oknoUstawienAsystenta.open) oknoUstawienAsystenta.showModal();
  const karta = oknoUstawienAsystenta.querySelector('[role="tab"][aria-selected="true"]');
  if (karta) karta.focus();
  ustawieniaAsystentaWczytaj();
}

function ustawieniaAsystentaZamknij() {
  if (oknoUstawienAsystenta.open) oknoUstawienAsystenta.close();
}

function ustawieniaAsystentaWczytaj() {
  const u = USTAWIENIA_ASYSTENTA;
  Promise.resolve(asystWczytajGlosy()).then(ustawieniaAsystentaRysuj);
  ustawieniaAsystentaWczytajUrzadzenia();
  ustawieniaAsystentaPobierzWidok();
  ustawieniaAsystentaPobierzRozmowy();
  if (u.szkic === null) ustawieniaAsystentaPobierzInstrukcje();
}

async function ustawieniaAsystentaPobierz(sciezka) {
  try {
    const odp = await asystZadanie(sciezka, undefined, { metoda: "GET" });
    return await ustawieniaAsystentaOdpowiedz(odp);
  } catch (_) {
    return { blad: USTAWIENIA_ASYSTENTA_BRAK_POLACZENIA };
  }
}

async function ustawieniaAsystentaWyslij(sciezka, cialo) {
  try {
    return await ustawieniaAsystentaOdpowiedz(await asystZadanie(sciezka, cialo));
  } catch (_) {
    return { blad: USTAWIENIA_ASYSTENTA_BRAK_POLACZENIA };
  }
}

async function ustawieniaAsystentaOdpowiedz(odp) {
  let dane = null;
  try { dane = await odp.json(); } catch (_) { dane = null; }
  if (odp.ok && dane && dane.ok === true) return { dane };
  const kod = dane && dane.kod;
  return { kod, bledy: dane && Array.isArray(dane.bledy) ? dane.bledy : null, blad: (dane && dane.komunikat) || KOMUNIKATY_BLEDOW[kod] || "Usługa nie wykonała zmiany. Spróbuj ponownie." };
}

async function ustawieniaAsystentaPobierzWidok() {
  const u = USTAWIENIA_ASYSTENTA;
  u.laduje = true;
  u.blad = null;
  ustawieniaAsystentaRysuj();
  const w = await ustawieniaAsystentaPobierz("/api/asystent/ustawienia");
  u.laduje = false;
  if (w.dane) {
    u.dane = w.dane;
    if (ASYST.stan) ASYST.stan.ustawienia = w.dane.ustawienia;
    if (w.dane.ustawienia.koniec_po_ciszy_min > 0) u.ostatniaCisza = w.dane.ustawienia.koniec_po_ciszy_min;
  } else {
    u.blad = w.blad;
  }
  ustawieniaAsystentaRysuj();
}

async function ustawieniaAsystentaPobierzRozmowy() {
  const u = USTAWIENIA_ASYSTENTA;
  u.bladRozmow = null;
  const w = await ustawieniaAsystentaPobierz("/api/asystent/rozmowy");
  if (w.dane) u.rozmowy = tablica(w.dane.rozmowy);
  else u.bladRozmow = w.blad;
  ustawieniaAsystentaRysuj();
}

/* Po wczytaniu pole edycji dostaje treść z serwera także wtedy, gdy już istnieje (uzgadnianie drzewa nie zmienia wartości pól). */
async function ustawieniaAsystentaPobierzInstrukcje() {
  const u = USTAWIENIA_ASYSTENTA;
  u.bladInstrukcji = null;
  const w = await ustawieniaAsystentaPobierz("/api/asystent/instrukcja");
  if (w.dane) ustawieniaAsystentaNowaInstrukcja(w.dane);
  else u.bladInstrukcji = w.blad;
  ustawieniaAsystentaRysuj();
}

function ustawieniaAsystentaNowaInstrukcja(dane) {
  const u = USTAWIENIA_ASYSTENTA;
  u.instrukcja = dane;
  u.szkic = null;
  u.bledyInstrukcji = [];
  u.konfliktInstrukcji = false;
  const pole = ustawieniaAsystentaPole("instrukcja");
  if (pole) pole.value = dane.tekst;
}

async function ustawieniaAsystentaWczytajUrzadzenia() {
  const u = USTAWIENIA_ASYSTENTA;
  if (!navigator.mediaDevices || !navigator.mediaDevices.enumerateDevices) { u.urzadzenia = false; ustawieniaAsystentaRysuj(); return; }
  try {
    const lista = await navigator.mediaDevices.enumerateDevices();
    // Bez zgody na mikrofon przeglądarka podaje urządzenia bez identyfikatorów i nazw; „default” i „communications” to aliasy urządzeń z listy.
    u.urzadzenia = lista.filter((d) => d.kind === "audioinput" && d.deviceId && d.deviceId !== "default" && d.deviceId !== "communications")
      .map((d, i) => ({ id: d.deviceId, nazwa: d.label || "Mikrofon " + (i + 1) }));
  } catch (_) {
    u.urzadzenia = false;
  }
  ustawieniaAsystentaRysuj();
}

function ustawieniaAsystentaPole(nazwa) {
  return oknoUstawienAsystenta.querySelector('[data-klucz="ua|pole|' + nazwa + '"]');
}

function ustawieniaAsystentaKomunikat(tekst, rodzaj) {
  USTAWIENIA_ASYSTENTA.komunikat = tekst ? { tekst, rodzaj } : null;
}

/* --- zapis ustawień właściciela (każda zmiana od razu, tylko zmienione pole) --- */
async function ustawieniaAsystentaZapisz(zmiany) {
  const u = USTAWIENIA_ASYSTENTA;
  const opis = Object.keys(zmiany).map((n) => USTAWIENIA_ASYSTENTA_NAZWY[n] || n).join(", ");
  // Okno od razu pokazuje nową wartość (przełącznik nie przeskakuje w czasie zapisu); odmowa przywraca zapisaną.
  const poprzednie = u.dane ? u.dane.ustawienia : null;
  if (u.dane) u.dane.ustawienia = Object.assign({}, poprzednie, zmiany);
  ustawieniaAsystentaKomunikat("Zapisuję: " + opis + "…", "info");
  ustawieniaAsystentaRysuj();
  const w = await ustawieniaAsystentaWyslij("/api/asystent/ustawienia", { ustawienia: zmiany });
  if (w.dane) {
    if (u.dane) u.dane.ustawienia = w.dane.ustawienia;
    if (ASYST.stan) ASYST.stan.ustawienia = w.dane.ustawienia;
    ustawieniaAsystentaKomunikat("Zapisano: " + opis + ". Obowiązuje od następnego pytania.", "ok");
    if ("retencja_dni" in zmiany || "maks_rozmow" in zmiany) ustawieniaAsystentaPobierzRozmowy();
  } else {
    if (u.dane) u.dane.ustawienia = poprzednie;
    ustawieniaAsystentaKomunikat(w.blad, "blad");
  }
  ustawieniaAsystentaPrzywrocPola(Object.keys(zmiany));
  ustawieniaAsystentaRysuj();
  oglos(u.komunikat.tekst);
}

/* Pola z listy pokazują wartości zapisane na serwerze (po odmowie wracają do nich); uzgadnianie drzewa nie nadpisuje wartości pól samo.
   Pozostałych pól nie rusza: właściciel może je właśnie edytować. */
function ustawieniaAsystentaPrzywrocPola(nazwy) {
  const u = USTAWIENIA_ASYSTENTA;
  if (!u.dane) return;
  const w = u.dane.ustawienia;
  for (const nazwa of nazwy) {
    const pole = ustawieniaAsystentaPole(nazwa);
    // Głos zostaje wybrany w tej przeglądarce także po odmowie usługi (asystZapamietajGlos), więc lista go nie cofa.
    if (!pole || nazwa === "koniec_po_ciszy_min" || nazwa === "glos") continue;
    if (pole.type === "checkbox") pole.checked = !!w[nazwa];
    else pole.value = String(w[nazwa]);
  }
  const reczny = ustawieniaAsystentaPole("koniec-reczny");
  if (reczny && nazwy.includes("koniec_po_ciszy_min")) {
    reczny.checked = w.koniec_po_ciszy_min === 0;
    ustawieniaAsystentaPole("koniec-cisza").checked = w.koniec_po_ciszy_min > 0;
    const minuty = ustawieniaAsystentaPole("koniec_po_ciszy_min");
    if (minuty) minuty.value = String(w.koniec_po_ciszy_min || u.ostatniaCisza);
  }
}

function ustawieniaAsystentaZakres(nazwa) {
  const z = USTAWIENIA_ASYSTENTA.dane && USTAWIENIA_ASYSTENTA.dane.zakresy && USTAWIENIA_ASYSTENTA.dane.zakresy[nazwa];
  return z ? [z.min, z.max] : [1, 365];
}

function ustawieniaAsystentaZmienLiczbe(nazwa, pole) {
  const [od, doo] = ustawieniaAsystentaZakres(nazwa);
  const minimum = Math.max(1, od);
  const n = Number(pole.value);
  if (pole.value.trim() === "" || !Number.isInteger(n) || n < minimum || n > doo) {
    ustawieniaAsystentaKomunikat(pierwszaWielka(USTAWIENIA_ASYSTENTA_NAZWY[nazwa]) + ": podaj liczbę całkowitą od " + minimum + " do " + doo + ".", "blad");
    ustawieniaAsystentaPrzywrocPola([nazwa]);
    ustawieniaAsystentaRysuj();
    oglos(USTAWIENIA_ASYSTENTA.komunikat.tekst);
    return;
  }
  if (nazwa === "koniec_po_ciszy_min") USTAWIENIA_ASYSTENTA.ostatniaCisza = n;
  ustawieniaAsystentaZapisz({ [nazwa]: n });
}

function ustawieniaAsystentaTempoTekst(tempo) {
  return Number(tempo).toFixed(2).replace(".", ",") + "×";
}

function ustawieniaAsystentaZmienGlos(glos) {
  asystZapamietajGlos(glos);
  if (ASYST.glosy) ASYST.glosy.domyslny = glos;
  asystRysujWyborGlosu();
  ustawieniaAsystentaZapisz({ glos });
}

/* Próbka czytana wybranym głosem i tempem z suwaka (także przed zapisem), w osobnym elemencie audio, żeby nie przerwać rozmowy. */
async function ustawieniaAsystentaOdsluchaj() {
  const u = USTAWIENIA_ASYSTENTA;
  const suwak = ustawieniaAsystentaPole("tempo");
  const tempo = suwak ? Number(suwak.value) : ustawieniaAsystentaWartosc("tempo");
  const glos = asystWybranyGlos();
  ustawieniaAsystentaZatrzymajOdsluch();
  ustawieniaAsystentaKomunikat("Pobieram próbkę głosu…", "info");
  ustawieniaAsystentaRysuj();
  try {
    const odp = await asystZadanie("/api/asystent/mowa", Object.assign({ tekst: USTAWIENIA_ASYSTENTA_PROBKA, tempo }, glos ? { glos } : {}));
    if (!odp.ok) throw new Error((await ustawieniaAsystentaOdpowiedz(odp)).blad);
    const adres = URL.createObjectURL(await odp.blob());
    const audio = new Audio(adres);
    u.odsluch = { audio, adres };
    audio.onended = ustawieniaAsystentaZatrzymajOdsluch;
    await audio.play();
    ustawieniaAsystentaKomunikat("Odtwarzam próbkę: tempo " + ustawieniaAsystentaTempoTekst(tempo) + ".", "ok");
  } catch (blad) {
    ustawieniaAsystentaZatrzymajOdsluch();
    ustawieniaAsystentaKomunikat("Nie udało się odtworzyć próbki. " + (blad && blad.message && blad.message !== "synteza" ? blad.message : "Spróbuj ponownie."), "blad");
  }
  ustawieniaAsystentaRysuj();
}

function ustawieniaAsystentaZatrzymajOdsluch() {
  const o = USTAWIENIA_ASYSTENTA.odsluch;
  USTAWIENIA_ASYSTENTA.odsluch = null;
  if (!o) return;
  o.audio.pause();
  URL.revokeObjectURL(o.adres);
}

/* --- rozmowy: otwarcie, usunięcie pojedynczej i wszystkich --- */
async function ustawieniaAsystentaOtworzRozmowe(identyfikator) {
  if (ASYST.trwa) {
    ustawieniaAsystentaKomunikat("Asystent odpowiada teraz na pytanie. Poczekaj, aż skończy, i otwórz rozmowę ponownie.", "blad");
    ustawieniaAsystentaRysuj();
    return;
  }
  const w = await ustawieniaAsystentaPobierz("/api/asystent/rozmowa?id=" + encodeURIComponent(identyfikator));
  if (!w.dane || w.dane.rozmowa !== identyfikator) {
    ustawieniaAsystentaKomunikat(w.blad || "Tej rozmowy już nie ma na serwerze. Lista rozmów została odświeżona.", "blad");
    ustawieniaAsystentaPobierzRozmowy();
    return;
  }
  if (ASYST.glos.aktywna) asystZakonczRozmoweGlosowa();
  asystPrzerwijMowe();
  asystZapamietajRozmowe(identyfikator);
  ASYST.przywrocona = true;
  ASYST.wiadomosci = tablica(w.dane.wiadomosci).map(asystWiadomoscZHistorii);
  ASYST.zalaczniki = [];
  asystRysujZalaczniki();
  asystRysujRozmowe();
  ustawieniaAsystentaZamknij();
  asystZmienWidok("panel", true);
  oglos("Otwarto rozmowę z historii.");
}

/* Rozmowa otwarta na stronie zniknęła z serwera: strona zaczyna nową, tak jak po „Nowa rozmowa”. */
function ustawieniaAsystentaZapomnijOtwarta() {
  asystZapamietajRozmowe(null);
  ASYST.przywrocona = true;
  ASYST.wiadomosci = [];
  ASYST.zalaczniki = [];
  asystRysujZalaczniki();
  asystRysujRozmowe();
}

async function ustawieniaAsystentaUsunRozmowy(identyfikator) {
  const u = USTAWIENIA_ASYSTENTA;
  u.praca = "rozmowy";
  ustawieniaAsystentaRysuj();
  const w = await ustawieniaAsystentaWyslij("/api/asystent/rozmowy/usun", identyfikator ? { id: identyfikator } : { wszystkie: true });
  u.praca = null;
  u.potwierdzenie = null;
  if (w.dane) {
    if (!identyfikator || ASYST.rozmowa === identyfikator) ustawieniaAsystentaZapomnijOtwarta();
    u.rozmowy = identyfikator ? tablica(u.rozmowy).filter((r) => r.id !== identyfikator) : [];
    ustawieniaAsystentaKomunikat(identyfikator ? "Usunięto rozmowę razem z pamięcią modelu i załącznikami."
      : (w.dane.usuniete ? "Usunięto " + ilosc(w.dane.usuniete, "rozmowę", "rozmowy", "rozmów") + " razem z pamięcią modelu i załącznikami." : "Nie było rozmów do usunięcia."), "ok");
  } else {
    ustawieniaAsystentaKomunikat(w.blad, "blad");
    ustawieniaAsystentaPobierzRozmowy();
  }
  ustawieniaAsystentaRysuj();
  const naglowek = oknoUstawienAsystenta.querySelector('[data-klucz="ua|rozmowy-naglowek"]');
  if (naglowek) naglowek.focus();
  oglos(u.komunikat.tekst);
}

/* --- instrukcja systemowa: zapis szkicu, przywrócenie wersji albo domyślnej --- */
async function ustawieniaAsystentaZapiszInstrukcje(sciezka, cialo, sukces) {
  const u = USTAWIENIA_ASYSTENTA;
  u.praca = "instrukcja";
  ustawieniaAsystentaKomunikat("Zapisuję instrukcję…", "info");
  ustawieniaAsystentaRysuj();
  const w = await ustawieniaAsystentaWyslij(sciezka, Object.assign({ wersja: u.instrukcja.wersja }, cialo));
  u.praca = null;
  u.potwierdzenie = null;
  if (w.dane) {
    u.podglad = null;
    ustawieniaAsystentaNowaInstrukcja(w.dane);
    ustawieniaAsystentaKomunikat(sukces, "ok");
  } else {
    u.bledyInstrukcji = w.kod === "instrukcja-niepoprawna" && w.bledy ? w.bledy.map((b) => pierwszaWielka(b) + ".") : [];
    u.konfliktInstrukcji = w.kod === "instrukcja-zmieniona";
    ustawieniaAsystentaKomunikat(w.kod === "instrukcja-niepoprawna" ? "Instrukcja nie została zapisana. Popraw błędy wymienione pod polem tekstu." : w.blad, "blad");
  }
  ustawieniaAsystentaRysuj();
  oglos(u.komunikat.tekst);
}

async function ustawieniaAsystentaPodglad(identyfikator) {
  const u = USTAWIENIA_ASYSTENTA;
  u.podglad = { id: identyfikator, tekst: null, blad: null };
  ustawieniaAsystentaRysuj();
  const w = await ustawieniaAsystentaPobierz("/api/asystent/instrukcja/wersja?id=" + encodeURIComponent(identyfikator));
  if (!u.podglad || u.podglad.id !== identyfikator) return;
  if (w.dane) u.podglad.tekst = String(w.dane.tekst || "");
  else u.podglad.blad = w.blad;
  ustawieniaAsystentaRysuj();
  const pole = oknoUstawienAsystenta.querySelector('[data-klucz="ua|podglad-tekst"]');
  if (pole) { pole.value = u.podglad.tekst || ""; pole.focus(); }
}

/* --- mikrofon (tylko ta przeglądarka) --- */
function ustawieniaAsystentaZmienMikrofon(zmiany, opis) {
  const m = Object.assign({}, ustawieniaAsystentaMikrofon(), zmiany);
  m.prog = USTAWIENIA_ASYSTENTA_PROGI_MOWY[m.czulosc - 1];
  USTAWIENIA_ASYSTENTA.mikrofon = m;
  let zapisano = true;
  try {
    window.localStorage.setItem(USTAWIENIA_ASYSTENTA_KLUCZ_MIKROFONU, JSON.stringify({ czulosc: m.czulosc, ciszaMs: m.ciszaMs, urzadzenie: m.urzadzenie }));
  } catch (_) {
    zapisano = false;
  }
  ustawieniaAsystentaKomunikat(zapisano ? "Zapisano w tej przeglądarce: " + opis + "." : "Ta przeglądarka nie pozwala zapisać ustawień: " + opis + " obowiązuje do odświeżenia strony.", zapisano ? "ok" : "blad");
  ustawieniaAsystentaRysuj();
  oglos(USTAWIENIA_ASYSTENTA.komunikat.tekst);
}

function ustawieniaAsystentaCiszaTekst(ms) {
  return (ms / 1000).toFixed(1).replace(".", ",") + " s";
}

function ustawieniaAsystentaDomyslnyMikrofon() {
  const d = USTAWIENIA_ASYSTENTA_MIKROFON;
  ustawieniaAsystentaZmienMikrofon({ czulosc: d.czulosc, ciszaMs: d.ciszaMs, urzadzenie: d.urzadzenie }, "domyślne ustawienia mikrofonu");
  const pola = { czulosc: String(d.czulosc), cisza: String(d.ciszaMs), urzadzenie: d.urzadzenie };
  for (const [nazwa, wartosc] of Object.entries(pola)) {
    const pole = ustawieniaAsystentaPole(nazwa);
    if (pole) pole.value = wartosc;
  }
}

/* --- rysowanie okna --- */
function ustawieniaAsystentaRysuj() {
  const u = USTAWIENIA_ASYSTENTA;
  oknoUstawienAsystenta.setAttribute("aria-busy", u.laduje || u.praca ? "true" : "false");
  const naglowek = h("div", { klasa: "okno-naglowek", klucz: "ua|naglowek" },
    h("div", null, h("p", { klasa: "k-kicker" }, "Asystent AI"), h("h2", { id: "ustawienia-asystenta-tytul" }, "Ustawienia asystenta")),
    h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona", etykieta: "Zamknij okno", klucz: "ua|zamknij", onclick: ustawieniaAsystentaZamknij }, ikona("zamknij")));
  const zakladki = h("div", { klasa: "ustawienia-asystenta-zakladki", rola: "tablist", etykieta: "Części ustawień asystenta", klucz: "ua|zakladki", onkeydown: ustawieniaAsystentaKlawiszZakladek },
    USTAWIENIA_ASYSTENTA_ZAKLADKI.map(([nazwa, tekst]) => h("button", {
      type: "button", rola: "tab", id: "ustawienia-asystenta-karta-" + nazwa, klucz: "ua|karta|" + nazwa, klasa: "ustawienia-asystenta-zakladka", "data-zakladka": nazwa,
      "aria-selected": u.zakladka === nazwa ? "true" : "false", "aria-controls": "ustawienia-asystenta-panel", tabindex: u.zakladka === nazwa ? "0" : "-1",
      onclick: () => ustawieniaAsystentaZakladka(nazwa, false),
    }, tekst)));
  const panel = h("div", { klasa: "okno-tresc", id: "ustawienia-asystenta-panel", rola: "tabpanel", "aria-labelledby": "ustawienia-asystenta-karta-" + u.zakladka, klucz: "ua|panel|" + u.zakladka },
    h("div", { klasa: "ustawienia-asystenta-panel" }, ustawieniaAsystentaTresc()));
  const stopka = h("div", { klasa: "okno-stopka", klucz: "ua|stopka" },
    h("p", { klasa: "ustawienia-asystenta-stan", klucz: "ua|stan", "data-rodzaj": u.komunikat ? u.komunikat.rodzaj : null }, u.komunikat ? u.komunikat.tekst : ""),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|zamknij-stopka", onclick: ustawieniaAsystentaZamknij }, "Zamknij"));
  uzgodnijZawartosc(oknoUstawienAsystenta, [h("div", { klasa: "okno-wnetrze", klucz: "ua|wnetrze" }, naglowek, zakladki, panel, stopka)]);
}

function ustawieniaAsystentaZakladka(nazwa, fokus) {
  const u = USTAWIENIA_ASYSTENTA;
  u.zakladka = nazwa;
  u.potwierdzenie = null;
  ustawieniaAsystentaRysuj();
  if (nazwa === "mikrofon") ustawieniaAsystentaWczytajUrzadzenia();
  if (nazwa === "diagnoza") ustawieniaAsystentaDiagnozuj();
  if (fokus) oknoUstawienAsystenta.querySelector('[data-zakladka="' + nazwa + '"]').focus();
}

function ustawieniaAsystentaKlawiszZakladek(e) {
  const nazwy = USTAWIENIA_ASYSTENTA_ZAKLADKI.map(([n]) => n);
  const i = nazwy.indexOf(USTAWIENIA_ASYSTENTA.zakladka);
  const cel = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: nazwy.length - 1 }[e.key];
  if (cel === undefined || !e.target.matches('[role="tab"]')) return;
  e.preventDefault();
  ustawieniaAsystentaZakladka(nazwy[(cel + nazwy.length) % nazwy.length], true);
}

function ustawieniaAsystentaTresc() {
  const u = USTAWIENIA_ASYSTENTA;
  if (u.zakladka === "mikrofon") return ustawieniaAsystentaWidokMikrofonu();
  if (u.zakladka === "instrukcja") return ustawieniaAsystentaWidokInstrukcji();
  if (u.zakladka === "diagnoza") return ustawieniaAsystentaWidokDiagnozy();
  if (!u.dane) return u.blad ? ustawieniaAsystentaBlad(u.blad, ustawieniaAsystentaPobierzWidok) : ustawieniaAsystentaLadowanie("Wczytuję ustawienia…");
  if (u.zakladka === "historia") return ustawieniaAsystentaWidokHistorii();
  if (u.zakladka === "glos") return ustawieniaAsystentaWidokGlosu();
  return ustawieniaAsystentaWidokModelu();
}

function ustawieniaAsystentaLadowanie(tekst) {
  return h("p", { klasa: "ustawienia-asystenta-pusto", rola: "status", klucz: "ua|laduje|" + tekst }, h("span", { klasa: "ladowanie-kolko", "aria-hidden": "true" }), " ", tekst);
}

function ustawieniaAsystentaBlad(tekst, ponow) {
  return komunikat("krytyczne", tekst, h("p", { klasa: "przycisk-rzad" },
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|ponow", onclick: ponow }, "Spróbuj ponownie")));
}

function ustawieniaAsystentaSekcja(klucz, tytul, ...tresc) {
  return h("fieldset", { klasa: "ustawienia-asystenta-sekcja", klucz: "ua|s|" + klucz }, h("legend", null, tytul), tresc);
}

function ustawieniaAsystentaPrzelacznik(nazwa, etykieta, opis, wylaczony) {
  const idOpisu = "ustawienia-asystenta-opis-" + nazwa;
  return h("label", { klasa: "ustawienia-asystenta-przelacznik", klucz: "ua|p|" + nazwa },
    h("input", { type: "checkbox", klucz: "ua|pole|" + nazwa, checked: USTAWIENIA_ASYSTENTA.dane.ustawienia[nazwa] ? true : null, disabled: wylaczony ? true : null, "aria-describedby": idOpisu,
      onchange: (e) => ustawieniaAsystentaZapisz({ [nazwa]: e.target.checked }) }),
    h("span", { klasa: "ustawienia-asystenta-przelacznik-teksty" }, h("span", { klasa: "ustawienia-asystenta-etykieta" }, etykieta), h("span", { klasa: "ustawienia-asystenta-opis", id: idOpisu }, opis)));
}

function ustawieniaAsystentaLiczba(nazwa, etykieta, jednostka, opis) {
  const [od, doo] = ustawieniaAsystentaZakres(nazwa);
  const idPola = "ustawienia-asystenta-pole-" + nazwa;
  const idOpisu = "ustawienia-asystenta-opis-" + nazwa;
  return h("div", { klasa: "ustawienia-asystenta-pole", klucz: "ua|l|" + nazwa },
    h("label", { klasa: "ustawienia-asystenta-etykieta", for: idPola }, etykieta),
    h("div", { klasa: "ustawienia-asystenta-wiersz" },
      h("input", { type: "number", id: idPola, klucz: "ua|pole|" + nazwa, klasa: "ustawienia-asystenta-liczba", min: Math.max(1, od), max: doo, step: 1, inputmode: "numeric", required: true,
        wartosc: String(USTAWIENIA_ASYSTENTA.dane.ustawienia[nazwa]), "aria-describedby": idOpisu, onchange: (e) => ustawieniaAsystentaZmienLiczbe(nazwa, e.target) }),
      h("span", { klasa: "ustawienia-asystenta-opis" }, jednostka)),
    h("p", { klasa: "ustawienia-asystenta-opis", id: idOpisu }, opis));
}

function ustawieniaAsystentaPotwierdzenie(klucz, tekst, przycisk, akcja) {
  const u = USTAWIENIA_ASYSTENTA;
  return h("div", { klasa: "ustawienia-asystenta-potwierdzenie", rola: "group", etykieta: "Potwierdzenie usunięcia", klucz: "ua|potw|" + klucz },
    h("p", null, tekst),
    h("div", { klasa: "ustawienia-asystenta-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-niebezpieczny przycisk-maly", klucz: "ua|potw-tak|" + klucz, disabled: u.praca ? true : null, onclick: akcja }, u.praca ? "Chwileczkę…" : przycisk),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|potw-nie|" + klucz, "data-ua-anuluj": "", disabled: u.praca ? true : null,
        onclick: () => ustawieniaAsystentaAnulujPotwierdzenie() }, "Anuluj")));
}

function ustawieniaAsystentaPokazPotwierdzenie(potwierdzenie) {
  USTAWIENIA_ASYSTENTA.potwierdzenie = potwierdzenie;
  ustawieniaAsystentaRysuj();
  const anuluj = oknoUstawienAsystenta.querySelector("[data-ua-anuluj]");
  if (anuluj) anuluj.focus();
}

function ustawieniaAsystentaAnulujPotwierdzenie() {
  const u = USTAWIENIA_ASYSTENTA;
  const p = u.potwierdzenie;
  u.potwierdzenie = null;
  ustawieniaAsystentaRysuj();
  const zrodlo = p && p.zrodlo ? oknoUstawienAsystenta.querySelector('[data-klucz="' + p.zrodlo + '"]') : null;
  if (zrodlo) zrodlo.focus();
}

function ustawieniaAsystentaCzas(sekundy) {
  return Number.isFinite(sekundy) ? dataGodzina(new Date(sekundy * 1000).toISOString(), Date.now()) : "—";
}

/* Code CLI sam usuwa zapis sesji po czasie z miejsca (cleanupPeriodDays), więc dłuższa pamięć z tego okna nie zadziała, dopóki miejsce tego nie zmieni. */
function ustawieniaAsystentaGranicaPamieciModelu() {
  const d = USTAWIENIA_ASYSTENTA.dane;
  const granica = d && d.model ? d.model.pamiec_dni : null;
  return Number.isInteger(granica) && d.ustawienia.pamiec_modelu_dni > granica ? " Miejsce Code CLI asystenta usuwa zapisy sesji po " + granica + " dniach, więc dłuższa pamięć zadziała dopiero po zmianie w konfiguracji miejsca." : "";
}

function ustawieniaAsystentaWidokHistorii() {
  const u = USTAWIENIA_ASYSTENTA;
  return [
    ustawieniaAsystentaSekcja("pamiec", "Pamięć rozmów",
      ustawieniaAsystentaPrzelacznik("pamietaj_rozmowy", "Wracaj do ostatniej rozmowy po przeładowaniu strony",
        "Po wyłączeniu każde wejście na stronę zaczyna nową rozmowę. Wcześniejsze zostają na liście niżej, dopóki nie minie czas przechowywania."),
      ustawieniaAsystentaLiczba("retencja_dni", "Przechowuj rozmowy przez", "dni", "Starsze rozmowy znikają razem z pamięcią modelu i załącznikami."),
      ustawieniaAsystentaLiczba("maks_rozmow", "Najwięcej zapamiętanych rozmów", "rozmów", "Po przekroczeniu limitu znikają najstarsze rozmowy."),
      ustawieniaAsystentaLiczba("pamiec_modelu_dni", "Pamięć modelu", "dni",
        "Po tylu dniach bez użycia usługa usuwa zapis sesji rozmowy i asystent przestaje pamiętać jej kontekst; historia na stronie zostaje."
        + ustawieniaAsystentaGranicaPamieciModelu()),
      h("p", { klasa: "ustawienia-asystenta-uwaga", klucz: "ua|uwaga-pamiec" },
        "Zapis sesji modelu zawiera pełne, niezamaskowane wyniki poleceń uruchomionych przez asystenta, także fragmenty plików konfiguracyjnych. Leży w katalogu danych asystenta, "
        + "do którego dostęp ma tylko konto asystenta i root. Dłuższa pamięć oznacza więcej takich danych na dysku.")),
    ustawieniaAsystentaSekcja("rozmowy", "Zapamiętane rozmowy",
      h("h3", { klasa: "tylko-czytnik", klucz: "ua|rozmowy-naglowek", tabindex: "-1" }, "Lista zapamiętanych rozmów"),
      ustawieniaAsystentaListaRozmow()),
  ];
}

function ustawieniaAsystentaListaRozmow() {
  const u = USTAWIENIA_ASYSTENTA;
  if (u.rozmowy === null) return u.bladRozmow ? ustawieniaAsystentaBlad(u.bladRozmow, ustawieniaAsystentaPobierzRozmowy) : ustawieniaAsystentaLadowanie("Wczytuję rozmowy…");
  if (!u.rozmowy.length) return h("p", { klasa: "ustawienia-asystenta-pusto", klucz: "ua|rozmowy-pusto" }, "Nie ma zapamiętanych rozmów.");
  const wszystkie = u.potwierdzenie && u.potwierdzenie.rodzaj === "wszystkie";
  return [
    h("ul", { klasa: "ustawienia-asystenta-lista", klucz: "ua|rozmowy", etykieta: "Zapamiętane rozmowy" }, u.rozmowy.map(ustawieniaAsystentaWierszRozmowy)),
    wszystkie
      ? ustawieniaAsystentaPotwierdzenie("wszystkie", "Usunąć wszystkie zapamiętane rozmowy (" + u.rozmowy.length + ")? Znikną ich wiadomości i załączniki, a zapis sesji Code CLI (pamięć modelu) trafi do kosza serwera i zniknie z niego po dobie.",
        "Usuń wszystkie", () => ustawieniaAsystentaUsunRozmowy(null))
      : h("p", { klasa: "ustawienia-asystenta-przyciski", klucz: "ua|wszystkie" },
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|usun-wszystkie", disabled: u.praca || u.rozmowy.some((r) => r.aktywna) ? true : null,
          onclick: () => ustawieniaAsystentaPokazPotwierdzenie({ rodzaj: "wszystkie", zrodlo: "ua|usun-wszystkie" }) }, "Usuń wszystkie rozmowy")),
  ];
}

function ustawieniaAsystentaWierszRozmowy(r) {
  const u = USTAWIENIA_ASYSTENTA;
  const tytul = r.pierwsze_pytanie || "Rozmowa bez pytania";
  const potwierdzenie = u.potwierdzenie && u.potwierdzenie.rodzaj === "rozmowa" && u.potwierdzenie.id === r.id;
  const klucz = "ua|r-usun|" + r.id;
  return h("li", { klasa: "ustawienia-asystenta-rozmowa", klucz: "ua|r|" + r.id },
    h("div", { klasa: "ustawienia-asystenta-rozmowa-opis" },
      h("p", { klasa: "ustawienia-asystenta-rozmowa-tytul" }, tytul,
        ASYST.rozmowa === r.id ? h("span", { klasa: "ustawienia-asystenta-znacznik" }, "Otwarta") : null,
        r.aktywna ? h("span", { klasa: "ustawienia-asystenta-znacznik" }, "Trwa odpowiedź") : null),
      h("p", { klasa: "ustawienia-asystenta-rozmowa-dane" }, ustawieniaAsystentaCzas(r.zmieniona) + " · " + ilosc(r.wiadomosci, "wiadomość", "wiadomości", "wiadomości"))),
    h("div", { klasa: "ustawienia-asystenta-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|r-otworz|" + r.id, etykieta: "Otwórz rozmowę: " + tytul, disabled: u.praca ? true : null,
        onclick: () => ustawieniaAsystentaOtworzRozmowe(r.id) }, "Otwórz"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz, etykieta: "Usuń rozmowę: " + tytul, disabled: u.praca || r.aktywna ? true : null,
        opis: r.aktywna ? "Asystent odpowiada teraz w tej rozmowie; usunąć ją można po zakończeniu odpowiedzi." : null,
        onclick: () => ustawieniaAsystentaPokazPotwierdzenie({ rodzaj: "rozmowa", id: r.id, zrodlo: klucz }) }, "Usuń")),
    potwierdzenie ? ustawieniaAsystentaPotwierdzenie("rozmowa", "Usunąć rozmowę „" + tytul + "”? Znikną jej wiadomości i załączniki, a zapis sesji Code CLI (pamięć modelu) trafi do kosza serwera i zniknie z niego po dobie.",
      "Usuń rozmowę", () => ustawieniaAsystentaUsunRozmowy(r.id)) : null);
}

function ustawieniaAsystentaWidokGlosu() {
  const u = USTAWIENIA_ASYSTENTA;
  const w = u.dane.ustawienia;
  const mowa = !!(ASYST.stan && ASYST.stan.mowa && ASYST.stan.mowa.synteza);
  const glosy = ASYST.glosy ? ASYST.glosy.lista : null;
  const tempo = Number(w.tempo) || 1;
  let wyborGlosu;
  if (!glosy && ASYST.glosyPobieranie) wyborGlosu = ustawieniaAsystentaLadowanie("Wczytuję listę głosów…");
  else if (!glosy || !glosy.length) wyborGlosu = h("p", { klasa: "ustawienia-asystenta-opis", klucz: "ua|bez-glosow" }, "Na tym serwerze nie ma głosów do wyboru: czytanie na głos działa po włączeniu mowy w usłudze diagnostyki.");
  else {
    const wybrany = asystWybranyGlos();
    wyborGlosu = h("div", { klasa: "ustawienia-asystenta-pole", klucz: "ua|l|glos" },
      h("label", { klasa: "ustawienia-asystenta-etykieta", for: "ustawienia-asystenta-pole-glos" }, "Domyślny głos"),
      h("select", { id: "ustawienia-asystenta-pole-glos", klucz: "ua|pole|glos", klasa: "ustawienia-asystenta-wybor", "aria-describedby": "ustawienia-asystenta-opis-glos", onchange: (e) => ustawieniaAsystentaZmienGlos(e.target.value) },
        glosy.map((g) => h("option", { value: g.id, selected: g.id === wybrany ? true : null, klucz: "ua|glos|" + g.id }, g.nazwa))),
      h("p", { klasa: "ustawienia-asystenta-opis", id: "ustawienia-asystenta-opis-glos" }, "Głos, którym asystent czyta odpowiedzi. Wybór obowiązuje na serwerze i w tej przeglądarce."));
  }
  const cisza = w.koniec_po_ciszy_min > 0;
  const wierzch = pasekWierzchDostepny() ? "" : " Ta przeglądarka nie ma paska na wierzchu (działa w Edge i Chrome na komputerze), więc ustawienie zadziała dopiero tam.";
  return [
    ustawieniaAsystentaSekcja("glos", "Głos i czytanie",
      wyborGlosu,
      h("div", { klasa: "ustawienia-asystenta-pole", klucz: "ua|l|tempo" },
        h("label", { klasa: "ustawienia-asystenta-etykieta", for: "ustawienia-asystenta-pole-tempo" }, "Tempo mowy"),
        h("div", { klasa: "ustawienia-asystenta-wiersz" },
          h("input", { type: "range", id: "ustawienia-asystenta-pole-tempo", klucz: "ua|pole|tempo", klasa: "ustawienia-asystenta-suwak", min: 0.75, max: 1.5, step: 0.05, wartosc: String(tempo),
            "aria-valuetext": ustawieniaAsystentaTempoTekst(tempo), "aria-describedby": "ustawienia-asystenta-opis-tempo",
            oninput: (e) => { const t = ustawieniaAsystentaTempoTekst(e.target.value); e.target.setAttribute("aria-valuetext", t); ustawieniaAsystentaPole("tempo-wartosc").textContent = t; },
            onchange: (e) => ustawieniaAsystentaZapisz({ tempo: Number(e.target.value) }) }),
          h("output", { klasa: "ustawienia-asystenta-wartosc", for: "ustawienia-asystenta-pole-tempo", klucz: "ua|pole|tempo-wartosc" }, ustawieniaAsystentaTempoTekst(tempo)),
          h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|odsluchaj", disabled: mowa ? null : true, onclick: ustawieniaAsystentaOdsluchaj }, "Odsłuchaj")),
        h("p", { klasa: "ustawienia-asystenta-opis", id: "ustawienia-asystenta-opis-tempo" }, "Od 0,75 (wolniej) do 1,50 (szybciej); 1,00 to tempo naturalne. Dotyczy rozmowy głosowej i czytania odpowiedzi.")),
      ustawieniaAsystentaPrzelacznik("czytaj_odpowiedzi", "Czytaj na głos odpowiedzi na pytania pisane",
        mowa ? "Odpowiedź na pytanie wpisane w pole jest też czytana na głos, zdanie po zdaniu. Esc przerywa samo czytanie, a „Zatrzymaj” — czytanie razem z odpowiedzią." : "Niedostępne: na tym serwerze nie działa czytanie na głos.", !mowa),
      ustawieniaAsystentaPrzelacznik("wypelniacz", "Mów „Odpowiem za moment.”, gdy odpowiedź się opóźnia",
        "W rozmowie głosowej, gdy asystent pracuje dłużej niż 4,5 s, zanim powie pierwsze zdanie.")),
    ustawieniaAsystentaSekcja("odpowiedzi-glosowe", "Odpowiedzi na pytania zadane głosem",
      ustawieniaAsystentaLiczba("glos_zdania_max", "Najdłuższa odpowiedź", "zdań", "Ile krótkich zdań najwyżej może mieć odpowiedź czytana na głos. Obowiązuje od następnego pytania."),
      ustawieniaAsystentaPrzelacznik("glos_bez_sciezek", "Nie czytaj ścieżek plików ani nazw poleceń", "Asystent opisuje je słowami zamiast odczytywać znak po znaku."),
      ustawieniaAsystentaPrzelacznik("glos_bez_kodu", "Nie czytaj kodu", "Fragmenty kodu i konfiguracji pomija w odpowiedzi głosowej."),
      ustawieniaAsystentaPrzelacznik("glos_bez_list", "Bez list i tabel", "Odpowiedź głosowa jest zwykłym tekstem w zdaniach."),
      ustawieniaAsystentaPrzelacznik("glos_szczegoly_na_prosbe", "Szczegóły tylko na prośbę", "Asystent mówi wniosek, a szczegóły podaje, gdy o nie poprosisz.")),
    h("fieldset", { klasa: "ustawienia-asystenta-sekcja", klucz: "ua|s|koniec" }, h("legend", null, "Koniec rozmowy głosowej"),
      h("label", { klasa: "ustawienia-asystenta-przelacznik", klucz: "ua|p|koniec-reczny" },
        h("input", { type: "radio", name: "ustawienia-asystenta-koniec", klucz: "ua|pole|koniec-reczny", checked: cisza ? null : true, onchange: () => ustawieniaAsystentaZapisz({ koniec_po_ciszy_min: 0 }) }),
        h("span", { klasa: "ustawienia-asystenta-przelacznik-teksty" }, h("span", { klasa: "ustawienia-asystenta-etykieta" }, "Trwa, dopóki jej nie zakończę"),
          h("span", { klasa: "ustawienia-asystenta-opis" }, "Przyciskiem rozmowy, skrótem Ctrl+Shift+Spacja albo z paska na wierzchu."))),
      h("label", { klasa: "ustawienia-asystenta-przelacznik", klucz: "ua|p|koniec-cisza" },
        h("input", { type: "radio", name: "ustawienia-asystenta-koniec", klucz: "ua|pole|koniec-cisza", checked: cisza ? true : null, onchange: () => ustawieniaAsystentaZapisz({ koniec_po_ciszy_min: u.ostatniaCisza }) }),
        h("span", { klasa: "ustawienia-asystenta-przelacznik-teksty" }, h("span", { klasa: "ustawienia-asystenta-etykieta" }, "Kończy się sama po ciszy"),
          h("span", { klasa: "ustawienia-asystenta-opis" }, "Gdy asystent czeka na Twoje pytanie dłużej, niż ustawisz niżej; czas odpowiedzi i czytania się nie liczy."))),
      cisza ? h("div", { klasa: "ustawienia-asystenta-pole", klucz: "ua|l|koniec_po_ciszy_min" },
        h("label", { klasa: "ustawienia-asystenta-etykieta", for: "ustawienia-asystenta-pole-koniec_po_ciszy_min" }, "Wyłącz po ciszy trwającej"),
        h("div", { klasa: "ustawienia-asystenta-wiersz" },
          h("input", { type: "number", id: "ustawienia-asystenta-pole-koniec_po_ciszy_min", klucz: "ua|pole|koniec_po_ciszy_min", klasa: "ustawienia-asystenta-liczba", min: 1,
            max: ustawieniaAsystentaZakres("koniec_po_ciszy_min")[1], step: 1, inputmode: "numeric", required: true, wartosc: String(w.koniec_po_ciszy_min),
            onchange: (e) => ustawieniaAsystentaZmienLiczbe("koniec_po_ciszy_min", e.target) }),
          h("span", { klasa: "ustawienia-asystenta-opis" }, "min"))) : null,
      ustawieniaAsystentaPrzelacznik("pasek_na_wierzchu_automatycznie", "Otwieraj pasek na wierzchu automatycznie",
        "Przy przejściu do innej karty w trakcie rozmowy głosowej, tam, gdzie przeglądarka na to pozwala." + wierzch)),
  ];
}

function ustawieniaAsystentaWidokMikrofonu() {
  const u = USTAWIENIA_ASYSTENTA;
  const m = ustawieniaAsystentaMikrofon();
  const urzadzenia = u.urzadzenia || [];
  const opcje = [h("option", { value: "", selected: m.urzadzenie ? null : true, klucz: "ua|mik|" }, "Domyślny mikrofon systemu")]
    .concat(urzadzenia.map((d) => h("option", { value: d.id, selected: d.id === m.urzadzenie ? true : null, klucz: "ua|mik|" + d.id }, d.nazwa)));
  if (m.urzadzenie && !urzadzenia.some((d) => d.id === m.urzadzenie)) opcje.push(h("option", { value: m.urzadzenie, selected: true, klucz: "ua|mik|brak" }, "Wybrany wcześniej mikrofon (teraz niewidoczny)"));
  return [
    h("p", { klasa: "ustawienia-asystenta-wstep", klucz: "ua|mik-wstep" },
      "Te ustawienia dotyczą mikrofonu tego urządzenia, więc zapisują się tylko w tej przeglądarce. Czułość i czas ciszy działają od następnej wypowiedzi, wybór mikrofonu — od następnej rozmowy głosowej."),
    ustawieniaAsystentaSekcja("mikrofon", "Wykrywanie mowy",
      h("div", { klasa: "ustawienia-asystenta-pole", klucz: "ua|l|czulosc" },
        h("label", { klasa: "ustawienia-asystenta-etykieta", for: "ustawienia-asystenta-pole-czulosc" }, "Czułość wykrywania mowy"),
        h("div", { klasa: "ustawienia-asystenta-wiersz" },
          h("input", { type: "range", id: "ustawienia-asystenta-pole-czulosc", klucz: "ua|pole|czulosc", klasa: "ustawienia-asystenta-suwak", min: 1, max: 5, step: 1, wartosc: String(m.czulosc),
            "aria-valuetext": USTAWIENIA_ASYSTENTA_NAZWY_CZULOSCI[m.czulosc - 1], "aria-describedby": "ustawienia-asystenta-opis-czulosc",
            oninput: (e) => { const t = USTAWIENIA_ASYSTENTA_NAZWY_CZULOSCI[Number(e.target.value) - 1]; e.target.setAttribute("aria-valuetext", t); ustawieniaAsystentaPole("czulosc-wartosc").textContent = t; },
            onchange: (e) => ustawieniaAsystentaZmienMikrofon({ czulosc: Number(e.target.value) }, "czułość " + USTAWIENIA_ASYSTENTA_NAZWY_CZULOSCI[Number(e.target.value) - 1]) }),
          h("output", { klasa: "ustawienia-asystenta-wartosc", for: "ustawienia-asystenta-pole-czulosc", klucz: "ua|pole|czulosc-wartosc" }, USTAWIENIA_ASYSTENTA_NAZWY_CZULOSCI[m.czulosc - 1])),
        h("p", { klasa: "ustawienia-asystenta-opis", id: "ustawienia-asystenta-opis-czulosc" },
          "Wyższa czułość wyłapuje cichszą mowę, ale łatwiej uznaje hałas w tle za początek wypowiedzi. Domyślnie średnia.")),
      h("div", { klasa: "ustawienia-asystenta-pole", klucz: "ua|l|cisza" },
        h("label", { klasa: "ustawienia-asystenta-etykieta", for: "ustawienia-asystenta-pole-cisza" }, "Koniec wypowiedzi po ciszy"),
        h("div", { klasa: "ustawienia-asystenta-wiersz" },
          h("input", { type: "range", id: "ustawienia-asystenta-pole-cisza", klucz: "ua|pole|cisza", klasa: "ustawienia-asystenta-suwak", min: USTAWIENIA_ASYSTENTA_MIKROFON.ciszaMinMs,
            max: USTAWIENIA_ASYSTENTA_MIKROFON.ciszaMaksMs, step: 100, wartosc: String(m.ciszaMs), "aria-valuetext": ustawieniaAsystentaCiszaTekst(m.ciszaMs), "aria-describedby": "ustawienia-asystenta-opis-cisza",
            oninput: (e) => { const t = ustawieniaAsystentaCiszaTekst(Number(e.target.value)); e.target.setAttribute("aria-valuetext", t); ustawieniaAsystentaPole("cisza-wartosc").textContent = t; },
            onchange: (e) => ustawieniaAsystentaZmienMikrofon({ ciszaMs: Number(e.target.value) }, "koniec wypowiedzi po " + ustawieniaAsystentaCiszaTekst(Number(e.target.value)) + " ciszy") }),
          h("output", { klasa: "ustawienia-asystenta-wartosc", for: "ustawienia-asystenta-pole-cisza", klucz: "ua|pole|cisza-wartosc" }, ustawieniaAsystentaCiszaTekst(m.ciszaMs))),
        h("p", { klasa: "ustawienia-asystenta-opis", id: "ustawienia-asystenta-opis-cisza" },
          "Tyle ciszy kończy Twoją wypowiedź i wysyła ją do asystenta. Krótszy czas przyspiesza odpowiedź, ale może uciąć zdanie przy chwili namysłu. Domyślnie "
          + ustawieniaAsystentaCiszaTekst(USTAWIENIA_ASYSTENTA_MIKROFON.ciszaMs) + "."))),
    ustawieniaAsystentaSekcja("urzadzenie", "Mikrofon",
      u.urzadzenia === false
        ? h("p", { klasa: "ustawienia-asystenta-opis", klucz: "ua|bez-listy" }, "Ta przeglądarka nie podaje listy mikrofonów; rozmowa użyje mikrofonu domyślnego.")
        : h("div", { klasa: "ustawienia-asystenta-pole", klucz: "ua|l|urzadzenie" },
          h("label", { klasa: "ustawienia-asystenta-etykieta", for: "ustawienia-asystenta-pole-urzadzenie" }, "Mikrofon do rozmowy i dyktowania"),
          h("div", { klasa: "ustawienia-asystenta-wiersz" },
            h("select", { id: "ustawienia-asystenta-pole-urzadzenie", klucz: "ua|pole|urzadzenie", klasa: "ustawienia-asystenta-wybor", "aria-describedby": "ustawienia-asystenta-opis-urzadzenie",
              onchange: (e) => ustawieniaAsystentaZmienMikrofon({ urzadzenie: e.target.value }, "mikrofon „" + e.target.selectedOptions[0].textContent + "”") }, opcje),
            h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|odswiez-mikrofony", onclick: ustawieniaAsystentaWczytajUrzadzenia }, "Odśwież listę")),
          h("p", { klasa: "ustawienia-asystenta-opis", id: "ustawienia-asystenta-opis-urzadzenie" },
            "Nazwy mikrofonów przeglądarka pokazuje dopiero po zgodzie na mikrofon na tej stronie, np. po pierwszej rozmowie głosowej. Gdy wybranego mikrofonu nie ma, rozmowa użyje domyślnego."))),
    h("p", { klasa: "ustawienia-asystenta-przyciski", klucz: "ua|mik-domyslne" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|mikrofon-domyslne", onclick: ustawieniaAsystentaDomyslnyMikrofon }, "Przywróć domyślne")),
  ];
}

function ustawieniaAsystentaWidokInstrukcji() {
  const u = USTAWIENIA_ASYSTENTA;
  if (!u.instrukcja) return u.bladInstrukcji ? ustawieniaAsystentaBlad(u.bladInstrukcji, ustawieniaAsystentaPobierzInstrukcje) : ustawieniaAsystentaLadowanie("Wczytuję instrukcję…");
  const ins = u.instrukcja;
  const tekst = u.szkic === null ? ins.tekst : u.szkic;
  const zmieniona = u.szkic !== null && u.szkic !== ins.tekst;
  const zaDuzo = tekst.length > ins.limit_znakow;
  const pola = tablica(ins.pola).join(", ");
  const opisy = ["ustawienia-asystenta-licznik"].concat(u.bledyInstrukcji.length ? ["ustawienia-asystenta-bledy"] : []).join(" ");
  const domyslnaPotw = u.potwierdzenie && u.potwierdzenie.rodzaj === "domyslna";
  return [
    h("p", { klasa: "ustawienia-asystenta-wstep", klucz: "ua|ins-wstep" },
      "Instrukcja systemowa to stały tekst, z którym asystent zaczyna każdą rozmowę: kim jest, co mu wolno i jak ma odpowiadać. Zmiana obowiązuje od następnego pytania."),
    h("p", { klasa: "ustawienia-asystenta-uwaga", klucz: "ua|ins-uwaga" },
      "Asystent pracuje z uprawnieniami administratora serwerów, a instrukcja decyduje, co zrobi bez pytania. Zmieniaj ją rozważnie. Znacznik " + ins.znacznik
      + " i pola " + pola + " muszą zostać: w ich miejsce usługa wstawia dane rozmowy."),
    h("dl", { klasa: "ustawienia-asystenta-fakty", klucz: "ua|ins-fakty" },
      h("dt", null, "Obowiązuje"), h("dd", null, ins.domyslna ? "instrukcja domyślna z programu" : "instrukcja zmieniona" + (ins.zmieniona ? " " + dataGodzina(ins.zmieniona, Date.now()) : ""))),
    zmieniona ? komunikat("info", "Masz niezapisane zmiany. Zapisz je albo cofnij.") : null,
    h("div", { klasa: "ustawienia-asystenta-pole", klucz: "ua|l|instrukcja" },
      h("label", { klasa: "ustawienia-asystenta-etykieta", for: "ustawienia-asystenta-pole-instrukcja" }, "Treść instrukcji"),
      h("textarea", { id: "ustawienia-asystenta-pole-instrukcja", klucz: "ua|pole|instrukcja", klasa: "ustawienia-asystenta-tekst", spellcheck: "false", wartosc: tekst, "aria-describedby": opisy,
        "aria-invalid": u.bledyInstrukcji.length || zaDuzo ? "true" : null, disabled: u.praca ? true : null, "data-bez-asystenta": "",
        oninput: (e) => { u.szkic = e.target.value; ustawieniaAsystentaRysuj(); } }),
      h("p", { klasa: "ustawienia-asystenta-licznik", id: "ustawienia-asystenta-licznik", "data-za-duzo": zaDuzo ? "" : null },
        tekst.length.toLocaleString("pl-PL") + " z " + ins.limit_znakow.toLocaleString("pl-PL") + " znaków" + (zaDuzo ? " — za długa" : ""))),
    u.bledyInstrukcji.length ? h("ul", { klasa: "ustawienia-asystenta-bledy", id: "ustawienia-asystenta-bledy", klucz: "ua|ins-bledy" }, u.bledyInstrukcji.map((b, i) => h("li", { klucz: "ua|ins-blad|" + i }, b))) : null,
    u.konfliktInstrukcji ? komunikat("uwaga", "Ktoś zmienił instrukcję w międzyczasie. Wczytaj obecną treść; Twoje zmiany trzeba będzie nanieść jeszcze raz.", h("p", { klasa: "przycisk-rzad" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|ins-wczytaj", onclick: ustawieniaAsystentaPobierzInstrukcje }, "Wczytaj obecną instrukcję"))) : null,
    h("p", { klasa: "ustawienia-asystenta-przyciski", klucz: "ua|ins-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "ua|ins-zapisz", disabled: !zmieniona || u.praca ? true : null,
        onclick: () => ustawieniaAsystentaZapiszInstrukcje("/api/asystent/instrukcja", { tekst: u.szkic }, "Zapisano instrukcję. Obowiązuje od następnego pytania.") }, u.praca === "instrukcja" ? "Zapisuję…" : "Zapisz instrukcję"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|ins-cofnij", disabled: !zmieniona || u.praca ? true : null,
        onclick: () => { ustawieniaAsystentaNowaInstrukcja(ins); ustawieniaAsystentaKomunikat("Cofnięto niezapisane zmiany.", "info"); ustawieniaAsystentaRysuj(); } }, "Cofnij zmiany"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|ins-domyslna", disabled: (ins.domyslna && !zmieniona) || u.praca ? true : null,
        onclick: () => ustawieniaAsystentaPokazPotwierdzenie({ rodzaj: "domyslna", zrodlo: "ua|ins-domyslna" }) }, "Przywróć domyślną")),
    domyslnaPotw ? ustawieniaAsystentaPotwierdzenie("domyslna", "Przywrócić instrukcję domyślną z programu? Obecna treść trafi do poprzednich wersji" + (zmieniona ? ", a niezapisane zmiany przepadną." : "."),
      "Przywróć domyślną", () => ustawieniaAsystentaZapiszInstrukcje("/api/asystent/instrukcja/przywroc", { id: "domyslna" }, "Przywrócono instrukcję domyślną. Obowiązuje od następnego pytania.")) : null,
    ustawieniaAsystentaSekcja("wersje", "Poprzednie wersje", ustawieniaAsystentaWersje()),
  ];
}

function ustawieniaAsystentaWersje() {
  const u = USTAWIENIA_ASYSTENTA;
  const wersje = tablica(u.instrukcja.wersje);
  if (!wersje.length) return h("p", { klasa: "ustawienia-asystenta-pusto", klucz: "ua|wersje-pusto" }, "Nie ma jeszcze poprzednich wersji. Każdy zapis zachowuje poprzednią treść (najwyżej 20 wersji).");
  const p = u.podglad;
  return [
    h("ul", { klasa: "ustawienia-asystenta-lista", klucz: "ua|wersje", etykieta: "Poprzednie wersje instrukcji" }, wersje.map((v) => {
      const potwierdzenie = u.potwierdzenie && u.potwierdzenie.rodzaj === "wersja" && u.potwierdzenie.id === v.id;
      const nazwa = "wersję z " + ustawieniaAsystentaCzasIso(v.zapisana);
      return h("li", { klasa: "ustawienia-asystenta-rozmowa", klucz: "ua|w|" + v.id },
        h("div", { klasa: "ustawienia-asystenta-rozmowa-opis" },
          h("p", { klasa: "ustawienia-asystenta-rozmowa-tytul" }, "Obowiązywała od " + ustawieniaAsystentaCzasIso(v.zapisana), v.domyslna ? h("span", { klasa: "ustawienia-asystenta-znacznik" }, "domyślna") : null),
          h("p", { klasa: "ustawienia-asystenta-rozmowa-dane" }, ilosc(v.znakow, "znak", "znaki", "znaków"))),
        h("div", { klasa: "ustawienia-asystenta-przyciski" },
          h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|w-podglad|" + v.id, etykieta: "Podgląd: " + nazwa, "aria-pressed": p && p.id === v.id ? "true" : "false",
            onclick: () => ustawieniaAsystentaPodglad(v.id) }, "Podgląd"),
          h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|w-przywroc|" + v.id, etykieta: "Przywróć " + nazwa, disabled: u.praca ? true : null,
            onclick: () => ustawieniaAsystentaPokazPotwierdzenie({ rodzaj: "wersja", id: v.id, zrodlo: "ua|w-przywroc|" + v.id }) }, "Przywróć")),
        potwierdzenie ? ustawieniaAsystentaPotwierdzenie("wersja", "Przywrócić " + nazwa + "? Obecna treść trafi do poprzednich wersji.", "Przywróć wersję",
          () => ustawieniaAsystentaZapiszInstrukcje("/api/asystent/instrukcja/przywroc", { id: v.id }, "Przywrócono " + nazwa + ". Obowiązuje od następnego pytania.")) : null,
        p && p.id === v.id ? ustawieniaAsystentaWidokPodgladu(p) : null);
    })),
  ];
}

function ustawieniaAsystentaWidokPodgladu(p) {
  const zamknij = h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|podglad-zamknij", onclick: () => { USTAWIENIA_ASYSTENTA.podglad = null; ustawieniaAsystentaRysuj(); } }, "Zamknij podgląd");
  if (p.blad) return h("div", { klasa: "ustawienia-asystenta-podglad", klucz: "ua|podglad" }, h("p", null, p.blad), h("div", { klasa: "ustawienia-asystenta-przyciski" }, zamknij));
  if (p.tekst === null) return h("div", { klasa: "ustawienia-asystenta-podglad", klucz: "ua|podglad" }, ustawieniaAsystentaLadowanie("Wczytuję wersję…"));
  return h("div", { klasa: "ustawienia-asystenta-podglad", klucz: "ua|podglad" },
    h("label", { klasa: "ustawienia-asystenta-etykieta", for: "ustawienia-asystenta-podglad" }, "Treść wersji (tylko do odczytu)"),
    h("textarea", { id: "ustawienia-asystenta-podglad", klucz: "ua|podglad-tekst", klasa: "ustawienia-asystenta-tekst", readonly: true, spellcheck: "false", wartosc: p.tekst, "data-bez-asystenta": "" }),
    h("div", { klasa: "ustawienia-asystenta-przyciski" }, zamknij));
}

function ustawieniaAsystentaCzasIso(iso) {
  return dataGodzina(iso, Date.now()) || "—";
}

function ustawieniaAsystentaWidokModelu() {
  const m = USTAWIENIA_ASYSTENTA.dane.model || {};
  const fakt = (nazwa, wartosc) => [h("dt", null, nazwa), h("dd", null, wartosc === null || wartosc === undefined || wartosc === "" ? "—" : String(wartosc))];
  return [
    h("p", { klasa: "ustawienia-asystenta-wstep", klucz: "ua|model-wstep" },
      "Model, wysiłek i limity ustawia plik miejsca Code CLI asystenta (zmienisz go w zakładce Danaco Config), a nie to okno. Po ponownym złożeniu miejsca nowe wartości obowiązują od następnego pytania."),
    m.miejsce ? h("p", { klasa: "ustawienia-asystenta-przyciski", klucz: "ua|model-zmien" },
      h("a", { klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", href: adresMiejscaConfig(m.miejsce, true), onclick: ustawieniaAsystentaZamknij,
        opis: "Zamyka to okno i otwiera w zakładce Danaco Config edycję miejsca Code CLI asystenta: model, wysiłek, limity i narzędzia." }, "Zmień w Danaco Config")) : null,
    m.blad ? h("p", { klasa: "pole-blad", rola: "alert", klucz: "ua|model-blad" }, ikona("krytyczne"), h("span", null, m.blad)) : null,
    h("dl", { klasa: "ustawienia-asystenta-fakty", klucz: "ua|model-fakty" },
      fakt("Miejsce Code CLI", m.miejsce),
      fakt("Model", m.model),
      fakt("Wysiłek", m.wysilek ? (USTAWIENIA_ASYSTENTA_WYSILEK[m.wysilek] || m.wysilek) : "domyślny modelu"),
      fakt("Limit czasu odpowiedzi", Number.isFinite(m.limit_czasu_s) ? wiek(m.limit_czasu_s) : null),
      fakt("Najwięcej kroków w odpowiedzi", m.maks_krokow),
      fakt("Konto systemowe asystenta", m.konto)),
  ];
}

/* --- Diagnoza: cały tor rozmowy głosowej — przeglądarka (HTTPS, dostęp do mikrofonu, zgoda, próbne nagranie) i serwer (proces asystenta,
   konta, rozpoznawanie i synteza mowy). Kontrole serwera nie wołają modelu: próbny start jednostki to `/bin/true` na koncie asystenta. --- */
const USTAWIENIA_ASYSTENTA_POZIOMY = { ok: ["ok", "Działa"], uwaga: ["uwaga", "Uwaga"], blad: ["krytyczne", "Nie działa"] };

async function ustawieniaAsystentaKontrolePrzegladarki() {
  const wynik = [];
  const dodaj = (klucz, nazwa, stan, opis, rada) => wynik.push({ klucz, nazwa, stan, opis, rada: rada || null });
  dodaj("https", "Bezpieczne połączenie (HTTPS)", window.isSecureContext ? "ok" : "blad",
    window.isSecureContext ? "Strona jest otwarta bezpiecznie, więc przeglądarka może udostępnić mikrofon." : "Strona nie jest otwarta przez HTTPS: przeglądarka blokuje mikrofon.",
    window.isSecureContext ? null : "Otwórz panel pod adresem https://diagnostyka.danaco-group.pl.");
  const api = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia);
  dodaj("api", "Dostęp do mikrofonu w przeglądarce", api && typeof MediaRecorder !== "undefined" ? "ok" : "blad",
    api ? (typeof MediaRecorder !== "undefined" ? "Przeglądarka umie nagrywać dźwięk." : "Przeglądarka nie umie nagrywać dźwięku (brak MediaRecorder).") : "Przeglądarka nie udostępnia mikrofonu tej stronie.",
    api && typeof MediaRecorder !== "undefined" ? null : "Użyj aktualnej przeglądarki Chrome, Edge albo Safari.");
  let zgoda = null;
  try { zgoda = navigator.permissions ? (await navigator.permissions.query({ name: "microphone" })).state : null; } catch (_) { zgoda = null; }
  dodaj("zgoda", "Zgoda na mikrofon", zgoda === "denied" ? "blad" : (zgoda === "granted" ? "ok" : "uwaga"),
    zgoda === "granted" ? "Strona ma zgodę na mikrofon." : (zgoda === "denied" ? "Zgoda na mikrofon jest zablokowana dla tej strony." : "Przeglądarka zapyta o zgodę przy pierwszym nagraniu."),
    zgoda === "denied" ? "Kliknij ikonę kłódki obok adresu strony i zezwól na mikrofon, potem odśwież stronę." : null);
  return wynik;
}

async function ustawieniaAsystentaProbaMikrofonu() {
  const d = USTAWIENIA_ASYSTENTA.diagnoza;
  d.proba = { trwa: true };
  ustawieniaAsystentaRysuj();
  let strumien = null;
  try {
    strumien = await navigator.mediaDevices.getUserMedia({ audio: true });
    const kontekst = new AudioContext();
    const analizator = kontekst.createAnalyser();
    kontekst.createMediaStreamSource(strumien).connect(analizator);
    const probki = new Float32Array(analizator.fftSize);
    let szczyt = 0;
    const koniec = performance.now() + 1500;
    await new Promise((gotowe) => {
      const krok = () => {
        analizator.getFloatTimeDomainData(probki);
        for (const x of probki) szczyt = Math.max(szczyt, Math.abs(x));
        if (performance.now() < koniec) requestAnimationFrame(krok); else gotowe();
      };
      krok();
    });
    kontekst.close();
    d.proba = { stan: szczyt > 0.01 ? "ok" : "uwaga", opis: szczyt > 0.01 ? "Mikrofon nagrywa (poziom szczytowy " + Math.min(100, Math.round(szczyt * 100)) + "%)." : "Mikrofon działa, ale przez 1,5 s był prawie cichy.",
      rada: szczyt > 0.01 ? null : "Powiedz coś w trakcie próby albo wybierz inny mikrofon w zakładce Mikrofon." };
  } catch (blad) {
    d.proba = { stan: "blad", opis: asystBladMikrofonu(blad), rada: null };
  } finally {
    if (strumien) for (const sciezka of strumien.getTracks()) sciezka.stop();
  }
  d.przegladarka = await ustawieniaAsystentaKontrolePrzegladarki();
  ustawieniaAsystentaRysuj();
}

async function ustawieniaAsystentaDiagnozuj() {
  const d = USTAWIENIA_ASYSTENTA.diagnoza;
  if (d.laduje) return;
  d.laduje = true;
  d.blad = null;
  ustawieniaAsystentaRysuj();
  const [przegladarka, serwer] = await Promise.all([ustawieniaAsystentaKontrolePrzegladarki(), ustawieniaAsystentaPobierz("/api/asystent/diagnoza")]);
  d.przegladarka = przegladarka;
  d.serwer = serwer.dane || null;
  d.blad = serwer.dane ? null : serwer.blad;
  d.laduje = false;
  ustawieniaAsystentaRysuj();
}

function ustawieniaAsystentaWierszDiagnozy(k) {
  const [poziom, tekst] = USTAWIENIA_ASYSTENTA_POZIOMY[k.stan] || USTAWIENIA_ASYSTENTA_POZIOMY.uwaga;
  return h("li", { klasa: "ustawienia-asystenta-diagnoza-wiersz", klucz: "ua|diag|" + k.klucz, "data-stan": k.stan },
    plakietka(poziom, tekst),
    h("div", { klasa: "ustawienia-asystenta-diagnoza-tresc" },
      h("strong", null, k.nazwa), h("span", null, k.opis), k.rada ? h("span", { klasa: "ustawienia-asystenta-diagnoza-rada" }, "Co zrobić: " + k.rada) : null));
}

function ustawieniaAsystentaWidokDiagnozy() {
  const d = USTAWIENIA_ASYSTENTA.diagnoza;
  const proba = d.proba && !d.proba.trwa ? [{ klucz: "proba", nazwa: "Próbne nagranie", stan: d.proba.stan, opis: d.proba.opis, rada: d.proba.rada }] : [];
  const przegladarka = (d.przegladarka || []).concat(proba);
  const serwer = d.serwer ? tablica(d.serwer.kontrole) : [];
  return [
    h("p", { klasa: "ustawienia-asystenta-wstep", klucz: "ua|diag-wstep" },
      "Sprawdza po kolei cały tor rozmowy głosowej: przeglądarkę i mikrofon, rozpoznawanie mowy, start procesu asystenta na serwerze i czytanie odpowiedzi. Kontrole nie wysyłają pytania do modelu."),
    h("p", { klasa: "ustawienia-asystenta-przyciski", klucz: "ua|diag-przyciski" },
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-maly", klucz: "ua|diag-sprawdz", disabled: d.laduje ? true : null, onclick: ustawieniaAsystentaDiagnozuj,
        opis: "Powtarza wszystkie kontrole przeglądarki i serwera. Niczego nie zmienia." }, d.laduje ? "Sprawdzam…" : "Sprawdź ponownie"),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "ua|diag-mikrofon", disabled: d.proba && d.proba.trwa ? true : null,
        onclick: ustawieniaAsystentaProbaMikrofonu, opis: "Włącza mikrofon na 1,5 s i mierzy poziom dźwięku; nagranie nie jest nigdzie wysyłane." }, d.proba && d.proba.trwa ? "Nagrywam 1,5 s…" : "Próbne nagranie")),
    h("h3", { klasa: "ustawienia-asystenta-diagnoza-tytul", klucz: "ua|diag-t1" }, "Przeglądarka"),
    przegladarka.length ? h("ul", { klasa: "ustawienia-asystenta-diagnoza", klucz: "ua|diag-p" }, przegladarka.map(ustawieniaAsystentaWierszDiagnozy)) : ustawieniaAsystentaLadowanie("Sprawdzam przeglądarkę…"),
    h("h3", { klasa: "ustawienia-asystenta-diagnoza-tytul", klucz: "ua|diag-t2" }, "Serwer"),
    d.blad ? ustawieniaAsystentaBlad(d.blad, ustawieniaAsystentaDiagnozuj)
      : (serwer.length ? h("ul", { klasa: "ustawienia-asystenta-diagnoza", klucz: "ua|diag-s" }, serwer.map(ustawieniaAsystentaWierszDiagnozy)) : ustawieniaAsystentaLadowanie("Sprawdzam serwer…")),
  ];
}

export function ustawieniaAsystentaUruchom() {
  oknoUstawienAsystenta.addEventListener("cancel", (e) => {
    const u = USTAWIENIA_ASYSTENTA;
    if (u.praca) { e.preventDefault(); return; }
    if (u.potwierdzenie) { e.preventDefault(); ustawieniaAsystentaAnulujPotwierdzenie(); }
  });
  oknoUstawienAsystenta.addEventListener("close", () => {
    const u = USTAWIENIA_ASYSTENTA;
    ustawieniaAsystentaZatrzymajOdsluch();
    u.potwierdzenie = null;
    u.podglad = null;
    const zrodlo = u.zrodlo;
    u.zrodlo = null;
    if (zrodlo && zrodlo.isConnected && zrodlo.getClientRects().length) zrodlo.focus();
  });
  // Ustawienia mikrofonu zmienione w innej karcie obowiązują także tutaj.
  window.addEventListener("storage", (e) => { if (e.key === USTAWIENIA_ASYSTENTA_KLUCZ_MIKROFONU) USTAWIENIA_ASYSTENTA.mikrofon = null; });
  if (navigator.mediaDevices && navigator.mediaDevices.addEventListener) {
    navigator.mediaDevices.addEventListener("devicechange", () => { if (oknoUstawienAsystenta.open) ustawieniaAsystentaWczytajUrzadzenia(); });
  }
}

/* --- dyktowanie do pola (jak useDyktowanie.ts w Nexusie): nagranie, rozpoznanie tym samym engine co rozmowa, tekst do poprawienia przed wysłaniem --- */
function asystUstawDyktowanie(stan) {
  ASYST.dyktowanie.stan = stan;
  asystRysujSterowanie();
}

function asystZwolnijDyktowanie() {
  const d = ASYST.dyktowanie;
  if (d.strumien) d.strumien.getTracks().forEach((sciezka) => sciezka.stop());
  d.strumien = null;
  d.nagrywarka = null;
}

async function asystPrzelaczDyktowanie(pole) {
  const d = ASYST.dyktowanie;
  if (d.stan === "nagrywanie") { d.nagrywarka.stop(); return; }
  if (d.stan !== "bezczynne" || ASYST.glos.aktywna || !asystMikrofonMozliwy()) return;
  d.pole = pole;
  // Do chwili zgody na mikrofon stan nie jest „bezczynne”: drugie kliknięcie nie otwiera drugiego strumienia, którego nikt by nie zwolnił.
  asystUstawDyktowanie("start");
  let strumien;
  try {
    strumien = await navigator.mediaDevices.getUserMedia({ audio: ustawieniaAsystentaAudio({ echoCancellation: true, noiseSuppression: true }) });
  } catch (blad) {
    if (d.stan === "start") asystUstawDyktowanie("bezczynne");
    powiadom(asystBladMikrofonu(blad), "blad");
    return;
  }
  // Dyktowanie anulowano (zmiana strony, wylogowanie), zanim przeglądarka oddała mikrofon.
  if (d.stan !== "start") { strumien.getTracks().forEach((sciezka) => sciezka.stop()); return; }
  d.strumien = strumien;
  const typ = asystTypNagrania();
  const nagrywarka = new MediaRecorder(d.strumien, typ ? { mimeType: typ } : undefined);
  d.kawalki = [];
  nagrywarka.ondataavailable = (e) => { if (e.data && e.data.size) d.kawalki.push(e.data); };
  nagrywarka.onstop = async () => {
    const nagranie = new Blob(d.kawalki, { type: typ || "audio/webm" });
    asystZwolnijDyktowanie();
    // Stuknięcie zamiast wypowiedzi: nie ma czego rozpoznawać.
    if (nagranie.size < ASYST_DYKTOWANIE_MIN_B) { asystUstawDyktowanie("bezczynne"); return; }
    asystUstawDyktowanie("rozpoznawanie");
    d.kontroler = new AbortController();
    try {
      const tekst = await asystRozpoznaj(nagranie, d.kontroler);
      if (tekst) asystWstawTekst(d.pole, tekst);
      else powiadom("Nic nie usłyszałem — spróbuj jeszcze raz.", "info");
    } catch (blad) {
      if (!(blad && blad.name === "AbortError")) powiadom(blad && blad.komunikatAsystenta ? blad.message : "Nie udało się rozpoznać wypowiedzi.", "blad");
    }
    d.kontroler = null;
    asystUstawDyktowanie("bezczynne");
  };
  d.nagrywarka = nagrywarka;
  nagrywarka.start();
  asystUstawDyktowanie("nagrywanie");
}

export function asystAnulujDyktowanie() {
  const d = ASYST.dyktowanie;
  if (d.kontroler) d.kontroler.abort();
  if (d.nagrywarka && d.nagrywarka.state !== "inactive") { d.nagrywarka.onstop = null; try { d.nagrywarka.stop(); } catch (_) { /* już zatrzymana */ } }
  asystZwolnijDyktowanie();
  if (d.stan !== "bezczynne") asystUstawDyktowanie("bezczynne");
}

/* Tekst z dyktowania i zaznaczenia ekranu dopisuje się do tego, co już jest w polu. */
function asystWstawTekst(pole, tekst) {
  if (!pole) return;
  pole.value = (pole.value.trim() ? pole.value.replace(/\s*$/, " ") : "") + tekst;
  pole.dispatchEvent(new Event("input"));
  pole.focus();
}

/* --- załączniki: pliki wysyłane do katalogu rozmowy na serwerze, asystent czyta je narzędziem Read --- */
function asystRozszerzenie(nazwa) {
  const kropka = nazwa.lastIndexOf(".");
  return kropka > 0 ? nazwa.slice(kropka + 1).toLowerCase() : "";
}

function asystSprawdzPlik(plik) {
  const rozszerzenie = asystRozszerzenie(plik.name);
  const obraz = ASYST_ZALACZNIKI.obrazy.includes(rozszerzenie);
  if (!obraz && !ASYST_ZALACZNIKI.tekst.includes(rozszerzenie)) return ASYST_BLEDY["zalacznik-niedozwolony"];
  if (plik.size === 0) return "Plik „" + plik.name + "” jest pusty.";
  if (plik.size > (obraz ? ASYST_ZALACZNIKI.obrazMaksB : ASYST_ZALACZNIKI.tekstMaksB)) return ASYST_BLEDY["zalacznik-za-duzy"];
  return "";
}

async function asystDolaczPliki(pliki) {
  for (const plik of Array.from(pliki)) {
    if (ASYST.zalaczniki.length >= ASYST_ZALACZNIKI.maksSztuk) { powiadom("Do jednego pytania można dołączyć najwyżej " + ASYST_ZALACZNIKI.maksSztuk + " plików.", "info"); break; }
    const blad = asystSprawdzPlik(plik);
    if (blad) { powiadom(blad, "blad"); continue; }
    const wpis = { nazwa: plik.name, stan: "wysyla", serwerowa: "" };
    ASYST.zalaczniki.push(wpis);
    asystRysujZalaczniki();
    try {
      const adres = "/api/asystent/plik?nazwa=" + encodeURIComponent(plik.name) + (ASYST.rozmowa ? "&rozmowa=" + ASYST.rozmowa : "");
      const odp = await asystZadanie(adres, undefined, { surowe: plik, naglowki: { "Content-Type": plik.type || "application/octet-stream" } });
      if (!odp.ok) { const b = await asystBlad(odp); throw Object.assign(new Error(b.komunikat), { komunikatAsystenta: true }); }
      const dane = await odp.json();
      asystZapamietajRozmowe(dane.rozmowa);
      Object.assign(wpis, { stan: "gotowy", serwerowa: dane.nazwa });
    } catch (b) {
      ASYST.zalaczniki = ASYST.zalaczniki.filter((z) => z !== wpis);
      powiadom(b && b.komunikatAsystenta ? b.message : "Nie udało się wysłać pliku „" + plik.name + "”. Sprawdź połączenie i spróbuj jeszcze raz.", "blad");
    }
    asystRysujZalaczniki();
  }
}

function asystUsunZalacznik(wpis) {
  ASYST.zalaczniki = ASYST.zalaczniki.filter((z) => z !== wpis);
  asystRysujZalaczniki();
}

export function asystRysujZalaczniki() {
  for (const miejsce of document.querySelectorAll("[data-asystent-zalaczniki]")) {
    miejsce.hidden = ASYST.zalaczniki.length === 0;
    miejsce.replaceChildren(...ASYST.zalaczniki.map((z) => h("span", { klasa: "asystent-zalacznik", "data-stan": z.stan },
      h("span", { klasa: "asystent-zalacznik-nazwa" }, z.stan === "wysyla" ? z.nazwa + " (wysyłam…)" : z.nazwa),
      h("button", { type: "button", etykieta: "Usuń załącznik " + z.nazwa, opis: "Usuwa plik z tego pytania.", onclick: () => asystUsunZalacznik(z) }, ikona("zamknij")))));
  }
  asystOdswiezPrzyciskWyslij();
}

/* --- pasek i okno: przeciąganie, menu „+”, klawiatura --- */

/* Przeciąganie okna za dowolne miejsce uchwytu poza elementami z `pomin`; ruch dalej niż kilka pikseli to przeciąganie i wtedy kliknięcie na końcu jest połykane. */
function asystPrzygotujPrzeciaganie(uchwyt, opcje) {
  const okno = id("asystent-okno");
  let stan = null;
  const ruch = (e) => {
    if (!stan || e.pointerId !== stan.wskaznik) return;
    const dx = e.clientX - stan.x0;
    const dy = e.clientY - stan.y0;
    if (!stan.przesuniety && Math.hypot(dx, dy) > ASYST_GLOS.ruchPx) {
      stan.przesuniety = true;
      okno.classList.add("asystent-przeciaganie");
    }
    if (stan.przesuniety) asystPrzesunOkno({ x: stan.poz0.x + dx, y: stan.poz0.y + dy }, false);
  };
  const zakoncz = (e) => {
    if (!stan || e.pointerId !== stan.wskaznik) return;
    const s = stan;
    stan = null;
    document.removeEventListener("pointermove", ruch);
    document.removeEventListener("pointerup", zakoncz);
    document.removeEventListener("pointercancel", zakoncz);
    okno.classList.remove("asystent-przeciaganie");
    if (!s.przesuniety) return;
    // Puszczenie po przeciągnięciu nie jest kliknięciem przycisku, za który chwycono.
    const pomin = (zdarzenie) => { zdarzenie.preventDefault(); zdarzenie.stopPropagation(); };
    document.addEventListener("click", pomin, { capture: true, once: true });
    setTimeout(() => document.removeEventListener("click", pomin, true), 0);
    asystZapiszUstawienia();
  };
  uchwyt.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || (opcje.pomin && e.target.closest(opcje.pomin)) || asystPelnaSzerokosc()) return;
    stan = { x0: e.clientX, y0: e.clientY, poz0: asystPolozenieBiezace(), przesuniety: false, wskaznik: e.pointerId };
    document.addEventListener("pointermove", ruch);
    document.addEventListener("pointerup", zakoncz);
    document.addEventListener("pointercancel", zakoncz);
  });
}

/* Przesuwanie z klawiatury: Shift ze strzałkami na pasku, pigułce i przycisku „Przesuń”; w polu tekstowym Shift ze strzałkami zaznacza tekst, więc tam nie działa. */
function asystPrzesunKlawiatura(e) {
  if (e.target.closest && e.target.closest("textarea, select")) return false;
  const krok = ASYST_KROK_PRZESUNIECIA;
  const kroki = { ArrowLeft: [-krok, 0], ArrowRight: [krok, 0], ArrowUp: [0, -krok], ArrowDown: [0, krok] }[e.key];
  if (!kroki || !e.shiftKey) return false;
  e.preventDefault();
  const p = asystPolozenieBiezace();
  asystPrzesunOkno({ x: p.x + kroki[0], y: p.y + kroki[1] }, true);
  return true;
}

export function asystZamknijMenu() {
  if (!ASYST.menuPole) return;
  ASYST.menuPole = null;
  for (const menu of document.querySelectorAll("[data-asystent-menu]")) menu.hidden = true;
  for (const przycisk of document.querySelectorAll("[data-asystent-plus]")) przycisk.setAttribute("aria-expanded", "false");
}

function asystZaznaczenieEkranu() {
  return (window.getSelection ? String(window.getSelection()).trim() : "") || ASYST.zaznaczenie;
}

function asystWstawZaznaczenie(pole) {
  const zaznaczenie = asystZaznaczenieEkranu();
  if (!zaznaczenie) return;
  const cytat = asystSkroc(zamaskujTekst(zaznaczenie), ASYST_LIMITY.zaznaczenie).split("\n").map((w) => "> " + w).join("\n");
  asystWstawTekst(pole, (pole.value.trim() ? "\n" : "") + cytat + "\n");
}

function asystOtworzMenu(przycisk, nazwaPola) {
  const otwarte = ASYST.menuPole === nazwaPola;
  asystZamknijMenu();
  if (otwarte) return;
  const menu = przycisk.parentElement.querySelector("[data-asystent-menu]");
  menu.hidden = false;
  przycisk.setAttribute("aria-expanded", "true");
  ASYST.menuPole = nazwaPola;
  const zaznaczenie = menu.querySelector("[data-asystent-menu-zaznaczenie]");
  if (zaznaczenie) zaznaczenie.disabled = !asystZaznaczenieEkranu();
  const pierwszy = menu.querySelector("button:not(:disabled)");
  if (pierwszy) pierwszy.focus();
}

/* Przycisk „+” z menu funkcji dodatkowych: w pasku komplet, w panelu tylko załączniki. */
function asystBudujPlus(nazwaPola, pole, pelne) {
  const przycisk = h("button", { type: "button", klasa: nazwaPola === "pasek" ? "asystent-pasek-przycisk" : "przycisk-ikona asystent-przycisk-ikona asystent-ikona", "data-asystent-plus": "",
    "aria-haspopup": "menu", "aria-expanded": "false", etykieta: "Dodatkowe funkcje", opis: "Menu: dołącz plik albo zaznaczenie z ekranu" + (pelne ? ", nowa rozmowa, panel boczny, zwinięcie paska, pasek na wierzchu i ustawienia asystenta." : "."),
    onclick: () => asystOtworzMenu(przycisk, nazwaPola) }, ikona("plus"));
  const pozycje = [
    ["zalacznik", "Dołącz plik", "Wysyła obraz albo plik tekstowy (np. log, JSON, YAML) do tej rozmowy; asystent przeczyta go przy następnym pytaniu.", () => id("asystent-plik-wejscie").click(), {}],
    ["zaznaczenie", "Dołącz zaznaczenie z ekranu", "Wstawia do pola jako cytat tekst, który zaznaczyłeś na stronie.", () => asystWstawZaznaczenie(pole()), { "data-asystent-menu-zaznaczenie": "" }],
  ];
  if (pelne) {
    pozycje.push(
      ["nowa", "Nowa rozmowa", "Czyści rozmowę i załączniki; asystent nie pamięta wtedy wcześniejszych pytań.", asystNowaRozmowa, {}],
      ["panel", "Otwórz panel", "Otwiera panel boczny z pełną historią rozmowy.", () => asystZmienWidok("panel", true), {}],
      ["szewron", "Zwiń pasek", "Zostawia małą pigułkę z przyciskiem pola i rozmowy głosowej.", () => asystZwinPasek(true, true), {}],
      ["na-wierzchu", "Pasek na wierzchu", PASEK_WIERZCH_OPIS, pasekWierzchPrzelacz, { "data-pasek-wierzch-menu": "", "aria-keyshortcuts": "Control+Alt+P" }],
      ["ustawienia", "Ustawienia asystenta", "Historia rozmów i pamięć, głos, mikrofon i instrukcja systemowa asystenta.", () => ustawieniaAsystentaOtworz(null, przycisk), { "aria-haspopup": "dialog" }],
    );
  }
  const menu = h("div", { klasa: "asystent-menu", rola: "menu", "data-asystent-menu": "", "aria-label": "Dodatkowe funkcje asystenta", hidden: true,
    onkeydown: (e) => {
      const aktywne = Array.from(menu.querySelectorAll("button:not(:disabled)"));
      const i = aktywne.indexOf(document.activeElement);
      if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); asystZamknijMenu(); przycisk.focus(); }
      else if (e.key === "ArrowDown") { e.preventDefault(); aktywne[(i + 1) % aktywne.length].focus(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); aktywne[(i - 1 + aktywne.length) % aktywne.length].focus(); }
      else if (e.key === "Tab") asystZamknijMenu();
    } },
  pozycje.map(([ikonka, etykieta, opis, akcja, atrybuty]) => h("button", Object.assign({ type: "button", rola: "menuitem", opis, onclick: () => { asystZamknijMenu(); akcja(); } }, atrybuty), ikona(ikonka), etykieta)));
  return h("div", { klasa: "asystent-menu-opakowanie" }, przycisk, menu);
}

function asystPrzygotujPole(pole, wyslij) {
  const dopasuj = () => { pole.style.height = "auto"; pole.style.height = Math.min(pole.scrollHeight, 140) + "px"; asystOdswiezPrzyciskWyslij(); };
  pole.addEventListener("input", dopasuj);
  pole.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); wyslij(); }
  });
}

/* Wysłanie z paska: odpowiedź płynie do panelu bocznego (ma historię, kroki pracy i przyciski napraw), więc panel otwiera się sam. */
async function asystWyslijZPaska() {
  const pole = id("asystent-pole-pasek");
  const tresc = pole.value.trim();
  if (!asystMoznaWyslac(tresc)) return;
  pole.value = "";
  pole.style.height = "auto";
  asystZmienWidok("panel", true);
  await asystWyslij(tresc, { glos: false });
}

async function asystWyslijZPanelu() {
  const pole = id("asystent-pole");
  const tresc = pole.value.trim();
  if (!asystMoznaWyslac(tresc)) return;
  pole.value = "";
  pole.style.height = "auto";
  await asystWyslij(tresc, { glos: false });
}

/* --- panel: zmiana szerokości i budowa --- */
export function asystUstawSzerokosc(szerokosc, zapisz) {
  const maks = Math.min(ASYST_SZEROKOSC.max, Math.round(window.innerWidth * 0.6));
  ASYST.szerokosc = zakres(Math.round(szerokosc), ASYST_SZEROKOSC.min, Math.max(ASYST_SZEROKOSC.min, maks));
  document.documentElement.style.setProperty("--asystent-szerokosc", ASYST.szerokosc + "px");
  const uchwyt = id("asystent-uchwyt");
  uchwyt.setAttribute("aria-valuenow", String(ASYST.szerokosc));
  uchwyt.setAttribute("aria-valuemax", String(Math.max(ASYST_SZEROKOSC.min, maks)));
  if (zapisz) asystZapiszUstawienia();
}

function asystPrzygotujUchwyt() {
  const uchwyt = id("asystent-uchwyt");
  uchwyt.setAttribute("aria-valuemin", String(ASYST_SZEROKOSC.min));
  let start = null;
  uchwyt.addEventListener("pointerdown", (e) => {
    start = { x: e.clientX, szerokosc: ASYST.szerokosc };
    uchwyt.setPointerCapture(e.pointerId);
    document.body.classList.add("asystent-zmiana-szerokosci");
  });
  uchwyt.addEventListener("pointermove", (e) => { if (start) asystUstawSzerokosc(start.szerokosc + (start.x - e.clientX), false); });
  const koniec = () => { if (!start) return; start = null; document.body.classList.remove("asystent-zmiana-szerokosci"); asystZapiszUstawienia(); };
  uchwyt.addEventListener("pointerup", koniec);
  uchwyt.addEventListener("pointercancel", koniec);
  uchwyt.addEventListener("keydown", (e) => {
    const zmiana = { ArrowLeft: 24, ArrowRight: -24, Home: ASYST_SZEROKOSC.min - ASYST.szerokosc, End: ASYST_SZEROKOSC.max - ASYST.szerokosc }[e.key];
    if (zmiana === undefined) return;
    e.preventDefault();
    asystUstawSzerokosc(ASYST.szerokosc + zmiana, true);
  });
}

function asystPrzyciskIkona(nazwa, etykieta, opis, onclick, atrybuty) {
  return h("button", Object.assign({ type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona asystent-ikona", etykieta, opis, onclick }, atrybuty || {}), ikona(nazwa));
}

export function asystBudujPanel() {
  const panel = id("asystent-panel");
  const pole = h("textarea", { id: "asystent-pole", rows: "1", maxlength: String(ASYST_LIMITY.pytanie), placeholder: "Zapytaj o stan serwerów…", enterkeyhint: "send", "aria-label": "Pytanie do asystenta" });
  panel.replaceChildren(
    h("div", { klasa: "asystent-uchwyt", id: "asystent-uchwyt", rola: "separator", "aria-orientation": "vertical", tabindex: "0", etykieta: "Szerokość panelu asystenta",
      "aria-valuenow": String(ASYST.szerokosc), opis: "Przeciągnij, żeby zmienić szerokość panelu. Na klawiaturze użyj strzałek w lewo i w prawo." }),
    h("div", { klasa: "asystent-naglowek" },
      h("div", { klasa: "asystent-tytuly" }, h("h2", { id: "asystent-tytul" }, "Asystent"), h("p", { klasa: "asystent-konto", id: "asystent-konto", tabindex: "0" })),
      h("div", { klasa: "asystent-narzedzia" },
        asystPrzyciskIkona("nowa", "Nowa rozmowa", "Czyści rozmowę i zaczyna od początku. Asystent nie pamięta wtedy wcześniejszych pytań.", asystNowaRozmowa),
        asystPrzyciskIkona("fala", "Rozmowa głosowa", "Chowa panel, otwiera małe okno z rozmową głosową i podglądem tego, co asystent widzi na ekranie, i od razu włącza mikrofon. Historia zostaje w panelu.", asystPrzelaczRozmoweGlosowa, { "data-asystent-tryb-glosowy": "", hidden: true }),
        asystPrzyciskIkona("zamknij", "Zamknij panel", "Chowa panel i zostawia pływający pasek asystenta. Rozmowa zostaje do wylogowania.", () => asystZmienWidok("pasek", true)))),
    h("div", { klasa: "asystent-rozmowa", id: "asystent-rozmowa", rola: "log", "aria-live": "polite", "aria-label": "Rozmowa z asystentem", tabindex: "0" }),
    h("form", { klasa: "asystent-formularz", id: "asystent-formularz", novalidate: true, autocomplete: "off" },
      h("div", { klasa: "asystent-zalaczniki", "data-asystent-zalaczniki": "", hidden: true }),
      h("div", { klasa: "asystent-pole-wiersz" }, asystBudujPlus("panel", () => pole, false), pole),
      h("div", { klasa: "asystent-przyciski" },
        h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona asystent-ikona", "data-asystent-dyktuj": "", etykieta: "Dyktuj pytanie", hidden: true, onclick: () => asystPrzelaczDyktowanie(pole) }, ikona("mikrofon")),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", "data-asystent-zatrzymaj": "", hidden: true, "aria-disabled": "true", onclick: asystZatrzymajOdpowiedz, opis: "Przerywa odpowiedź asystenta. To, co zdążył napisać, zostaje." }, ikona("stop"), "Zatrzymaj"),
        h("button", { type: "submit", klasa: "przycisk okno-przycisk", "data-asystent-wyslij": "", opis: "Wysyła pytanie razem z opisem tego, co masz teraz na ekranie. Enter wysyła, Shift+Enter dodaje nowy wiersz." }, ikona("wyslij"), "Wyślij"))));
  asystPrzygotujPole(pole, asystWyslijZPanelu);
  id("asystent-formularz").addEventListener("submit", (e) => { e.preventDefault(); asystWyslijZPanelu(); });
  asystPrzygotujUchwyt();
  panel.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !ASYST.menuPole && !document.querySelector("dialog[open]")) { e.preventDefault(); asystZmienWidok("pasek", true); }
  });
}

/* Pasek: jedna pływająca forma (ciemna pigułka). Rozwinięty ma uchwyt, menu „+”, pole pytania, dyktowanie, wysłanie i rozmowę głosową; zwinięty to pigułka z przyciskiem pola i rozmowy głosowej. */
function asystBudujPasek() {
  const pole = h("textarea", { id: "asystent-pole-pasek", rows: "1", maxlength: String(ASYST_LIMITY.pytanie), placeholder: "Napisz do asystenta…", enterkeyhint: "send", "aria-label": "Pytanie do asystenta" });
  const przyciskGlosu = (atrybuty) => h("button", Object.assign({ type: "button", klasa: "asystent-pasek-przycisk asystent-glos", "data-asystent-glos": "", etykieta: "Rozmowa głosowa", "aria-keyshortcuts": "Control+Shift+Space", hidden: true, onclick: asystPrzelaczRozmoweGlosowa }, atrybuty || {}), ikona("fala"));
  const przyciskWyciszenia = () => h("button", { type: "button", klasa: "asystent-pasek-przycisk", "data-asystent-wycisz": "", etykieta: "Wycisz mikrofon", "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+Space", hidden: true, onclick: asystPrzelaczWyciszenie }, ikona("mikrofon-wyciszony"));
  const pasek = h("div", { klasa: "asystent-pasek", id: "asystent-pasek", rola: "group", "aria-label": "Pasek asystenta", hidden: true },
    h("div", { klasa: "asystent-zalaczniki", "data-asystent-zalaczniki": "", hidden: true }),
    h("div", { klasa: "asystent-pasek-wiersz" },
      h("button", { type: "button", klasa: "asystent-pasek-przycisk", "data-asystent-przesun": "", etykieta: "Przesuń pasek", opis: "Przeciągnij pasek albo naciśnij Shift ze strzałkami, żeby go przesunąć.", "aria-keyshortcuts": "Shift+ArrowLeft Shift+ArrowRight Shift+ArrowUp Shift+ArrowDown" }, ikona("przesun")),
      asystBudujPlus("pasek", () => pole, true),
      pole,
      h("button", { type: "button", klasa: "asystent-pasek-przycisk", "data-asystent-dyktuj": "", etykieta: "Dyktuj pytanie", hidden: true, onclick: () => asystPrzelaczDyktowanie(pole) }, ikona("mikrofon")),
      h("button", { type: "button", klasa: "asystent-pasek-przycisk", id: "asystent-wyslij-pasek", "data-asystent-wyslij-pasek": "", etykieta: "Wyślij pytanie", opis: "Wysyła pytanie razem z opisem ekranu; odpowiedź pojawia się w panelu bocznym. Enter wysyła, Shift+Enter dodaje nowy wiersz.", hidden: true, onclick: asystWyslijZPaska }, ikona("wyslij")),
      h("span", { klasa: "asystent-pasek-linia", "aria-hidden": "true" }),
      przyciskGlosu(),
      przyciskWyciszenia()));
  const zwiniety = h("div", { klasa: "asystent-pasek-zwiniety", id: "asystent-pasek-zwiniety", rola: "group", "aria-label": "Asystent", hidden: true },
    h("button", { type: "button", klasa: "asystent-pasek-przycisk", id: "asystent-pasek-rozwin", etykieta: "Napisz do asystenta", opis: "Rozwija pasek z polem pytania. Przeciągnij, żeby przesunąć pigułkę.", onclick: () => asystZwinPasek(false, true) }, ikona("nowa")),
    h("span", { klasa: "asystent-pasek-linia", "aria-hidden": "true" }),
    przyciskGlosu(),
    przyciskWyciszenia());
  asystPrzygotujPole(pole, asystWyslijZPaska);
  for (const element of [pasek, zwiniety]) {
    asystPrzygotujPrzeciaganie(element, { pomin: "textarea, .asystent-menu" });
    element.addEventListener("keydown", asystPrzesunKlawiatura);
  }
  pasek.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && ASYST.menuPole) { e.preventDefault(); const plus = pasek.querySelector("[data-asystent-plus]"); asystZamknijMenu(); plus.focus(); }
  });
  return [pasek, zwiniety];
}

export function asystBudujOkno() {
  const okno = id("asystent-okno");
  const [pasek, zwiniety] = asystBudujPasek();
  const przesun = h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona", "data-asystent-przesun": "", etykieta: "Przesuń okno",
    opis: "Przeciągnij nagłówek okna albo naciśnij Shift ze strzałkami, żeby je przesunąć. „Przypnij w rogu” przenosi okno do rogu ekranu.",
    onkeydown: (e) => { asystPrzesunKlawiatura(e); } }, ikona("przesun"));
  const naglowekKarty = h("div", { klasa: "asystent-karta-naglowek", id: "asystent-karta-naglowek" },
    przesun,
    h("h2", { id: "asystent-okno-tytul" }, "Asystent głosowy"),
    asystPrzyciskIkona("przypnij", "Przypnij w rogu", "Przenosi okno do kolejnego rogu ekranu: prawy dolny, lewy dolny, lewy górny, prawy górny.", asystPrzypnijWRogu, { "data-asystent-przypnij": "" }),
    asystPrzyciskIkona("na-wierzchu", "Pasek na wierzchu", PASEK_WIERZCH_OPIS, pasekWierzchPrzelacz, { "data-pasek-wierzch-przycisk": "", "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+P" }),
    asystPrzyciskIkona("szewron", "Pokaż szczegóły", "", asystPrzelaczSzczegolyPaska, { id: "asystent-przelacznik-szczegolow", klasa: "przycisk-ikona asystent-przycisk-ikona asystent-ikona asystent-przelacznik-szczegolow", "aria-expanded": "false", "aria-controls": "asystent-szczegoly" }),
    asystPrzyciskIkona("szewron-podwojny", "Powiększ zapis rozmowy", "Rozciąga okno i zapis rozmowy na większą część ekranu, żeby wygodnie czytać odpowiedzi; drugie kliknięcie wraca do zwykłego rozmiaru.", asystPrzelaczZapisDuzy, { id: "asystent-przelacznik-zapisu", "aria-pressed": "false" }),
    asystPrzyciskIkona("panel", "Panel boczny", "Wraca do panelu z rozmową tekstową i pełną historią.", asystPrzelaczTryb),
    asystPrzyciskIkona("zamknij", "Zwiń do paska", "Chowa okno i zostawia pływający pasek; rozmowa głosowa trwa dalej. Escape robi to samo (w czasie czytania odpowiedzi najpierw je przerywa).", () => asystZmienWidok("pasek", true)));
  okno.replaceChildren(
    pasek,
    zwiniety,
    h("div", { klasa: "asystent-karta", id: "asystent-karta", rola: "dialog", "aria-modal": "false", "aria-labelledby": "asystent-okno-tytul", tabindex: "-1", hidden: true },
      naglowekKarty,
      h("div", { klasa: "asystent-sterowanie" },
        h("div", { klasa: "asystent-wskaznik asystent-glos", id: "asystent-wskaznik", "aria-hidden": "true" }, ikona("fala")),
        h("p", { klasa: "asystent-stan-tekst", id: "asystent-stan-tekst" }, "Gotowy"),
        h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona asystent-glos", id: "asystent-glos-okna", "data-asystent-glos": "", etykieta: "Rozmowa głosowa", "aria-keyshortcuts": "Control+Shift+Space", hidden: true, onclick: asystPrzelaczRozmoweGlosowa }, ikona("mikrofon")),
        h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona", id: "asystent-wycisz-okna", "data-asystent-wycisz": "", etykieta: "Wycisz mikrofon", "aria-pressed": "false", "aria-keyshortcuts": "Control+Alt+Space", hidden: true, onclick: asystPrzelaczWyciszenie }, ikona("mikrofon-wyciszony")),
        h("button", { type: "button", klasa: "przycisk-ikona asystent-przycisk-ikona", "data-asystent-stop": "", disabled: true, etykieta: "Zatrzymaj odpowiedź", onclick: asystZatrzymajRozmowe,
          opis: "Przerywa przetwarzanie pytania albo czytanie odpowiedzi; rozmowa głosowa trwa i mikrofon słucha dalej." }, ikona("stop"))),
      h("div", { klasa: "asystent-zacznij-glos", id: "asystent-zacznij-glos-wiersz", hidden: true },
        h("p", null, "Przeglądarka włącza mikrofon i dźwięk dopiero po kliknięciu."),
        h("button", { type: "button", klasa: "przycisk okno-przycisk", id: "asystent-zacznij-glos", onclick: asystZacznijPoGescie }, ikona("mikrofon"), "Zacznij rozmowę głosową")),
      h("div", { klasa: "asystent-glos-wybor", id: "asystent-glos-wybor-wiersz", hidden: true },
        h("label", { for: "asystent-glos-wybor" }, "Głos"),
        h("select", { id: "asystent-glos-wybor", etykieta: "Głos asystenta", opis: "Głos, którym asystent czyta odpowiedzi (Google Chirp 3 HD; wybór zapamiętuje ta przeglądarka).",
          onchange: (e) => asystZapamietajGlos(e.target.value) })),
      h("div", { klasa: "asystent-szczegoly", id: "asystent-szczegoly" },
        h("div", { klasa: "asystent-transkrypcja", id: "asystent-transkrypcja", rola: "region", etykieta: "Ostatnie pytanie i odpowiedź", tabindex: "0" }),
        h("details", { klasa: "asystent-kontekst", open: true },
          h("summary", null, "Kontekst"),
          h("dl", { id: "asystent-kontekst-lista" })))));
  asystPrzygotujPrzeciaganie(id("asystent-karta-naglowek"), { pomin: "button:not([data-asystent-przesun])" });
  // Wysokość okna zmienia się, gdy dochodzi lista głosów albo transkrypcja, więc położenie liczy się od nowa.
  new ResizeObserver(() => asystUmiescOkno()).observe(okno);
  asystRysujSzczegolyPaska();
  asystRysujTranskrypcje();
  okno.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !id("asystent-karta").hidden && !document.querySelector("dialog[open]")) { e.preventDefault(); asystZmienWidok("pasek", true); }
  });
  const plik = id("asystent-plik-wejscie");
  plik.setAttribute("accept", ASYST_ZALACZNIKI.obrazy.concat(ASYST_ZALACZNIKI.tekst).map((r) => "." + r).join(","));
  plik.addEventListener("change", () => { const pliki = Array.from(plik.files); plik.value = ""; asystDolaczPliki(pliki); });
  document.addEventListener("pointerdown", (e) => { if (ASYST.menuPole && !(e.target.closest && e.target.closest(".asystent-menu-opakowanie"))) asystZamknijMenu(); }, true);
}

/* Podgląd kontekstu odświeża się po zmianie widoku, zaznaczenia i otwartych okien; zaznaczenie jest zapamiętywane, bo wpisanie pytania kasuje je na stronie. */
export function asystSledzZmianyKontekstu() {
  document.addEventListener("selectionchange", () => {
    const wybor = window.getSelection();
    const tekst = String(wybor).trim();
    const wAsystencie = (el) => !!(el && el.closest && el.closest("#asystent-panel, #asystent-okno"));
    if (tekst) {
      const wezel = wybor.anchorNode;
      if (!wAsystencie(wezel && (wezel.nodeType === 1 ? wezel : wezel.parentElement))) ASYST.zaznaczenie = tekst;
    } else if (!wAsystencie(document.activeElement)) {
      ASYST.zaznaczenie = "";
    }
    asystPlanujKontekst();
  });
  window.addEventListener("hashchange", () => { ASYST.zaznaczenie = ""; asystPlanujKontekst(); });
  const obserwator = new MutationObserver(asystPlanujKontekst);
  obserwator.observe(id("widok"), { childList: true, subtree: true, characterData: true });
  obserwator.observe(document.body, { attributes: true, attributeFilter: ["open"], subtree: true });
}

export function asystPoZmianieSesji() {
  if (!ASYST.gotowy) return;
  if (!app.sesja) {
    if (ASYST.kontroler) ASYST.kontroler.abort();
    asystZakonczRozmoweGlosowa();
    asystAnulujDyktowanie();
    pasekWierzchZamknij();
    ustawieniaAsystentaZamknij();
    ASYST.stan = null;
    ASYST.glosy = null;
    // Identyfikator zostaje w przeglądarce: po ponownym zalogowaniu ten sam właściciel wraca do ostatniej rozmowy.
    ASYST.rozmowa = null;
    ASYST.przywrocona = false;
    ASYST.wiadomosci = [];
    ASYST.zalaczniki = [];
    ASYST.konto = null;
    asystRysujZalaczniki();
    asystRysujRozmowe();
    asystUstawWidocznosc();
    return;
  }
  asystPobierzStan();
}
