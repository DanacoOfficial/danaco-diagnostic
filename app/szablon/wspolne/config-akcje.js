import { pokazWartosc } from "./config-model.js";
import { uniewaznijDaneConfig } from "./config-dane.js";
import { otworzOknoAkcji } from "../komponenty/okno-naprawy/okno-naprawy.js";

/* ---------- Danaco Config: konteksty okna potwierdzenia dla zapisu, cofnięcia, publikacji i wdrożenia ---------- */
const KICKER = "Danaco Config";
// Nadtytuł okna potwierdzenia: nazwa obszaru, którego dotyczy akcja (zakładka nazywa się „Danaco Config”, ale zmienia miejsca Code CLI), i rodzaj akcji.
const NADTYTUL = "Miejsca Code CLI";

export function kontekstWdrozenia(serwer, miejsce) {
  return {
    serwer, akcja: "wdroz-konfiguracje-miejsca", tytulSukcesu: "Konfiguracja wdrożona", tytulBledu: "Nie wykonano zmiany", cel: { miejsce }, kicker: KICKER, nadtytul: NADTYTUL + " · wdrożenie", tytul: "Wdrożyć konfigurację na tym serwerze?", przycisk: "Wdróż konfigurację",
    fakty: [["Serwer", serwer], ["Miejsce", miejsce]],
    coSieStanie: ["Serwer pobierze zatwierdzenia konfiguracji (tylko dopisywanie, bez scalania) i złoży miejsce z próbą Code CLI."],
    ryzyko: { poziom: "niskie", powod: "Pobranie dopisuje zatwierdzenia, a poprzednia konfiguracja złożona wraca przy błędzie próby." },
    cofniecie: "Cofnięcie zmiany w historii konfiguracji i ponowne wdrożenie.", ostrzezenia: [], poSukcesie: uniewaznijDaneConfig,
  };
}

/* Kroki, które usługa wskazała po udanym zapisie: każdy przechodzi tę samą drogę przygotowania i potwierdzenia. */
function nastepneZWyniku(dane) {
  const lista = dane && dane.szczegoly && Array.isArray(dane.szczegoly.nastepne) ? dane.szczegoly.nastepne : [];
  return lista.filter((n) => n && n.akcja === "wdroz-konfiguracje-miejsca" && n.cel && typeof n.cel.miejsce === "string" && typeof n.serwer === "string").map((n) => ({
    tekst: "Wdróż na " + n.serwer, opis: "Przygotowuje pobranie zmiany na drugim serwerze i pokazuje okno potwierdzenia.", dziala: () => otworzOknoAkcji(kontekstWdrozenia(n.serwer, n.cel.miejsce)),
  }));
}

function faktyZmian(podglad) {
  const pola = (podglad.roznice_pol || []).map((r) => [r.etykieta, pokazWartosc(r.bylo) + " → " + pokazWartosc(r.jest)]);
  const tresc = (podglad.roznice_tresci || []).map((r) => ["Treść: " + r.etykieta, r.znaki_bylo + " → " + r.znaki_jest + " znaków"]);
  return pola.concat(tresc);
}

/* Pola izolacji miejsca: wyłączenie któregoś zmienia ochronę miejsca, więc okno potwierdzenia mówi o tym wprost (zwykłym przyciskiem, bez wpisywania czegokolwiek). */
const OSTRZEZENIA_IZOLACJI = {
  "izolacja.ukryj_polityke_anthropic": "Po tej zmianie w tym miejscu obowiązują zasady zarządzane dostawcy modelu z katalogu /etc/claude-code, a nie tylko zasady Danaco. Zmienia to, co wolno modelowi. Zapisz, tylko jeśli tak ma być.",
  "izolacja.bwrap": "Po tej zmianie miejsce przestaje działać w pełnym sandboxie. Ograniczenia dostępu do plików zostają tylko tam, gdzie daje je usługa. Zapisz, tylko jeśli tak ma być.",
};

function ostrzezeniaZmian(podglad) {
  const wynik = [];
  for (const r of podglad.roznice_pol || []) {
    const pole = r.pole in OSTRZEZENIA_IZOLACJI ? r.pole : r.plik === "profile.json" && r.sciezka in OSTRZEZENIA_IZOLACJI ? r.sciezka : null;
    if (pole && (r.jest === false || r.jest === null || r.jest === undefined) && r.bylo === true && !wynik.includes(OSTRZEZENIA_IZOLACJI[pole])) wynik.push(OSTRZEZENIA_IZOLACJI[pole]);
  }
  return wynik;
}

export function kontekstZapisu(serwer, podglad) {
  return {
    serwer, akcja: "zapisz-konfiguracje-miejsca", tytulSukcesu: "Konfiguracja zapisana", tytulBledu: "Nie wykonano zmiany", cel: { miejsce: podglad.miejsce, propozycja: podglad.propozycja }, kicker: KICKER, nadtytul: NADTYTUL + " · zapis", tytul: "Zapisać zmianę konfiguracji miejsca?", przycisk: "Zapisz zmianę",
    fakty: [["Miejsce", podglad.miejsce], ["Autor zmiany", podglad.autor === "agent" ? "agent" : "właściciel"]].concat(faktyZmian(podglad)),
    coSieStanie: ["Zmiana zostanie zatwierdzona w repozytorium konfiguracji i od razu złożona z próbą Code CLI; działa od następnego uruchomienia miejsca."],
    ryzyko: podglad.ryzyko, cofniecie: "Tak: w zakładce Historia zmian przycisk „Cofnij” przy tej zmianie.", ostrzezenia: ostrzezeniaZmian(podglad),
    poSukcesie: uniewaznijDaneConfig, nastepne: nastepneZWyniku,
  };
}

export function kontekstCofniecia(serwer, zmiana) {
  return {
    serwer, akcja: "cofnij-zmiane-konfiguracji", tytulSukcesu: "Zmiana cofnięta", tytulBledu: "Nie wykonano zmiany", cel: { commit: zmiana.pelny }, kicker: KICKER, nadtytul: NADTYTUL + " · cofnięcie", tytul: "Cofnąć zmianę konfiguracji?", przycisk: "Cofnij zmianę",
    fakty: [["Miejsce", (zmiana.miejsca || []).join(", ")], ["Cofana zmiana", zmiana.commit + ": " + zmiana.temat]],
    coSieStanie: ["Pliki miejsca wrócą do stanu sprzed tej zmiany, a konfiguracja zostanie złożona z próbą Code CLI. Cofnięcie jest nowym zatwierdzeniem w historii."],
    ryzyko: { poziom: "srednie", powod: "Cofnięcie zmienia działanie miejsca od następnego uruchomienia." }, cofniecie: "Tak: zapisz konfigurację ponownie z żądanymi wartościami.", ostrzezenia: [],
    poSukcesie: uniewaznijDaneConfig, nastepne: nastepneZWyniku,
  };
}

export function kontekstPublikacji(serwer) {
  return {
    serwer, akcja: "opublikuj-konfiguracje", tytulSukcesu: "Zmiany wysłane do GitHuba", tytulBledu: "Nie wykonano zmiany", cel: {}, kicker: KICKER, nadtytul: NADTYTUL + " · publikacja", tytul: "Wysłać zmiany konfiguracji do GitHuba?", przycisk: "Wyślij do GitHuba",
    fakty: [["Serwer", serwer]],
    coSieStanie: ["Zatwierdzone zmiany konfiguracji, których nie ma jeszcze na GitHubie, zostaną tam wysłane; drugi serwer pobierze je akcją „wdróż”."],
    ryzyko: { poziom: "niskie", powod: "Wysłanie tylko dodaje zatwierdzone zmiany, bez nadpisywania historii." },
    cofniecie: "Wysłanej zmiany cofa się nową zmianą.", ostrzezenia: [], poSukcesie: uniewaznijDaneConfig,
  };
}
