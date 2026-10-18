/* ---------- Danaco Config: model widoków (czysta logika bez DOM; testy w node) ---------- */
export const KARTY_CONFIG = [
  { id: "uruchomienia", tekst: "Uruchomienia", opis: "Co naprawdę uruchomiono: każde użycie Claude na serwerach, także krótkie." },
  { id: "alarmy", tekst: "Alarmy", opis: "Miejsca działające inaczej niż konfiguracja, wywołania spoza rejestru i kod z zaszytą treścią." },
  { id: "raport", tekst: "Raport", opis: "Wszystkie miejsca z programem, modelem, kontami i zgodnością z konfiguracją." },
  { id: "wersje", tekst: "Wersje Code CLI", opis: "Wersje na serwerach, wynik testu staging i powrót do poprzedniej." },
  { id: "konfiguracja", tekst: "Konfiguracja", opis: "Zmiana konfiguracji miejsc Code CLI: ustawienia i treść miejsca z zatwierdzeniem w historii." },
  { id: "zasoby", tekst: "Instrukcje i polityka", opis: "Treść instrukcji, narzędzia Danaco, polityka serwera, nowe miejsce i wysyłanie zmian na inny serwer Danaco." },
  { id: "historia", tekst: "Historia zmian", opis: "Kto i kiedy zmienił konfigurację miejsc oraz cofnięcie zmiany." },
  // Karta Hooki: reguły hooków jako dane (`hook-rules.json`).
  { id: "hooki", tekst: "Hooki", opis: "Reguły hooków jako dane: lista z przełącznikami, formularz, podgląd różnic, próba, dziennik i wyłącznik awaryjny." },
];

/* Podkarta „Instrukcji i polityki” do pokazania po przejściu z innej karty (np. z karty Hooki do polityki serwera); karta zasobów zużywa wpis raz. */
export const zadaniePodkartyZasobow = { id: null, rodzaj: null };

export const STATUSY_ZGODNOSCI = {
  zgodne: { poziom: "ok", tekst: "Zgodne", opis: "Uruchomienia zgadzają się z konfiguracją miejsca." },
  niezgodne: { poziom: "krytyczne", tekst: "Działa inaczej", opis: "Co najmniej jeden element uruchomienia różni się od konfiguracji miejsca." },
  wyjatek: { poziom: "info", tekst: "Wyjątek", opis: "Uruchomienie objęte wyjątkiem zatwierdzonym przez właściciela." },
  "poza-rejestrem": { poziom: "uwaga", tekst: "Poza rejestrem", opis: "Claude uruchomiony bez miejsca w rejestrze." },
  nieoceniane: { poziom: "neutralna", tekst: "Nie oceniane", opis: "Próby, wywołania bez modelu i uruchomienia starsze niż okno oceny." },
  "bez-uruchomien": { poziom: "neutralna", tekst: "Bez uruchomień", opis: "Miejsce nie było uruchamiane w okresie przechwytywania." },
};

export const WYNIKI_ELEMENTU = {
  zgodny: { poziom: "ok", tekst: "Zgodny" },
  niezgodny: { poziom: "krytyczne", tekst: "Niezgodny" },
  nie_dotyczy: { poziom: "neutralna", tekst: "Nie dotyczy" },
  nieweryfikowalny: { poziom: "uwaga", tekst: "Nie do sprawdzenia" },
};

const ELEMENTY_PROFILU = {
  "instrukcja systemowa": "Instrukcja systemowa", "ustawienia i ich źródła": "Ustawienia i ich źródła", "tryb uprawnień": "Tryb uprawnień", sandbox: "Piaskownica", narzędzia: "Narzędzia",
  "serwery MCP": "Narzędzia Danaco", hooki: "Hooki", model: "Model", wysiłek: "Wysiłek", "zmienne środowiska": "Ustawienia środowiska", "katalog konfiguracji i pamięć": "Katalog konfiguracji i pamięć",
  "polityka zarządzana": "Polityka zarządzana", "skille i pluginy": "Umiejętności i dodatki", "podagenci i orkiestracja": "Podagenci i orkiestracja", "konta i tokeny": "Konta i klucze dostępu",
};

export const ETYKIETY_KATEGORII = {
  "wlasciciel-aplikacja": "Sesja właściciela z aplikacji", "wlasciciel-terminal": "Sesja właściciela z terminala", asystent: "Asystent diagnostyki", miejsce: "Miejsce z rejestru",
  aplikacja: "Aplikacja lub usługa", inne: "Inne uruchomienie",
};

const ETYKIETY_RODZAJOW_BINARKI = { "code-cli": "Code CLI", "aplikacja-claude": "Aplikacja Claude", inna: "Inny program" };

/* ---------- Adresy widoków: część po „danaco-config” ---------- */
export function rozbierzTraseConfig(cz, brak) {
  if (cz.length === 1) return { widok: "danaco-config", karta: "uruchomienia", klucz: "danaco-config|uruchomienia" };
  if (cz.length === 2 && KARTY_CONFIG.some((k) => k.id === cz[1])) return { widok: "danaco-config", karta: cz[1], klucz: "danaco-config|" + cz[1] };
  if (cz[1] === "miejsce" && /^[a-z0-9]+(?:-[a-z0-9]+)*\/[a-z0-9]+(?:-[a-z0-9]+)*$/.test(cz[2] || "")) {
    if (cz.length === 3) return { widok: "danaco-config-miejsce", id: cz[2], klucz: "danaco-config-miejsce|" + cz[2] };
    if (cz.length === 4 && cz[3] === "edycja") return { widok: "danaco-config-edycja", id: cz[2], klucz: "danaco-config-edycja|" + cz[2] };
  }
  return brak;
}

/* ---------- Zgodność i uruchomienia ---------- */
export function opisStatusu(status) {
  return STATUSY_ZGODNOSCI[status] || STATUSY_ZGODNOSCI.nieoceniane;
}

export function etykietaElementu(nazwa) {
  return ELEMENTY_PROFILU[nazwa] || (typeof nazwa === "string" && nazwa ? nazwa.charAt(0).toUpperCase() + nazwa.slice(1) : "Element");
}

export function liczbyStatusow(miejsca) {
  const wynik = { wszystkie: miejsca.length };
  for (const m of miejsca) {
    const s = m && m.zgodnosc ? m.zgodnosc.status : "nieoceniane";
    wynik[s] = (wynik[s] || 0) + 1;
  }
  return wynik;
}

function tekstWiersza(m) {
  return [m.id, m.projekt, m.funkcja, m.konto, m.serwer, m.model, m.rodzaj, m.binarka && m.binarka.rodzaj, m.binarka && m.binarka.wersja].filter(Boolean).join(" ").toLowerCase();
}

export function filtrujMiejsca(miejsca, filtr) {
  const wzor = String(filtr.tekst || "").trim().toLowerCase();
  return miejsca.filter((m) => (!filtr.grupa || filtr.grupa === "wszystkie" || (m.zgodnosc && m.zgodnosc.status === filtr.grupa))
    && (!filtr.serwer || filtr.serwer === "wszystkie" || m.serwer === filtr.serwer)
    && (!filtr.konto || filtr.konto === "wszystkie" || m.konto === filtr.konto)
    && (!wzor || tekstWiersza(m).includes(wzor)));
}

/* Kolejność statusów zgodności od najgorszego: sortowanie wierszy raportu i wybór najgorszej zgodności miejsca działającego na obu serwerach. */
const WAGA_STATUSU = { niezgodne: 0, "poza-rejestrem": 1, wyjatek: 2, zgodne: 3, "bez-uruchomien": 4, nieoceniane: 5 };

export function sortujMiejsca(miejsca) {
  return miejsca.slice().sort((a, b) => {
    const sa = WAGA_STATUSU[a.zgodnosc && a.zgodnosc.status] ?? 9;
    const sb = WAGA_STATUSU[b.zgodnosc && b.zgodnosc.status] ?? 9;
    return sa - sb || String(a.projekt).localeCompare(String(b.projekt), "pl") || String(a.funkcja).localeCompare(String(b.funkcja), "pl") || String(a.serwer).localeCompare(String(b.serwer), "pl");
  });
}

export function kluczWiersza(m) {
  return [m.id || "poza", m.serwer, m.konto, m.klucz_grupy || ""].join("|");
}

export function serweryRaportu(raport) {
  return Object.keys((raport && raport.serwery) || {}).sort();
}

/* Program uruchomienia (pole `binarka` raportu): dla uruchomień ocenionych to rodzaj i wersja faktycznego procesu, dla miejsca bez uruchomień — wersja złożona albo przypięta. */
export function binarkaWiersza(m) {
  const b = m.binarka || {};
  const faktyczna = m.zgodnosc && m.zgodnosc.binarka;
  if (faktyczna) return { rodzaj: ETYKIETY_RODZAJOW_BINARKI[faktyczna.rodzaj] || faktyczna.rodzaj || null, wersja: faktyczna.wersja || null, etap: b.etap || null };
  if (m.zrodlo === "rejestr") return { rodzaj: "Code CLI", wersja: b.wersja_zlozona || b.wersja_przypieta || null, etap: b.etap || null };
  return { rodzaj: ETYKIETY_RODZAJOW_BINARKI[b.rodzaj] || b.rodzaj || null, wersja: b.wersja || null, etap: b.etap || null };
}

export function opisBinarki(b) {
  if (!b) return null;
  const rodzaj = ETYKIETY_RODZAJOW_BINARKI[b.rodzaj] || b.rodzaj || null;
  const wersja = b.wersja || b.wersja_zlozona || b.wersja_przypieta || null;
  return { rodzaj, wersja, etap: b.etap || null };
}

/* ---------- Przechwytywanie uruchomień ---------- */
export function opisPrzechwytywania(p) {
  const tryb = p && p.tryb;
  const nieodczytane = p && Number.isFinite(p.nieodczytane_zdarzenia) ? p.nieodczytane_zdarzenia : 0;
  if (tryb === "zdarzenia+skan") {
    return {
      poziom: "ok", tekst: "Zdarzenia jądra i przegląd co 5 s",
      opis: "Jądro zgłasza każdy start procesu, a przegląd co 5 s łapie to, co umknęło. Proces, który zniknął przed odczytem, jest liczony jako nieodczytany." + (nieodczytane > 0 ? " Nieodczytane do tej pory: " + nieodczytane + "." : ""),
    };
  }
  if (tryb === "skan") return { poziom: "uwaga", tekst: "Tylko przegląd co 5 s", opis: "Bez zdarzeń jądra procesy trwające krócej niż kilka sekund mogą umknąć." + (p.powod ? " Powód: " + p.powod : "") };
  if (tryb === "przerwane") return { poziom: "krytyczne", tekst: "Przechwytywanie przerwane", opis: p.powod || "Usługa zgłosiła przerwanie przechwytywania." };
  if (tryb === "wylaczone") return { poziom: "neutralna", tekst: "Wyłączone", opis: p.powod || "Przechwytywanie wyłączono w ustawieniach." };
  return { poziom: "neutralna", tekst: "Brak danych", opis: (p && p.powod) || "Usługa nie zapisała jeszcze statystyk przechwytywania." };
}

/* ---------- Alarmy ---------- */
export function naruszeniaPosortowane(naruszenia) {
  const waga = { krytyczny: 0, ostrzezenie: 1, informacja: 2 };
  return (Array.isArray(naruszenia) ? naruszenia : []).filter((n) => n && typeof n === "object")
    .sort((a, b) => (waga[a.poziom] ?? 9) - (waga[b.poziom] ?? 9) || String(a.serwer).localeCompare(String(b.serwer)) || String(a.klucz).localeCompare(String(b.klucz)));
}

export function liczbyNaruszen(naruszenia) {
  const wynik = { krytyczny: 0, ostrzezenie: 0, informacja: 0 };
  for (const n of Array.isArray(naruszenia) ? naruszenia : []) if (n && n.poziom in wynik) wynik[n.poziom] += 1;
  return wynik;
}

/* ---------- Wersje Code CLI ---------- */
const POZIOMY_OCENY_WERSJI = {
  "brak-aktualizacji": "ok", "przetestowana-mozna-wdrozyc": "info", niezaliczona: "krytyczne", wycofana: "krytyczne", "blad-automatu": "krytyczne",
};

export function poziomOcenyWersji(aktualizacja) {
  if (!aktualizacja) return "neutralna";
  if (aktualizacja.alarm) return "krytyczne";
  return POZIOMY_OCENY_WERSJI[aktualizacja.kod] || "info";
}

export function wynikTestuStaging(test) {
  if (!test) return { poziom: "neutralna", tekst: "Brak testu" };
  if (test.wynik === "zaliczony") return (test.pozycje_do_uwagi || []).length ? { poziom: "uwaga", tekst: "Zaliczony z uwagami" } : { poziom: "ok", tekst: "Zaliczony" };
  if (test.wynik === "niezaliczony") return { poziom: "krytyczne", tekst: "Niezaliczony" };
  return { poziom: "neutralna", tekst: String(test.wynik || "Brak wyniku") };
}

/* ---------- Formularz konfiguracji miejsca ---------- */
function wartoscPola(pola, sciezka) {
  let w = pola;
  for (const czesc of String(sciezka).split(".")) {
    if (w === null || typeof w !== "object" || !(czesc in w)) return undefined;
    w = w[czesc];
  }
  return w;
}

export function rownaWartosc(a, b, kolejnosc) {
  if (Array.isArray(a) && Array.isArray(b)) {
    if (a.length !== b.length) return false;
    if (kolejnosc) return a.every((x, i) => x === b[i]);
    const licznik = new Map();
    for (const x of a) licznik.set(x, (licznik.get(x) || 0) + 1);
    for (const x of b) {
      const reszta = licznik.get(x) || 0;
      if (!reszta) return false;
      licznik.set(x, reszta - 1);
    }
    return true;
  }
  return a === b;
}

/* Wartości zapisane w polu wielokrotnym, których nie ma w katalogu opcji: formularz ich nie gubi i pokazuje do świadomego odznaczenia. */
export function wartosciSpozaListy(opcje, wybrane) {
  const znane = new Set((Array.isArray(opcje) ? opcje : []).map((o) => o.wartosc));
  return (Array.isArray(wybrane) ? wybrane : []).filter((w) => !znane.has(w));
}

/* Zaznaczenie albo odznaczenie jednej pozycji; bez `kolejnosc` pozycje z katalogu idą w jego porządku, a wartości spoza katalogu zostają. */
export function przelaczWartosc(biezaca, opcje, wartosc, zaznaczona, kolejnosc) {
  const lista = Array.isArray(biezaca) ? biezaca : [];
  const nowa = zaznaczona ? (lista.includes(wartosc) ? lista : lista.concat(wartosc)) : lista.filter((x) => x !== wartosc);
  if (kolejnosc) return nowa;
  const wedlugKatalogu = (Array.isArray(opcje) ? opcje : []).map((o) => o.wartosc).filter((w) => nowa.includes(w));
  return wedlugKatalogu.concat(wartosciSpozaListy(opcje, nowa));
}

/* ---------- Wpisy terytorium (ścieżki i adresy sieciowe wpisywane ręcznie) ---------- */
/* Kontrola po stronie ekranu odpowiada regułom usługi (`config_zmiany.py`: `powod_zlej_sciezki`, `powod_zlego_adresu`); ostatecznie wpis sprawdza usługa. */
export const TYPY_WPISOW = ["sciezki", "adresy"];
const ADRESY_SYMBOLICZNE = ["localhost", "link-local", "multicast"];
const MAKS_DLUGOSCI_WPISU = 4096;

function bladSciezki(tekst) {
  if (!tekst.startsWith("/")) return "Ścieżka musi być pełna, czyli zaczynać się od „/”.";
  if (tekst.split("/").includes("..")) return "Ścieżka nie może zawierać „..”.";
  if (/[\s\u0000-\u001f]/.test(tekst)) return "Ścieżka nie może zawierać spacji ani znaków sterujących.";
  if (tekst === "/") return "Sam katalog główny „/” nie jest dozwolony; wskaż konkretny katalog.";
  if (/\/\/|\/\.(\/|$)|\/$/.test(tekst)) return "Ścieżka musi być zapisana w postaci prostej: bez „//”, bez „/./” i bez „/” na końcu.";
  return null;
}

function adresIp(tekst) {
  const v4 = /^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?:\/(\d{1,2}))?$/.exec(tekst);
  if (v4) return v4.slice(1, 5).every((c) => Number(c) <= 255) && (v4[5] === undefined || Number(v4[5]) <= 32);
  const v6 = /^([0-9a-f:]+)(?:\/(\d{1,3}))?$/i.exec(tekst);
  return !!v6 && (v6[1].match(/:/g) || []).length >= 2 && (v6[2] === undefined || Number(v6[2]) <= 128);
}

function bladAdresu(tekst) {
  if (ADRESY_SYMBOLICZNE.includes(tekst) || adresIp(tekst)) return null;
  return "To nie jest adres IP, sieć w zapisie CIDR ani jedna z nazw: " + ADRESY_SYMBOLICZNE.join(", ") + ".";
}

/* Powód odmowy wpisu dla listy typu `sciezki` albo `adresy` (puste = można dodać); `lista` to wpisy już dodane. */
export function bladWpisu(typ, tekst, lista) {
  const wpis = String(tekst || "").trim();
  if (!wpis) return "Wpisz wartość, którą chcesz dodać.";
  if (wpis.length > MAKS_DLUGOSCI_WPISU) return "Wpis może mieć najwyżej " + MAKS_DLUGOSCI_WPISU + " znaków.";
  const powod = typ === "sciezki" ? bladSciezki(wpis) : bladAdresu(wpis);
  if (powod) return powod;
  return (Array.isArray(lista) ? lista : []).includes(wpis) ? "Ten wpis jest już na liście." : null;
}

function edytowalnePola(katalog) {
  return ((katalog && katalog.pola) || []).filter((p) => p.edytowalne !== false);
}

export function poczatkoweWartosci(miejsce, katalog) {
  const pola = {};
  for (const opis of (katalog && katalog.pola) || []) {
    if (opis.edytowalne === false) continue;
    const w = wartoscPola(miejsce.pola || {}, opis.pole);
    pola[opis.pole] = w === undefined ? null : w;
  }
  const tresc = {};
  for (const s of miejsce.sekcje || []) tresc[s.sekcja] = s.tresc || "";
  return { pola, tresc };
}

function znormalizujTekst(opis, w) {
  if (w === null || w === undefined) return null;
  const tekst = String(w).replace(/\r\n/g, "\n");
  const wynik = opis.wielowierszowy ? tekst.trim() : tekst.split(/\s+/).filter(Boolean).join(" ");
  return wynik === "" ? null : wynik;
}

/* Zmiany pól i treści względem odczytu; pole bez zmiany nie trafia do żądania (serwer odrzuca puste zmiany). */
export function zmianyFormularza(poczatek, biezace, katalog) {
  const pola = {};
  for (const opis of edytowalnePola(katalog)) {
    const stare = poczatek.pola[opis.pole];
    let nowe = biezace.pola[opis.pole];
    if (opis.typ === "tekst") nowe = znormalizujTekst(opis, nowe);
    if (opis.typ === "liczba") nowe = nowe === "" || nowe === undefined || nowe === null ? null : Number(nowe);
    if (nowe === undefined) nowe = null;
    let poprzednie = stare === undefined ? null : stare;
    // Lista wpisów bez pola w pliku i pusta lista to ten sam stan: pusta lista niczego nie zmienia.
    if (TYPY_WPISOW.includes(opis.typ) && poprzednie === null && Array.isArray(nowe) && !nowe.length) poprzednie = nowe;
    if (!rownaWartosc(poprzednie, nowe, opis.kolejnosc)) pola[opis.pole] = nowe;
  }
  const tresc = {};
  for (const sekcja of Object.keys(biezace.tresc)) {
    const stara = poczatek.tresc[sekcja] || "";
    const nowa = String(biezace.tresc[sekcja] || "").replace(/\r\n/g, "\n").trim();
    if (nowa !== stara.trim()) tresc[sekcja] = nowa;
  }
  return { pola, tresc };
}

export function liczbaZmian(zmiany) {
  return Object.keys(zmiany.pola).length + Object.keys(zmiany.tresc).length;
}

export function wysilkiModelu(katalog, model) {
  const wpis = (((katalog && katalog.opcje) || {}).modele || []).find((m) => m.wartosc === model);
  return wpis ? wpis.wysilki || [] : null;
}

/* Kontrola po stronie ekranu to tylko podpowiedź przed wysłaniem; ostatecznie pole sprawdza usługa. */
export function bladPola(opis, wartosc, biezace, katalog) {
  if (opis.typ === "liczba") {
    if (wartosc === null || wartosc === "" || wartosc === undefined) return null;
    const n = Number(wartosc);
    if (!Number.isInteger(n) || n < opis.min || n > opis.max) return "Podaj liczbę całkowitą od " + opis.min + " do " + opis.max + ".";
  }
  if (opis.typ === "tekst" && typeof wartosc === "string" && wartosc.length > (opis.maks || 200)) return "Najwyżej " + (opis.maks || 200) + " znaków.";
  if (opis.typ === "tekst" && opis.pole === "nazwa" && !String(wartosc || "").trim()) return "Nazwa nie może być pusta.";
  if (opis.typ === "wielokrotny" && opis.wymagane && (!Array.isArray(wartosc) || !wartosc.length)) return "Zaznacz co najmniej jedną pozycję.";
  if (TYPY_WPISOW.includes(opis.typ) && Array.isArray(wartosc) && wartosc.length && biezace && biezace.pola && biezace.pola["terytorium.zakres"] === "serwer") return "Zakres „serwer” nie ma własnych wpisów: wybierz zakres „projekt” albo opróżnij listę.";
  if (TYPY_WPISOW.includes(opis.typ)) {
    // Tekst wpisany w polu dodawania, ale niedodany do listy, zginąłby przy zapisie: blokuje podgląd, dopóki nie zostanie dodany albo wyczyszczony.
    const oczekujacy = String(((biezace && biezace.wpisy) || {})[opis.pole] || "").trim();
    if (oczekujacy) return bladWpisu(opis.typ, oczekujacy, wartosc) || "Wpisany tekst nie został dodany do listy. Wybierz „Dodaj” albo wyczyść pole.";
  }
  if (opis.pole === "wysilek" && wartosc && biezace && biezace.pola && !biezace.pola.rodzaj && !biezace.pola.model) return "Wysiłek wymaga wybranego modelu: najpierw wybierz model albo wyczyść wysiłek.";
  if (opis.pole === "wysilek" && wartosc) {
    const dostepne = wysilkiModelu(katalog, biezace.pola.model);
    if (dostepne && !dostepne.includes(wartosc)) return "Ten wysiłek nie jest dostępny dla wybranego modelu.";
  }
  return null;
}

export function bledyFormularza(biezace, katalog) {
  const bledy = {};
  for (const opis of edytowalnePola(katalog)) {
    const b = bladPola(opis, biezace.pola[opis.pole], biezace, katalog);
    if (b) bledy[opis.pole] = b;
  }
  return bledy;
}

const GRUPY_POL = [
  { id: "podstawowe", tytul: "Podstawowe", pola: ["nazwa", "opis", "rodzaj", "serwery", "konto", "uruchomienie", "wersja"] },
  { id: "model", tytul: "Model i limity", pola: ["model", "wysilek", "limity.czas_s", "limity.tury", "limity.podagenci_rownolegle"] },
  { id: "uprawnienia", tytul: "Uprawnienia i narzędzia", pola: ["uprawnienia.tryb", "narzedzia", "narzedzia_mcp", "agenci.wbudowani", "agenci.rownolegle"] },
  { id: "terytorium", tytul: "Terytorium i sandbox", pola: ["terytorium.zakres", "terytorium.komputer", "terytorium.zapis", "terytorium.odczyt", "terytorium.ukryte", "terytorium.siec"] },
  { id: "programy", tytul: "Programy Danaco", pola: ["programy.wszystkie", "programy.dziedziny"] },
  { id: "konta", tytul: "Konta, pamięć i polityka", pola: ["konta", "konta_modelu", "pamiec.dni", "pamiec.automatyczna", "polityka", "tresc.zrodlo", "tresc.dynamiczne"] },
];

/* Pola edytowalne w grupach tematycznych, a pola spoza znanych grup (np. dodane przez nowy katalog opcji) w grupie „Pozostałe”; nieedytowalne osobno. */
export function grupujPola(katalog) {
  const wszystkie = (katalog && katalog.pola) || [];
  const edytowalne = wszystkie.filter((p) => p.edytowalne !== false);
  const znane = new Set(GRUPY_POL.flatMap((g) => g.pola));
  const grupy = GRUPY_POL.map((g) => ({ id: g.id, tytul: g.tytul, pola: g.pola.map((id) => edytowalne.find((p) => p.pole === id)).filter(Boolean) }));
  const pozostale = edytowalne.filter((p) => !znane.has(p.pole));
  if (pozostale.length) grupy.push({ id: "pozostale", tytul: "Pozostałe", pola: pozostale });
  return { grupy: grupy.filter((g) => g.pola.length), tylkoDoOdczytu: wszystkie.filter((p) => p.edytowalne === false) };
}

/* Miejsca z rejestru bez powtórzeń: to samo miejsce działające na obu serwerach jest jedną pozycją z listą serwerów i najgorszą zgodnością. */
export function miejscaRejestru(miejsca) {
  const wynik = new Map();
  for (const m of Array.isArray(miejsca) ? miejsca : []) {
    if (!m || !m.id) continue;
    const status = m.zgodnosc ? m.zgodnosc.status : "nieoceniane";
    const wpis = wynik.get(m.id);
    if (!wpis) {
      wynik.set(m.id, { id: m.id, projekt: m.projekt, funkcja: m.funkcja, rodzaj: m.rodzaj, model: m.model, wysilek: m.wysilek, serwery: [m.serwer], konto: m.konto, sekcje: m.sekcje || {}, status, blad_pliku: m.blad_pliku || null });
    } else {
      if (!wpis.serwery.includes(m.serwer)) wpis.serwery.push(m.serwer);
      if ((WAGA_STATUSU[status] ?? 9) < (WAGA_STATUSU[wpis.status] ?? 9)) wpis.status = status;
    }
  }
  return [...wynik.values()].sort((a, b) => String(a.projekt).localeCompare(String(b.projekt), "pl") || String(a.funkcja).localeCompare(String(b.funkcja), "pl"));
}

/* Wartość pola w zdaniu dla właściciela; `maks` skraca długi tekst do tylu znaków (z wielokropkiem), np. w oknie potwierdzenia. */
export function pokazWartosc(w, maks) {
  let tekst;
  if (w === null || w === undefined) return "(brak)";
  if (typeof w === "boolean") return w ? "tak" : "nie";
  if (Array.isArray(w)) tekst = w.length ? w.join(", ") : "(pusto)";
  else tekst = String(w) === "" ? "(pusto)" : String(w);
  return maks && tekst.length > maks ? tekst.slice(0, maks - 1) + "…" : tekst;
}

/* Pola pliku miejsca jako lista par (ścieżka z kropką, wartość): obiekty są rozwijane, tablice i wartości proste są liśćmi. */
export function splaszczPola(pola, przedrostek) {
  const wynik = [];
  for (const [klucz, w] of Object.entries(pola || {})) {
    const sciezka = przedrostek ? przedrostek + "." + klucz : klucz;
    if (w !== null && typeof w === "object" && !Array.isArray(w)) wynik.push(...splaszczPola(w, sciezka));
    else wynik.push([sciezka, w]);
  }
  return wynik;
}

export function etykietyPol(katalog) {
  const wynik = {};
  for (const p of (katalog && katalog.pola) || []) wynik[p.pole] = p.etykieta;
  return wynik;
}

export function pozycjaEtykieta(opcja) {
  return opcja && opcja.etykieta ? opcja.etykieta : String(opcja && opcja.wartosc);
}

const AUTORZY_ZMIAN = {
  wlasciciel: { tekst: "Właściciel", poziom: "info" },
  agent: { tekst: "Agent", poziom: "uwaga" },
  "poza-panelem": { tekst: "Poza panelem", poziom: "neutralna" },
};

export function opisAutora(autor) {
  return AUTORZY_ZMIAN[autor] || AUTORZY_ZMIAN["poza-panelem"];
}
