import { CZAS, app } from "../../wspolne/stale.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { tablica } from "../../wspolne/formatowanie.js";
import { cyklTeraz } from "../../wspolne/komunikacja.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { pokazWartosc } from "../../wspolne/config-model.js";
import { plikiRoznicZlozonych } from "../../wspolne/roznice-model.js";
import { kontekstWdrozenia } from "../../wspolne/config-akcje.js";
import { kontekstWdrozeniaPolityki, kontekstZapisuZasobu, kontekstZastosowaniaZmiennych } from "../../wspolne/config-zasoby-akcje.js";
import { errorReason } from "../../wspolne/resource-model.js";
import { confirmAction } from "../confirm/confirm.js";
import { factList } from "../fact-list/fact-list.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi, otworzOknoAkcji, zadanieUslugi } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { powiadom } from "../powiadomienie/powiadomienie.js";
import { powodBlokadyNapraw } from "../przycisk/przycisk.js";
import { resourceView } from "../resource-state/resource-state.js";
import { rozwijanyBlok } from "../rozwijany-blok/rozwijany-blok.js";
import { section } from "../section/section.js";
import { widokRoznic } from "../roznice/roznice.js";
import { komunikat } from "../komunikat/komunikat.js";

/* ---------- Wspólne dla widoków Danaco Config i narzędzi (Zlecenia, Wydania, Koszty, Konta modelu, Dostępy) ----------
   - `zasobZWpisu(wpis, ponow)`: wpis pamięci odczytów (`dane`, `blad`, `trwa`, `pobrano`) jako `Resource`, żeby widok rysował stany klockiem `resource-state`;
   - `potwierdzAkcje(kontekst)`: czynność usługi (przygotuj → okno potwierdzenia `confirm` → wykonaj) z tym samym kontekstem co dawne okno naprawy; czynności z hasłem
     (usługa odpowiada `wymaga_hasla`) idą dawnym oknem, bo okno potwierdzenia nie ma pola hasła (zgłoszenie do klocka);
   - `blokPodgladuZasobu(stan, opcje)`: podgląd zmiany spoza katalogu miejsca (ryzyko, różnice, złożone pliki) z przyciskiem „Zapisz zmianę…”. */
const OCENY_RYZYKA_PODGLADU = { niskie: "ok", srednie: "uwaga", wysokie: "krytyczne" };
const ODWRACALNE = { tak: "yes", czesciowo: "partly", nie: "no" };

/* Wpis pamięci odczytów jako zasób: bez danych „idle” znaczy, że pobranie dopiero ruszy, więc pokazuje szkielet. */
export function zasobZWpisu(wpis, ponow) {
  const dane = wpis.dane === undefined ? null : wpis.dane;
  const mamy = dane !== null;
  const stan = wpis.trwa ? (mamy ? "refreshing" : "loading") : (wpis.blad ? "error" : (mamy ? "ready" : "loading"));
  return { state: stan, data: dane, error: wpis.blad ? { message: errorReason(wpis.blad), code: wpis.kod || null } : null, fetchedAt: wpis.pobrano || null, source: "manual", reload: ponow || null };
}

/* Stan odczytu bez danych (ładowanie albo błąd z „Spróbuj ponownie”) jednym klockiem `resource-state`; `co` to rzecz po „pobrać”. */
export function stanOdczytu(wpis, ponow, co, klucz) {
  return resourceView(zasobZWpisu(wpis, ponow), { key: klucz, what: co, height: 160 });
}

/* ----- potwierdzenie czynności usługi ----- */
function odwracalnosc(odp, k) {
  const tekst = (odp && typeof odp.cofniecie === "string" && odp.cofniecie) || k.cofniecie || "";
  const wartosc = ODWRACALNE[odp && odp.odwracalne] || k.odwracalne || (/^\s*tak\b/i.test(tekst) ? "yes" : (/^\s*nie\b/i.test(tekst) ? "no" : "partly"));
  return { value: wartosc, note: tekst };
}

function opisRyzyka(odp, k) {
  const poziom = odp && ["niskie", "srednie", "wysokie"].includes(odp.ryzyko) ? odp.ryzyko : k.ryzyko.poziom;
  const opis = odp && typeof odp.ryzyko_opis === "string" && odp.ryzyko_opis.includes("—") ? odp.ryzyko_opis.replace(/^[^—]*—\s*/, "") : null;
  return { level: poziom, reason: opis ? opis.charAt(0).toUpperCase() + opis.slice(1) : (odp && odp.ryzyko === poziom ? "Ocena usługi diagnostyki." : k.ryzyko.powod) };
}

function faktyPotwierdzenia(odp, k) {
  const serwerowe = tablica(odp && odp.szczegoly).filter((x) => x && typeof x.etykieta === "string" && x.etykieta !== "Serwer" && x.wartosc !== null && x.wartosc !== undefined);
  const fakty = serwerowe.length ? [["Serwer", k.serwer]].concat(serwerowe.map((x) => [x.etykieta, String(x.wartosc)])) : tablica(k.fakty).map((f) => [f[0], f[1]]);
  const ostrzezenia = tablica(odp && odp.ostrzezenia).filter((x) => typeof x === "string" && x);
  const coSieStanie = ostrzezenia.length ? ostrzezenia : tablica(k.coSieStanie);
  const krytyczne = (odp && typeof odp.krytyczne === "string" && odp.krytyczne) || (typeof k.krytyczne === "string" && k.krytyczne) || null;
  const uwagi = (ostrzezenia.length ? [] : tablica(k.ostrzezenia)).concat(tablica(k.dodatkowe));
  return fakty.concat(coSieStanie.length ? [["Co się stanie", coSieStanie.join(" ")]] : [], krytyczne ? [["Obiekt krytyczny", krytyczne]] : [], uwagi.length ? [["Uwaga", uwagi.join(" ")]] : []);
}

/* Kroki wskazane przez usługę po udanym zapisie (wdrożenie miejsca na drugim serwerze, polityki, zmiennych): każdy przechodzi to samo potwierdzenie. */
function kontekstyDalej(k, dane) {
  const lista = dane && dane.szczegoly && Array.isArray(dane.szczegoly.nastepne) ? dane.szczegoly.nastepne : [];
  const zUslugi = lista.filter((n) => n && typeof n.serwer === "string" && n.cel).map((n) => {
    if (n.akcja === "wdroz-polityke-serwera") return kontekstWdrozeniaPolityki(n.serwer);
    if (n.akcja === "zastosuj-zmienne-danaco") return kontekstZastosowaniaZmiennych(n.serwer, n.przez);
    if (n.akcja === "wdroz-konfiguracje-miejsca" && typeof n.cel.miejsce === "string") return kontekstWdrozenia(n.serwer, n.cel.miejsce);
    return null;
  }).filter(Boolean);
  // Kontekst może podać własne kroki (`dalej(dane)` → konteksty), np. ten sam przełącznik na drugim serwerze.
  return (typeof k.dalej === "function" ? tablica(k.dalej(dane)) : []).concat(zUslugi);
}

function trescPrzygotowaniaCzynnosci(k) {
  const tresc = { serwer: k.serwer, akcja: k.akcja, cel: k.cel };
  if (typeof k.sekret === "string") tresc.sekret = k.sekret;
  if (typeof k.kolejka === "string") tresc.queue_id = k.kolejka;
  return tresc;
}

function opisBleduCzynnosci(odp) {
  const b = bladZOdpowiedzi(odp);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  return { kod: b.kod || null, tekst: b.komunikat + (b.pomoc ? " " + b.pomoc : "") };
}

async function przygotujCzynnosc(k) {
  const odp = await zadanieUslugi("/api/akcje/przygotuj", trescPrzygotowaniaCzynnosci(k));
  if (odp.siec && odp.dane && odp.dane.ok === true && typeof odp.dane.token === "string") return { ok: true, dane: odp.dane, wygasaO: Date.now() + (Number(odp.dane.wygasa_s) || 120) * 1000 };
  return { ok: false, blad: opisBleduCzynnosci(odp) };
}

async function wykonajPrzygotowana(k, przygotowana) {
  let biezaca = przygotowana;
  // Przygotowanie ważne tylko chwilę: po dłuższym namyśle usługa dostaje nowe, o tym samym opisie, zamiast prosić o ponowne otwarcie okna.
  if (Date.now() > biezaca.wygasaO) {
    const nowa = await przygotujCzynnosc(k);
    if (!nowa.ok) throw new Error(nowa.blad.tekst);
    if (nowa.dane.wymaga_hasla === true) throw new Error("Ta czynność wymaga hasła. Zamknij okno i otwórz je jeszcze raz.");
    biezaca = nowa;
  }
  const odp = await zadanieUslugi("/api/akcje/wykonaj", { token: biezaca.dane.token }, CZAS.limitAkcja);
  if (odp.siec && odp.dane && odp.dane.ok === true) return odp.dane;
  if (!odp.siec) throw new Error((odp.przerwane ? "Usługa diagnostyki nie odpowiedziała na czas." : "Utracono połączenie z usługą diagnostyki w trakcie czynności.") + " Nie wiadomo, czy czynność została wykonana: odśwież stan i sprawdź serwer, zanim spróbujesz jeszcze raz.");
  const b = opisBleduCzynnosci(odp);
  throw new Error(b.kod === "token-niewazny" ? KOMUNIKATY_BLEDOW["token-niewazny"] : b.tekst);
}

function poWykonaniu(k, dane) {
  app.dziennik.pobrano = 0;
  const wiersze = tablica(dane && dane.wiersze).slice(0, 3);
  powiadom(((dane && dane.komunikat) || k.tytulSukcesu || "Czynność wykonana.") + (wiersze.length ? " " + wiersze.join(" ") : ""), "ok");
  if (typeof k.poSukcesie === "function") k.poSukcesie(dane);
  // Usługa zebrała nowy stan przed odpowiedzią, więc strona pobiera go od razu; dwa późniejsze odczyty łapią zmiany ustalające się z opóźnieniem.
  cyklTeraz();
  setTimeout(() => cyklTeraz(), 1500);
  setTimeout(() => cyklTeraz(), 6000);
}

/* Zwraca obietnicę: true po wykonaniu czynności, false po anulowaniu, odmowie usługi albo przekazaniu dawnemu oknu (czynność z hasłem). */
export async function potwierdzAkcje(kontekst) {
  const k = kontekst;
  const blokada = powodBlokadyNapraw(k.serwer);
  if (blokada) { powiadom(blokada, "info"); return false; }
  if (k.haslo === true) { otworzOknoAkcji(k); return false; }
  const przygotowana = await przygotujCzynnosc(k);
  if (!przygotowana.ok) {
    if (przygotowana.blad.kod !== "sesja-wygasla") powiadom((k.tytulBledu || "Nie wykonano czynności") + ": " + przygotowana.blad.tekst, "blad");
    return false;
  }
  const odp = przygotowana.dane;
  if (odp.wymaga_hasla === true) { otworzOknoAkcji(k); return false; }
  const ryzyko = opisRyzyka(odp, k);
  let wynik = null;
  const potwierdzono = await confirmAction({
    verb: k.przycisk, title: k.tytul, risk: ryzyko, reversible: odwracalnosc(odp, k), facts: faktyPotwierdzenia(odp, k), danger: k.danger === true || ryzyko.level === "wysokie",
    onConfirm: async () => { wynik = await wykonajPrzygotowana(k, przygotowana); },
  });
  if (!potwierdzono) return false;
  poWykonaniu(k, wynik);
  for (const dalej of kontekstyDalej(k, wynik)) {
    if (!(await potwierdzAkcje(dalej))) break;
  }
  return true;
}

/* Czynność bez własnego okna: dla formularzy, których potwierdzenie pokazuje `form-actions` (przygotuj → wykonaj). Błąd wraca jako wyjątek i zostaje w oknie potwierdzenia. */
export async function wykonajCzynnosc(kontekst) {
  const przygotowana = await przygotujCzynnosc(kontekst);
  if (!przygotowana.ok) throw new Error(przygotowana.blad.tekst);
  if (przygotowana.dane.wymaga_hasla === true) throw new Error("Ta czynność wymaga hasła, którego to okno nie zbiera. Użyj przycisku czynności na stronie.");
  const dane = await wykonajPrzygotowana(kontekst, przygotowana);
  poWykonaniu(kontekst, dane);
  // Okno potwierdzenia formularza zamyka się dopiero po tej czynności, więc kolejne kroki (np. wdrożenie na drugim serwerze) ruszają zaraz po jego zamknięciu.
  setTimeout(async () => { for (const dalej of kontekstyDalej(kontekst, dane)) { if (!(await potwierdzAkcje(dalej))) break; } }, 0);
  return dane;
}

/* Działanie zbiorcze jednym oknem: `opis` = { verb, title, target, risk, reversible, facts, danger, konteksty (czynności po kolei), podsumowanie (liczba → tekst), poSukcesie }.
   Pierwszy błąd zatrzymuje serię i zostaje w oknie, a ponowienie tym samym przyciskiem kontynuuje od nieudanej czynności. */
export async function potwierdzSerie(opis) {
  const blokada = powodBlokadyNapraw(opis.konteksty[0].serwer);
  if (blokada) { powiadom(blokada, "info"); return false; }
  let wykonane = 0;
  const potwierdzono = await confirmAction({
    verb: opis.verb, title: opis.title, target: opis.target, risk: opis.risk, reversible: opis.reversible, facts: opis.facts, danger: opis.danger,
    onConfirm: async () => {
      while (wykonane < opis.konteksty.length) {
        const k = opis.konteksty[wykonane];
        const przygotowana = await przygotujCzynnosc(k);
        if (!przygotowana.ok) throw new Error(przygotowana.blad.tekst);
        if (przygotowana.dane.wymaga_hasla === true) throw new Error("Ta czynność wymaga hasła, więc nie da się jej wykonać zbiorczo.");
        await wykonajPrzygotowana(k, przygotowana);
        wykonane += 1;
      }
    },
  });
  if (wykonane > 0) {
    app.dziennik.pobrano = 0;
    powiadom(opis.podsumowanie ? opis.podsumowanie(wykonane) : "Wykonano czynności: " + wykonane + ".", wykonane === opis.konteksty.length ? "ok" : "info");
    if (typeof opis.poSukcesie === "function") opis.poSukcesie();
    cyklTeraz();
  }
  return potwierdzono;
}

/* ----- podgląd zmiany spoza katalogu miejsca ----- */
function listaRoznic(podglad) {
  const roznice = tablica(podglad.roznice);
  if (!roznice.length) return h("p", { klasa: "przyciszone", klucz: "podglad-zasobu|brak-roznic" }, "Zmiana nie ma opisu różnic.");
  return factList({ key: "podglad-zasobu-roznice", label: "Różnice zmiany", items: roznice.map((r, i) => ({
    id: "r" + i, label: r.etykieta, value: h("span", { klasa: "config-podglad-zasobu-wartosc" }, h("span", { klasa: "config-podglad-zasobu-bylo" }, pokazWartosc(r.bylo)), " → ", h("strong", null, pokazWartosc(r.jest))),
  })) });
}

function roznicePlikow(podglad) {
  const miejsca = Object.entries(podglad.roznice_zlozone || {});
  if (!miejsca.length) return h("p", { klasa: "przyciszone", klucz: "podglad-zasobu|brak-skladania" }, "Żadne miejsce tej zmiany nie działa na tym serwerze, więc złożenie nastąpi przy wdrożeniu na drugim.");
  return miejsca.map(([miejsce, lista]) => {
    const pliki = plikiRoznicZlozonych(lista);
    return rozwijanyBlok("config-podglad-zasobu-miejsce|" + miejsce, [miejsce, plakietka(pliki.length ? "info" : "neutralna", pliki.length ? "zmienia " + pliki.length + " plików" : "bez zmian", null)],
      pliki.length ? pliki.map((p, i) => rozwijanyBlok("config-podglad-zasobu-plik|" + miejsce + "|" + p.plik, [p.plik, plakietka(p.rodzaj === "zmieniony" ? "info" : "neutralna", p.rodzaj, null)],
        widokRoznic({ klucz: "podglad-zasobu-" + miejsce + "-" + p.plik, etykieta: "Różnice w pliku " + p.plik + " (" + miejsce + ")", wiersze: p.wiersze }), i === 0))
        : h("p", { klasa: "przyciszone" }, "Złożone pliki nie różnią się od obecnych."), false);
  });
}

function trescPodgladu(podglad, wygaslo, opcje) {
  const klucz = opcje.klucz || "zasoby";
  return [
    h("div", { klasa: "config-podglad-zasobu-ryzyko", klucz: "podglad-zasobu|ryzyko|" + klucz }, plakietka(OCENY_RYZYKA_PODGLADU[podglad.ryzyko.poziom] || "uwaga", "Ryzyko: " + podglad.ryzyko.poziom, null), h("span", null, podglad.ryzyko.powod)),
    listaRoznic(podglad),
    tablica(podglad.uwagi).length ? h("ul", { klasa: "config-podglad-zasobu-lista", klucz: "podglad-zasobu|uwagi|" + klucz }, podglad.uwagi.map((u, i) => h("li", { klucz: "uwaga|" + i }, u))) : null,
    podglad.wdrozenie_probne ? komunikat("info", "Wdrożenie próbne polityki przeszło: " + podglad.wdrozenie_probne, null) : null,
    h("h3", { klasa: "k-etykieta" }, "Jak zmienią się miejsca, których dotyczy zmiana"),
    roznicePlikow(podglad),
    podglad.podglad_instrukcji ? rozwijanyBlok("config-podglad-zasobu-instrukcja|" + klucz, "Instrukcja po złożeniu (cała)", h("pre", { klasa: "config-podglad-zasobu-plik", tabindex: "0", "aria-label": "Instrukcja po złożeniu" }, podglad.podglad_instrukcji), false) : null,
    wygaslo ? komunikat("uwaga", "Podgląd wygasł po 30 minutach. Przygotuj go jeszcze raz.", null) : h("p", { klasa: "k-maly" }, "Podgląd jest ważny 30 minut. Zapis wymaga potwierdzenia w oknie."),
    opcje.bezZapisu ? null : h("div", { klasa: "config-podglad-zasobu-przyciski", klucz: "podglad-zasobu|zapisz|" + klucz },
      h("button", {
        type: "button", klasa: "przycisk", disabled: wygaslo || !opcje.serwerZapisu ? true : null, klucz: "podglad-zasobu|zapisz|przycisk|" + klucz, "data-akcja": "save-resource",
        opis: "Otwiera okno potwierdzenia zapisu. Zmiana zostanie zatwierdzona w historii konfiguracji i sprawdzona prawdziwym złożeniem miejsc.",
        onclick: () => potwierdzAkcje(kontekstZapisuZasobu(opcje.serwerZapisu, podglad, opcje.poSukcesie)),
      }, "Zapisz zmianę…")),
  ];
}

/* ----- podgląd zmian formularza liczony sam ----- */
const ZWLOKA_PODGLADU_MS = 600;
const PODGLADY = new Map();

/* Stan podglądu formularza o danym kluczu: `{ podglad, trwa, blad, wygasaO }` (jak w `blokPodgladuZasobu`) oraz podpis sprawdzonych zmian. */
export function stanPodgladu(klucz) {
  if (!PODGLADY.has(klucz)) PODGLADY.set(klucz, { podglad: null, trwa: false, blad: null, wygasaO: 0, zegar: null, numer: 0, podpis: "{}" });
  return PODGLADY.get(klucz);
}

export function wyczyscPodglad(stan) {
  clearTimeout(stan.zegar);
  Object.assign(stan, { podglad: null, trwa: false, blad: null, zegar: null, numer: stan.numer + 1, podpis: "{}" });
}

/* Wołane przy każdym rysowaniu formularza z jego zmienionymi wartościami: nowy zestaw zmian planuje podgląd po chwili bezczynności, brak zmian czyści stan.
   `pobierz(zmienione)` zwraca `{ ok, dane }` albo `{ ok: false, blad, kod }`. */
export function synchronizujPodglad(stan, zmienione, pobierz) {
  const podpis = JSON.stringify(zmienione);
  if (podpis === stan.podpis) return;
  wyczyscPodglad(stan);
  stan.podpis = podpis;
  if (podpis === "{}") return;
  const numer = stan.numer;
  stan.trwa = true;
  stan.zegar = setTimeout(async () => {
    stan.zegar = null;
    const odp = await pobierz(zmienione);
    if (numer !== stan.numer) return;
    stan.trwa = false;
    if (odp.ok) Object.assign(stan, { podglad: odp.dane, wygasaO: Date.now() + (odp.dane.wygasa_s || 1800) * 1000 });
    else stan.blad = odp;
    odswiezWidok();
  }, ZWLOKA_PODGLADU_MS);
}

/* „Zastosuj” nie czeka na bezczynność: zwraca ważny podgląd tych zmian (albo liczy go od razu); błąd usługi wraca jako wyjątek i zostaje w oknie potwierdzenia. */
export async function pewnyPodglad(stan, zmienione, pobierz) {
  const podpis = JSON.stringify(zmienione);
  if (stan.podglad && stan.podpis === podpis && Date.now() <= stan.wygasaO) return stan.podglad;
  clearTimeout(stan.zegar);
  stan.numer += 1;
  const odp = await pobierz(zmienione);
  if (!odp.ok) { Object.assign(stan, { trwa: false, blad: odp, podpis }); throw new Error(odp.blad); }
  Object.assign(stan, { podglad: odp.dane, wygasaO: Date.now() + (odp.dane.wygasa_s || 1800) * 1000, trwa: false, blad: null, podpis });
  return odp.dane;
}

/* `stan`: `{podglad, trwa, blad, wygasaO}` edytora; `opcje`: `{serwerZapisu, poSukcesie, tytul, klucz}`. */
export function blokPodgladuZasobu(stan, opcje) {
  if (!stan.trwa && !stan.blad && !stan.podglad) return null;
  const klucz = opcje.klucz || "zasoby";
  const wygaslo = !!(stan.wygasaO && Date.now() > stan.wygasaO);
  const zasob = { state: stan.trwa ? "loading" : (stan.blad ? "error" : "ready"), data: stan.podglad || null, error: stan.blad ? { message: errorReason(stan.blad.blad), code: stan.blad.kod || null } : null, fetchedAt: null, source: "manual", reload: null };
  return section({ key: "config-podglad-zasobu-" + klucz, title: opcje.tytul || "Podgląd zmiany", subtitle: "Nic nie zostało jeszcze zapisane. Tak będzie po zapisie." },
    resourceView(zasob, { key: "podglad-" + klucz, what: "podgląd zmiany", height: 160, render: (podglad) => trescPodgladu(podglad, wygaslo, opcje) }));
}
