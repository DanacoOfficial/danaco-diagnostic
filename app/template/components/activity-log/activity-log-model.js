// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
/* ---------- Historia czynności: model widoku (czysta logika bez DOM i bez importów; testy w node) ----------
   Filtry w adresie, zapytanie do `GET /api/activity-log`, nazwy rodzajów, osób i wyników, odnośniki cofnięcia (przez istniejące mechanizmy:
   kosz, repozytorium konfiguracji, historia zmian Danaco Config, wydania, drukarka, kopie, obszary serwera) i wiersze CSV.
   Budowniczych adresów podaje widok (`adresy`), a nazwy czynności z dziennika akcji — słownik `nazwyAkcji` strony (historia napraw). */

export const CZYNNOSCI_RODZAJE = [
  ["repair", "Naprawy"], ["file", "Pliki"], ["trash", "Kosz"], ["config", "Danaco Config"], ["printer", "Drukarka"], ["release", "Wydania"],
  ["signed-command", "Polecenia serwerów"], ["login", "Logowania"], ["mail", "Poczta"], ["server", "Serwery"], ["terminal", "Terminal"], ["assistant", "Asystent"],
  ["agent", "Agenci"], ["other", "Inne"],
];

export const CZYNNOSCI_WYNIKI = [["ok", "Wykonane"], ["partial", "Częściowo"], ["failed", "Błąd"], ["denied", "Odmowa"]];

export const CZYNNOSCI_NA_STRONIE = ["15", "50", "100", "200"];

export const CZYNNOSCI_SORTOWANIA = ["time", "server", "actor", "source", "action", "result"];

/* Czynności, które nie mają `akcja=` w dzienniku akcji (powstają ze zdarzenia): ich nazwy są tu, a nie w historii napraw. */
export const CZYNNOSCI_AKCJE_ZDARZEN = {
  logowanie: "Logowanie", wylogowanie: "Wylogowanie", "kod-email": "Kod logowania z e-maila", "urzadzenie-logowania": "Urządzenie do logowania", "zmiana-hasla": "Zmiana hasła",
  "zmiana-email": "Zmiana adresu e-mail", "reset-hasla": "Zmiana zapomnianego hasła", "blokada-hasla": "Blokada logowania hasłem", "polecenie-podpisane": "Polecenie od serwera",
  "powiadomienia-push": "Powiadomienia na telefonie", "odrzucone-zadanie": "Odrzucone żądanie", "token-weryfikatora": "Token weryfikatora",
  "naprawa-przygotowana": "Naprawa przygotowana", "naprawa-zatwierdzona": "Naprawa zatwierdzona", weryfikacja: "Weryfikacja naprawy", cofniecie: "Cofnięcie naprawy", "naprawa-wycofana": "Naprawa wycofana",
};

export const CZYNNOSCI_FILTR_PUSTY = { serwer: "", rodzaj: "", wynik: "", osoba: "", od: "", do: "", q: "", sortuj: "time", kierunek: "desc", strona: "1", na_stronie: "15", panel: "" };

const CZYNNOSCI_WZOR_DATY = /^\d{4}-\d{2}-\d{2}$/;
const CZYNNOSCI_WZOR_SLOWA = /^[A-Za-z0-9][A-Za-z0-9:._-]{0,63}$/;
const CZYNNOSCI_NAZWA_INNEJ = "Inne działanie";
const CZYNNOSCI_MAKS_IDENTYFIKATOROW_SZUKANIA = 60;

const CZYNNOSCI_POWODY = {
  "zle-haslo": "złe hasło", "za-duzo-prob": "za dużo prób", "haslo-zablokowane": "hasło zablokowane", "token-niewazny": "minął czas", "cel-zmienil-sie": "stan się zmienił",
  "proces-zakonczony": "proces już zakończony", "zly-podpis": "zły podpis", "zrodlo-niedozwolone": "obce źródło", "sesja-wygasla": "sesja wygasła", "konflikt-zapisu": "plik zmieniony",
  "akcja-nieznana": "nieznana akcja", "cel-niedozwolony": "cel niedozwolony", "serwer-niedostepny": "serwer nie odpowiada",
};

function czynnosciSlownik(x) {
  return x && typeof x === "object" && !Array.isArray(x) ? x : {};
}

/* Filtr z części adresu po „?”: tylko znane nazwy i poprawne wartości (reszta wraca do wartości pustej). */
export function czynnosciFiltrZAdresu(zapytanie) {
  const p = new URLSearchParams(zapytanie || "");
  const f = Object.assign({}, CZYNNOSCI_FILTR_PUSTY);
  for (const pole of ["serwer", "osoba", "panel"]) {
    const w = (p.get(pole) || "").trim();
    if (pole === "panel" ? w.length > 0 && w.length <= 256 : CZYNNOSCI_WZOR_SLOWA.test(w)) f[pole] = w;
  }
  if (CZYNNOSCI_RODZAJE.some(([id]) => id === p.get("rodzaj"))) f.rodzaj = p.get("rodzaj");
  if (CZYNNOSCI_WYNIKI.some(([id]) => id === p.get("wynik"))) f.wynik = p.get("wynik");
  if (CZYNNOSCI_SORTOWANIA.includes(p.get("sortuj"))) f.sortuj = p.get("sortuj");
  if (p.get("kierunek") === "asc" || p.get("kierunek") === "desc") f.kierunek = p.get("kierunek");
  if (CZYNNOSCI_NA_STRONIE.includes(p.get("na_stronie"))) f.na_stronie = p.get("na_stronie");
  if (/^[1-9]\d{0,3}$/.test(p.get("strona") || "")) f.strona = p.get("strona");
  const q = (p.get("q") || "").trim();
  if (q.length > 0 && q.length <= 100) f.q = q;
  const od = p.get("od") || "";
  const dok = p.get("do") || "";
  if (CZYNNOSCI_WZOR_DATY.test(od) && !Number.isNaN(Date.parse(od))) f.od = od;
  if (CZYNNOSCI_WZOR_DATY.test(dok) && !Number.isNaN(Date.parse(dok))) f.do = dok;
  if (f.od && f.do && f.od > f.do) { f.od = ""; f.do = ""; }
  return f;
}

/* Część adresu po „?”: tylko pola różne od wartości pustych (adres bez filtrów to goły #/historia-czynnosci). */
export function czynnosciZapytanieAdresu(filtr) {
  const p = new URLSearchParams();
  for (const pole of Object.keys(CZYNNOSCI_FILTR_PUSTY)) {
    const w = String(czynnosciSlownik(filtr)[pole] === undefined ? "" : filtr[pole]);
    if (w && w !== CZYNNOSCI_FILTR_PUSTY[pole]) p.set(pole, w);
  }
  return p.toString();
}

/* Identyfikatory czynności, których czytelna nazwa zawiera szukany tekst: usługa zna tylko identyfikatory, więc to strona tłumaczy „zapis pliku” na `pliki-zapisz`. */
export function czynnosciIdentyfikatoryDoSzukania(tekst, nazwyAkcji) {
  const q = String(tekst || "").trim().toLowerCase();
  if (!q) return [];
  const wszystkie = Object.assign({}, czynnosciSlownik(nazwyAkcji), CZYNNOSCI_AKCJE_ZDARZEN);
  return Object.keys(wszystkie).filter((id) => String(wszystkie[id]).toLowerCase().includes(q)).sort().slice(0, CZYNNOSCI_MAKS_IDENTYFIKATOROW_SZUKANIA);
}

/* Zapytanie do usługi: filtry, sortowanie i strona; `eksport` prosi o jedną dużą stronę (do 5000 wpisów) bez stronicowania. */
export function czynnosciZapytanieApi(filtr, nazwyAkcji, eksport) {
  const f = Object.assign({}, CZYNNOSCI_FILTR_PUSTY, czynnosciSlownik(filtr));
  const p = new URLSearchParams();
  for (const pole of ["serwer", "rodzaj", "wynik", "osoba", "od", "do", "q"]) if (f[pole]) p.set(pole, f[pole]);
  const identyfikatory = czynnosciIdentyfikatoryDoSzukania(f.q, nazwyAkcji);
  if (identyfikatory.length) p.set("q_akcje", identyfikatory.join(","));
  p.set("sortuj", f.sortuj);
  p.set("kierunek", f.kierunek);
  if (eksport) {
    p.set("eksport", "1");
  } else {
    p.set("strona", f.strona);
    p.set("na_stronie", f.na_stronie);
  }
  return "?" + p.toString();
}

export function czynnosciFiltrAktywny(filtr) {
  return ["serwer", "rodzaj", "wynik", "osoba", "od", "do", "q"].some((pole) => czynnosciSlownik(filtr)[pole]);
}

export function czynnosciEtykietaRodzaju(rodzaj) {
  const znaleziony = CZYNNOSCI_RODZAJE.find(([id]) => id === rodzaj);
  return znaleziony ? znaleziony[1] : "Inne";
}

export function czynnosciEtykietaOsoby(osoba) {
  const tekst = String(osoba === undefined || osoba === null ? "" : osoba);
  if (tekst.startsWith("server:")) return "Serwer " + tekst.slice(7);
  return { owner: "Właściciel", agent: "Agent lokalny", assistant: "Asystent AI", anonymous: "Nieuwierzytelniony", system: "Diagnostic" }[tekst] || tekst || "—";
}

/* Nazwa czynności: czytelna nazwa z dziennika akcji (jak w historii napraw), dla zdarzeń — z własnej listy; identyfikator techniczny nie trafia na stronę. */
export function czynnosciEtykietaAkcji(wpis, nazwyAkcji) {
  const akcja = czynnosciSlownik(wpis).action;
  const cel = czynnosciSlownik(czynnosciSlownik(wpis.details).cel);
  if (akcja === "pliki-usun" && cel.trwale === true) return "Usunięcie na stałe";
  const nazwy = czynnosciSlownik(nazwyAkcji);
  if (typeof akcja === "string" && Object.prototype.hasOwnProperty.call(CZYNNOSCI_AKCJE_ZDARZEN, akcja)) {
    // Etap kolejki napraw: nazwa etapu z nazwą naprawy, której dotyczy.
    const naprawa = czynnosciSlownik(wpis.details).akcja_naprawy;
    return CZYNNOSCI_AKCJE_ZDARZEN[akcja] + (typeof naprawa === "string" && Object.prototype.hasOwnProperty.call(nazwy, naprawa) ? ": " + nazwy[naprawa] : "");
  }
  if (typeof akcja === "string" && Object.prototype.hasOwnProperty.call(nazwy, akcja)) return nazwy[akcja];
  return CZYNNOSCI_NAZWA_INNEJ;
}

/* Wynik jako plakietka: poziom (`ok`, `uwaga`, `krytyczne`), tekst z powodem odmowy lub błędu i opis (komunikat zapisany z wynikiem). */
export function czynnosciEtykietaWyniku(wpis) {
  const w = czynnosciSlownik(wpis);
  const szczegoly = czynnosciSlownik(w.details);
  const komunikat = typeof szczegoly.komunikat === "string" && szczegoly.komunikat ? szczegoly.komunikat : null;
  if (w.result === "ok") return { poziom: "ok", tekst: "Wykonano", opis: komunikat };
  if (w.result === "partial") return { poziom: "uwaga", tekst: "Wykonano częściowo", opis: komunikat || "Części elementów nie udało się zmienić." };
  const surowy = typeof szczegoly.wynik === "string" ? szczegoly.wynik : "";
  const kod = surowy.replace(/^(odmowa|blad):?/, "");
  const powod = CZYNNOSCI_POWODY[kod];
  const odmowa = w.result === "denied";
  return {
    poziom: kod === "zle-haslo" || kod === "za-duzo-prob" || kod === "sesja-wygasla" ? "uwaga" : "krytyczne",
    tekst: (odmowa ? "Odmowa" : "Błąd") + (powod ? ": " + powod : ""), opis: komunikat,
  };
}

/* Odnośnik cofnięcia czynności: istniejący mechanizm, który ją cofa. `adresy` podaje widok: serwer, obszar(n, id), konfiguracja(n), danacoConfig(karta), wydania(), drukarka(karta). */
export function czynnosciOdnosnikCofniecia(undo, adresy) {
  const u = czynnosciSlownik(undo);
  const a = czynnosciSlownik(adresy);
  const serwer = typeof u.server === "string" ? u.server : null;
  switch (u.type) {
    case "trash-restore":
      return serwer && a.obszar ? { tekst: "Przywróć z kosza", adres: a.obszar(serwer, "kosz"), opis: "Otwiera kosz tego serwera, w którym przywracasz usunięty plik." } : null;
    case "config-revert":
      return serwer && a.konfiguracja ? { tekst: "Cofnij zmianę", adres: a.konfiguracja(serwer), opis: "Otwiera historię repozytorium konfiguracji z przyciskiem „Cofnij” przy zmianie." } : null;
    case "config-history":
      return a.danacoConfig ? { tekst: "Cofnij zmianę", adres: a.danacoConfig("historia"), opis: "Otwiera historię zmian Danaco Config z przyciskiem „Cofnij” przy zmianie." + (u.ref ? " Zatwierdzenie " + String(u.ref).slice(0, 7) + "." : "") } : null;
    case "release-rollback":
      return a.wydania ? { tekst: "Cofnij wydanie", adres: a.wydania(), opis: "Otwiera Wydania, gdzie produkcję cofa się jednym przyciskiem." } : null;
    case "printer-config":
      return a.drukarka ? { tekst: "Cofnij w drukarce", adres: a.drukarka("konfiguracja"), opis: "Otwiera konfigurację drukarki z historią zmian i cofnięciem." + (u.ref ? " Wpis " + u.ref + "." : "") } : null;
    case "backup-unmount":
      return serwer && a.obszar ? { tekst: "Odmontuj punkt", adres: a.obszar(serwer, "kopie"), opis: "Otwiera kopie zapasowe tego serwera, gdzie odmontowuje się punkt kopii." } : null;
    case "inverse-action":
      return serwer && a.obszar && typeof u.ref === "string" ? { tekst: "Cofnij w obszarze", adres: a.obszar(serwer, u.ref), opis: "Otwiera obszar serwera, w którym wykonuje się czynność odwrotną." } : null;
    default:
      return null;
  }
}

/* Przejścia do elementu, którego dotyczyła czynność (usługa, kontener, katalog); `adresy` jak wyżej plus usluga(n, j), kontener(n, k), katalog(n, sciezka) — brak funkcji wyłącza przejście. */
export function czynnosciPrzejscia(wpis, adresy) {
  const w = czynnosciSlownik(wpis);
  const a = czynnosciSlownik(adresy);
  const cel = czynnosciSlownik(czynnosciSlownik(w.details).cel);
  const serwer = typeof w.server === "string" ? w.server : null;
  const wynik = [];
  if (!serwer) return wynik;
  if (typeof cel.jednostka === "string" && cel.jednostka && a.usluga) wynik.push({ tekst: "Pokaż usługę", adres: a.usluga(serwer, cel.jednostka) });
  else if (typeof cel.kontener === "string" && cel.kontener && a.kontener) wynik.push({ tekst: "Pokaż kontener", adres: a.kontener(serwer, cel.kontener) });
  else if (String(w.action).startsWith("pliki-") && typeof cel.sciezka === "string" && cel.sciezka.startsWith("/") && a.katalog) wynik.push({ tekst: "Pokaż katalog", adres: a.katalog(serwer, cel.sciezka) });
  return wynik;
}

/* Podsumowanie strony wyników: liczba wpisów, liczba błędów i odmów (z liczników bez własnego filtra wyniku zostaje tylko ten, który użytkownik wybrał) i czas najnowszego wpisu. */
export function czynnosciPodsumowanie(dane) {
  const d = czynnosciSlownik(dane);
  const wyniki = czynnosciSlownik(czynnosciSlownik(d.liczniki).result);
  const wpisy = Array.isArray(d.wpisy) ? d.wpisy : [];
  const liczba = (x) => (Number.isFinite(x) ? x : 0);
  return { razem: liczba(d.razem), problemy: liczba(wyniki.failed) + liczba(wyniki.denied), ostatnia: wpisy.length && typeof wpisy[0].time === "string" ? wpisy[0].time : null };
}

const CZYNNOSCI_FORMAT_CZASU = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Warsaw", year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });

export function czynnosciCzasLokalny(iso) {
  const t = typeof iso === "string" ? Date.parse(iso) : NaN;
  return Number.isFinite(t) ? CZYNNOSCI_FORMAT_CZASU.format(t) : "";
}

export const CZYNNOSCI_NAGLOWKI_CSV = ["Czas", "Czas UTC", "Serwer", "Osoba", "Rodzaj", "Czynność", "Cel", "Wynik", "Komunikat", "Adres źródła", "Cofnięcie"];

/* Wiersze CSV (z nagłówkiem) dla `zapiszPlikCsv`: czytelne nazwy zamiast identyfikatorów, czas lokalny i UTC. */
export function czynnosciWierszeCsv(wpisy, nazwyAkcji, adresy) {
  const lista = Array.isArray(wpisy) ? wpisy : [];
  return [CZYNNOSCI_NAGLOWKI_CSV].concat(lista.map((w) => {
    const szczegoly = czynnosciSlownik(w.details);
    const wynik = czynnosciEtykietaWyniku(w);
    const cofniecie = czynnosciOdnosnikCofniecia(w.undo_ref, adresy);
    return [czynnosciCzasLokalny(w.time), w.time, w.server, czynnosciEtykietaOsoby(w.actor), czynnosciEtykietaRodzaju(w.source), czynnosciEtykietaAkcji(w, nazwyAkcji),
      w.target || "", wynik.tekst, typeof szczegoly.komunikat === "string" ? szczegoly.komunikat : "", typeof szczegoly.adres === "string" ? szczegoly.adres : "", cofniecie ? cofniecie.tekst : ""];
  }));
}

export function czynnosciNazwaPlikuCsv(filtr, dzien) {
  const f = czynnosciSlownik(filtr);
  return "activity-log-" + (f.serwer ? f.serwer : "wszystkie-serwery") + "-" + dzien + ".csv";
}
