// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { CZAS, app } from "../../common/stale.js";
import { serviceConnected } from "../../common/service-connection.js";
import { trescObszaruZPakietu } from "../../common/on-demand-package.js";
import { ilosc, liczbaLub, pobierz, tablica, tekstLub } from "../../common/formatting.js";
import { h, id } from "../../common/dom-tree.js";
import { OPISY } from "../../common/descriptions.js";
import { niemozliwoscWKomorce, przyciskAkcji } from "../button/button.js";
import { ETYKIETY_RYZYKA, KATEGORIE_PROCESOW } from "../../common/for-areas.js";
import { formularzZarzadzania, pobierzOdczytZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { zapytaniePlikow } from "../explorer/explorer.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { zachowajTylkoZywe } from "../../common/communication.js";
import { kontekstZakonczProces, otworzOknoAkcji } from "../repair-window/repair-window.js";

/* ---------- Procesy: ryzyko, opis zakończenia, przyciski, komórki ---------- */
const SKUTKI_WEDLUG_RYZYKA = {
  niskie: "Proces wygląda na zbędny, więc jego zakończenie nie powinno niczego zepsuć. Niezapisane dane tego procesu przepadną.",
  srednie: "To zwykły, działający proces. Może być w użyciu, a jego niezapisane dane przepadną.",
  wysokie: "Zakończenie może zatrzymać usługę, kontener albo maszynę, do której należy ten proces.",
};

export function ryzykoProcesu(p) {
  if (typeof p.ryzyko === "string" && ETYKIETY_RYZYKA[p.ryzyko]) {
    return { poziom: p.ryzyko, powod: tekstLub(p.skutek, SKUTKI_WEDLUG_RYZYKA[p.ryzyko]) };
  }
  if (p.skutek) return { poziom: "wysokie", powod: p.skutek };
  const g = typeof p.grupa === "string" ? p.grupa : "";
  if (g.startsWith("kontener ")) return { poziom: "wysokie", powod: "Proces działa w kontenerze " + g.slice(9) + ". Jego zakończenie może zatrzymać kontener albo zakłócić jego pracę." };
  if (g.endsWith(".service")) return { poziom: "wysokie", powod: "Proces należy do usługi " + g + ". Po jego zakończeniu usługa może przestać działać poprawnie." };
  if (p.powod) return { poziom: "niskie", powod: "Diagnostyka uznała ten proces za zbędny: " + p.powod };
  return { poziom: "srednie", powod: "To zwykły, działający proces. Może być w użyciu, a jego niezapisane dane przepadną." };
}

function opisZakonczenia(p, nadrzedny) {
  const ryzyko = ryzykoProcesu(p);
  const cel = nadrzedny ? "program nadrzędny zakończonego procesu: " + p.nazwa + " (PID " + p.pid + ")" : "proces " + p.nazwa + " (PID " + p.pid + ")";
  let t = "Zakończy " + cel + ". Najpierw system poprosi go o zamknięcie, a jeśli po 10 sekundach nadal działa, wymusi zakończenie. ";
  if (p.krytyczny) t += "To proces krytyczny dla serwera. ";
  if (p.skutek) t += p.skutek + " ";
  t += "Niezapisane dane tego procesu przepadną, a zakończenia nie da się cofnąć. Ryzyko: " + ETYKIETY_RYZYKA[ryzyko.poziom] + ". Wymaga potwierdzenia (przyciski „Zakończ” i „Anuluj”).";
  return t;
}

export function mozeZakonczyc(p) {
  return Array.isArray(p.akcje) && p.akcje.includes("zakoncz-proces");
}

export function przyciskProcesu(p, ctx, nadrzedny, klucz, opcje) {
  const o = opcje || {};
  if (!Array.isArray(p.akcje)) return h("span", { klasa: "brak" }, "—");
  if (!mozeZakonczyc(p)) return niemozliwoscWKomorce(p, klucz);
  return przyciskAkcji({
    klucz, tekst: o.tekst || (nadrzedny ? "Zakończ nadrzędny" : "Zakończ"), maly: o.maly !== false, wSiatce: o.wSiatce !== false,
    wariant: o.wariant, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: (nadrzedny ? "Zakończ program nadrzędny: " : "Zakończ proces ") + p.nazwa + ", PID " + p.pid,
    opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : opisZakonczenia(p, nadrzedny),
    dziala: () => otworzOknoAkcji(kontekstZakonczProces(p, ctx.nazwa, nadrzedny)),
  });
}

/* Wszystkie procesy znane ze stanu serwera, scalone po kluczu pid-start (strona szczegółów procesu). */
export function wszystkieProcesy(st) {
  const mapa = new Map();
  const dodajProces = (p, kategoria, z) => {
    if (!p || typeof p !== "object" || p.pid === undefined || p.start === undefined || p.start === null) return;
    const k = p.pid + "-" + p.start;
    const stary = mapa.get(k) || { kategorie: [] };
    const nowy = Object.assign({}, p, stary);
    for (const pole of Object.keys(p)) if (nowy[pole] === null || nowy[pole] === undefined) nowy[pole] = p[pole];
    nowy.kategorie = stary.kategorie.slice();
    if (kategoria && !nowy.kategorie.includes(kategoria)) nowy.kategorie.push(kategoria);
    if (z) nowy.zSesji = true;
    mapa.set(k, nowy);
  };
  const pr = pobierz(st, "procesy") || {};
  for (const kat of ["sieroty", "zapomniane", "wiszace", "zatrzymane"]) tablica(pr[kat]).forEach((p) => dodajProces(p, kat));
  tablica(pr.zombie).forEach((z) => { if (z && z.rodzic) dodajProces(z.rodzic, "nadrzedny-zombie"); });
  tablica(pobierz(st, "pamiec", "najwieksze")).forEach((p) => dodajProces(p, null));
  tablica(pobierz(st, "pamiec", "najwieksze_swap")).forEach((p) => dodajProces(p, null));
  tablica(pobierz(st, "procesor", "najwiecej")).forEach((p) => dodajProces(p, null));
  tablica(pobierz(st, "sesje", "claude")).forEach((x) => dodajProces(Object.assign({ nazwa: x.nazwa ? "sesja Claude " + x.nazwa : "sesja Claude", grupa: "sesja Claude", uzytkownik: x.konto, rola: "sesja-claude" }, x), null, true));
  return mapa;
}

export function znajdzProcesPoPid(st, pid) {
  for (const p of wszystkieProcesy(st).values()) if (p.pid === pid) return p;
  return null;
}

/* ---------- Procesy wymagające uwagi ---------- */
export function procesyDoPrzejrzenia(st) {
  const p = pobierz(st, "procesy") || {};
  const wynik = [];
  for (const kat of KATEGORIE_PROCESOW) {
    for (const x of tablica(p[kat.id])) if (x && typeof x === "object") wynik.push({ kategoria: kat, p: x });
  }
  return wynik;
}

export function ocenaObszaruProcesy(ctx) {
  const p = ctx.st.procesy;
  if (!p || typeof p !== "object" || p.dostepne === false) return { poziom: "uwaga", fakt: "Brak danych o procesach" };
  const lista = procesyDoPrzejrzenia(ctx.st);
  return {
    poziom: lista.length ? "uwaga" : "ok",
    fakt: ilosc(liczbaLub(p.liczba, 0), "proces", "procesy", "procesów") + (lista.length ? ", " + lista.length + " do przejrzenia" : ""),
    znacznik: lista.length ? { tekst: String(lista.length), poziom: "uwaga", etykieta: ilosc(lista.length, "proces do przejrzenia", "procesy do przejrzenia", "procesów do przejrzenia") } : null,
  };
}

/* ---------- Porządek procesów i sesji: grupy, sesje, pozostałości ---------- */
const ODSWIEZANIE_PORZADKU_MS = 15000;

export const STANY_GRUP = { pozostalosc: ["uwaga", "Pozostałość"], pracuje: ["ok", "Pracuje"], bezczynna: ["neutralna", "Bezczynna"], obserwowana: ["info", "Za krótko obserwowana"] };

export function podsumowaniePorzadku(st) {
  const p = pobierz(st, "procesy", "porzadek", "pozostalosci");
  return p && typeof p === "object" ? { grupy: liczbaLub(p.grupy, 0), procesy: liczbaLub(p.procesy, 0), pamiec_b: liczbaLub(p.pamiec_b, 0) } : null;
}

/* Listy procesów w stanie serwera (najbardziej zajęte, do przejrzenia) to migawka, a procesy pracy w tle żyją krócej niż jej wiek. Gdy widok procesów,
   procesora albo pamięci jest otwarty, strona co kilkanaście sekund porównuje migawkę ze świeżym odczytem `procesy-zywe` tego serwera i usuwa z niej procesy,
   których już nie ma; porównanie dotyczy tylko migawki z chwili odczytu, więc nowsza migawka nie traci procesów uruchomionych później. */
const ODSWIEZANIE_ZYWOTNOSCI_MS = 15000;
const OBSZARY_Z_PROCESAMI = ["procesy", "procesor", "pamiec"];
const zywotnosc = { serwer: null, pobrano: 0, trwa: false };

export function odswiezZywotnoscProcesow(t, wymus) {
  if (!t || t.widok !== "obszar" || !OBSZARY_Z_PROCESAMI.includes(t.obszar) || !serviceConnected()) return;
  if (zywotnosc.trwa || (!wymus && zywotnosc.serwer === t.serwer && Date.now() - zywotnosc.pobrano < ODSWIEZANIE_ZYWOTNOSCI_MS)) return;
  const serwer = t.serwer;
  zywotnosc.trwa = true;
  zapytaniePlikow("/api/zarzadzanie/odczyt", { serwer, odczyt: "procesy-zywe", parametry: {} }, CZAS.limitStan * 5).then((w) => {
    zywotnosc.trwa = false;
    zywotnosc.serwer = serwer;
    zywotnosc.pobrano = Date.now();
    if (w.ok && zachowajTylkoZywe(serwer, w.dane.zywe)) odswiezWidok();
  });
}

export function pobierzPorzadekGdyPotrzebny(t) {
  if (t.widok !== "obszar" || t.obszar !== "procesy" || !serviceConnected()) return;
  const po = app.porzadek;
  if (po.klucz !== t.serwer) Object.assign(po, { klucz: t.serwer, dane: null, blad: null, pobrano: 0, trwa: false });
  if (po.trwa || Date.now() - po.pobrano < ODSWIEZANIE_PORZADKU_MS) return;
  const serwer = t.serwer;
  po.trwa = true;
  zapytaniePlikow("/api/procesy/porzadek", { serwer }, CZAS.limitStan * 5).then((w) => {
    po.trwa = false;
    if (po.klucz !== serwer) return;
    po.pobrano = Date.now();
    if (w.ok) { po.dane = w.dane; po.blad = null; } else po.blad = w.blad || "Nie udało się pobrać porządku procesów.";
    const biezaca = app.trasa;
    if (biezaca && biezaca.widok === "obszar" && biezaca.obszar === "procesy" && biezaca.serwer === serwer) odswiezWidok();
  });
}

/* Treść obszaru jest w pakiecie „obszary” (`processes-view.js`); do czasu jego załadowania — komunikat, po błędzie — ponowienie. */
export function trescProcesy(ctx) { return trescObszaruZPakietu(ctx, "trescProcesyWidok", "Procesy", "procesy"); }

/* ---------- Procesy: pełna lista na żądanie z wyszukiwaniem, przedrostek „procesy-lista” ---------- */
/* Stan serwera niesie tylko procesy wymagające uwagi i największe, więc pełną listę strona pobiera osobnym odczytem po kliknięciu „Pokaż procesy”. Wyszukiwanie robi usługa, a polecenia mają zasłonięte sekrety. */
const ODCZYT_LISTY_PROCESOW = "procesy-lista";

const FORMULARZ_LISTY_PROCESOW = { szukaj: "", jadro: "nie" };

Object.assign(OPISY.zarzadzanie.kolumny, {
  procesyLista: {
    proces: "Nazwa programu, jego numer (PID) i początek polecenia. Hasła i klucze w poleceniu są zasłonięte znakami •••.",
    uzytkownik: "Konto systemowe, z którego działa proces.",
    pamiec: "Pamięć RAM zajęta przez proces (po uwzględnieniu pamięci współdzielonej z innymi procesami) i dane przeniesione na dysk (swap).",
    grupa: "Usługa, kontener, sesja albo inna grupa, do której system zalicza proces.",
    od: "Jak dawno proces został uruchomiony.",
    katalog: "Katalog, w którym proces aktualnie pracuje. Z menu można otworzyć go w eksploratorze plików albo w terminalu.",
    akcja: "Zakończenie procesu: najpierw prośba o zamknięcie, po 10 sekundach zakończenie siłą. Procesy ważne dla systemu też można zakończyć: okno potwierdzenia opisze skutek. Każde zakończenie wymaga potwierdzenia.",
  },
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  szukajProcesow: "Pobiera z serwera aktualną listę procesów pasujących do wpisanego tekstu. Niczego nie zmienia na serwerze.",
  wyczyscListeProcesow: "Czyści wyszukiwanie i pokazuje wszystkie procesy.",
});

Object.assign(OPISY.zarzadzanie.pola, {
  szukajProcesow: "Nazwa programu, konto, fragment polecenia albo numer procesu. Kilka słów zawęża wyniki: proces musi zawierać każde z nich.",
  rodzajProcesow: "Wątki jądra to wewnętrzne zadania systemu. Nie są programami i nie da się ich zakończyć, więc domyślnie lista ich nie pokazuje.",
});

export function wpisListyProcesow(serwer) {
  return wpisZarzadzania(serwer + "|" + ODCZYT_LISTY_PROCESOW);
}

export function formularzListyProcesow(serwer) {
  return formularzZarzadzania("procesy-lista|" + serwer, FORMULARZ_LISTY_PROCESOW);
}

export function pobierzListeProcesow(serwer) {
  const f = formularzListyProcesow(serwer);
  const w = wpisListyProcesow(serwer);
  if (w.trwa) return;
  w.parametry = { szukaj: f.szukaj.trim(), jadro: f.jadro === "tak" };
  pobierzOdczytZarzadzania(serwer, ODCZYT_LISTY_PROCESOW, w.parametry, serwer + "|" + ODCZYT_LISTY_PROCESOW);
  odswiezWidok();
}

export function wyczyscListeProcesow(serwer) {
  Object.assign(formularzZarzadzania("procesy-lista|" + serwer, FORMULARZ_LISTY_PROCESOW), FORMULARZ_LISTY_PROCESOW);
  const szukaj0 = id("zarz-procesy-lista-szukaj");
  const rodzaj = id("zarz-procesy-lista-rodzaj");
  if (szukaj0) szukaj0.value = FORMULARZ_LISTY_PROCESOW.szukaj;
  if (rodzaj) rodzaj.value = FORMULARZ_LISTY_PROCESOW.jadro;
  pobierzListeProcesow(serwer);
}

/* Po każdej naprawie strona zeruje czas pobrania wpisów zarządzania: lista pobrana wcześniej mogła się zmienić (zakończony proces), więc
   odświeża się sama z tymi samymi parametrami. */
export function odswiezListeProcesowPoNaprawie(serwer, w) {
  if (w.dane && w.pobrano === 0 && !w.trwa && w.parametry) {
    setTimeout(() => pobierzOdczytZarzadzania(serwer, ODCZYT_LISTY_PROCESOW, w.parametry, serwer + "|" + ODCZYT_LISTY_PROCESOW), 0);
  }
}

export function procesZListy(serwer, idProcesu) {
  const d = wpisListyProcesow(serwer).dane;
  return d ? tablica(d.procesy).find((p) => p && typeof p === "object" && p.pid + "-" + p.start === idProcesu) || null : null;
}

