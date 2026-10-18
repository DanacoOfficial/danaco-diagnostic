import { app } from "../../wspolne/stale.js";
import { h, id, ikona } from "../../wspolne/drzewo-dom.js";
import { ilosc } from "../../wspolne/formatowanie.js";
import {
  adresDanacoConfig, adresDodawaniaSerwera, adresDostepow, adresKontModelu, adresKosztow, adresMiejscaConfig, adresObszaru, adresPomocy, adresProfilu, adresPulpitu, adresStron, adresWydan,
} from "../../wspolne/trasy.js";
import { KARTY_CONFIG, miejscaRejestru } from "../../wspolne/config-model.js";
import { raportConfig } from "../../wspolne/config-dane.js";
import { OBSZARY } from "../../wspolne/rejestr-obszarow.js";
import { kolejnoscSerwerow } from "../../wspolne/serwery.js";
import { nawiguj } from "../../wspolne/historia-przegladarki.js";
import { cyklTeraz } from "../../wspolne/komunikacja.js";
import { pobierzOdczytZarzadzania } from "../../wspolne/zarzadzanie.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { testujPolaczenia } from "../polaczenia/polaczenia-ladowanie.js";
import { kluczTokenowGithub } from "../uwierzytelnienia/uwierzytelnienia-ladowanie.js";

/* ---------- Wyszukiwanie i paleta poleceń (skróty „/” i Ctrl+K, lupa w nagłówku), skróty „g …” i okno skrótów („?”) ----------
   Indeks powstaje w przeglądarce z danych już załadowanych (serwery, obszary, karty Danaco Config, miejsca z raportu, strony stałe); wynik to adres trasy,
   więc nie ma żadnego nowego zapytania do usługi. Trafia każdy wpis zawierający wszystkie wpisane słowa (bez rozróżniania wielkości liter i polskich znaków). */
const MAKS_WYNIKOW = 12;
const SZUKAJ = { wyniki: [], wybrany: 0 };

function normalizuj(tekst) {
  return String(tekst || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/ł/g, "l");
}

function wpis(tytul, opis, adres, dziala) {
  return { tytul, opis, adres, dziala, klucz: normalizuj(tytul + " " + opis) };
}

/* Polecenia palety: działanie od razu (odświeżenie, test) albo okno skutków akcji — ta sama droga co przycisk w obszarze. */
function oknoPolecenia(serwer, akcja, tytul, przycisk, coSieStanie) {
  otworzOknoAkcji({ serwer, akcja, cel: {}, kicker: "Paleta poleceń", tytul, przycisk, tytulSukcesu: "Wykonano", tytulBledu: "Nie udało się", fakty: [["Serwer", serwer]], coSieStanie,
    ryzyko: { poziom: "srednie", powod: "Szczegóły ryzyka poda usługa w tym oknie." }, cofniecie: "Opis cofnięcia poda usługa w tym oknie.", ostrzezenia: [] });
}

function polecenia() {
  const wynik = [wpis("Polecenie: odśwież stan serwerów", "pobierz stan teraz", null, cyklTeraz), wpis("Polecenie: skróty klawiszowe", "pomoc skrótów, klawiatura", null, otworzSkroty)];
  for (const s of kolejnoscSerwerow()) {
    wynik.push(
      wpis("Polecenie: testuj połączenia — " + s, "SSH, tunel, połączenie z Danaco Too, usługi sieciowe", null, () => { nawiguj(adresObszaru(s, "polaczenia")); testujPolaczenia(s, true); }),
      wpis("Polecenie: napraw połączenia — " + s, "test, naprawa, ponowny test", null, () => oknoPolecenia(s, "napraw-polaczenia", "Naprawić niedziałające połączenia?", "Napraw wszystkie",
        ["Usługa testuje połączenia, naprawia niedziałające i testuje je ponownie."])),
      wpis("Polecenie: synchronizuj konfigurację — " + s, "danaco-config, GitHub, złożenie miejsc", null, () => oknoPolecenia(s, "synchronizuj-konfiguracje", "Zsynchronizować konfigurację?", "Synchronizuj",
        ["Wysłanie, pobranie bez scalania i złożenie miejsc — tylko potrzebne kroki."])),
      wpis("Polecenie: sprawdź klucze GitHub — " + s, "uwierzytelnienia, ważność kluczy dostępu", null, () => {
        nawiguj(adresObszaru(s, "uwierzytelnienia"));
        pobierzOdczytZarzadzania(s, "tokeny-github", { test: true }, kluczTokenowGithub(s, true));
      }));
  }
  return wynik;
}

// Eksport publiczny dla testów składania strony: `test_pakiety_na_zadanie` szuka tej funkcji w złożonej stronie; poza tym modułem nikt jej nie importuje.
export function indeksSzukania() {
  const wynik = [
    wpis("Pulpit", "Stan serwerów", adresPulpitu()),
    wpis("Wydania", "Staging i produkcja, wydanie ze strony, cofnięcie", adresWydan()),
    wpis("Koszty i limity", "Zużycie kont modelu, limity pracy agentów, alarmy", adresKosztow()),
    wpis("Konta modelu", "Klucze dostępu kont, organizacje, reguły przełączania", adresKontModelu()),
    wpis("Dostępy", "Terminal i asystent na tej stronie, konsole, konta techniczne automatów, klucze SSH", adresDostepow()),
    wpis("Pomoc", "Jak czytać tę stronę", adresPomocy()),
    wpis("Profil", "Hasło, e-mail i logowanie", adresProfilu()),
    wpis("Strony i usługi", "Sprawdzane strony i usługi firmy, odwiedziny", adresStron()),
    wpis("Dodaj serwer", "Dodanie serwera do strony", adresDodawaniaSerwera()),
  ];
  for (const k of KARTY_CONFIG) wynik.push(wpis("Danaco Config: " + k.tekst, k.opis, adresDanacoConfig(k.id)));
  for (const serwer of kolejnoscSerwerow()) {
    for (const o of OBSZARY) wynik.push(wpis(o.tytul + " — " + serwer, "Obszar serwera " + serwer, adresObszaru(serwer, o.id)));
  }
  const raport = raportConfig().dane;
  if (raport) {
    for (const m of miejscaRejestru(raport.miejsca).values()) {
      wynik.push(wpis("Miejsce: " + (m.funkcja || m.id), m.id + " — strona miejsca", adresMiejscaConfig(m.id)));
      wynik.push(wpis("Zmień konfigurację: " + (m.funkcja || m.id), m.id + " — formularz zmiany, zapis i wdrożenie na wszystkich serwerach", adresMiejscaConfig(m.id, true)));
    }
  }
  return wynik.concat(polecenia());
}

// Eksport publiczny dla testów składania strony: `test_pakiety_na_zadanie` szuka tej funkcji w złożonej stronie; poza tym modułem nikt jej nie importuje.
export function szukaj(zapytanie, indeks) {
  const slowa = normalizuj(zapytanie).split(/\s+/).filter(Boolean);
  if (!slowa.length) return [];
  return indeks.filter((w) => slowa.every((s) => w.klucz.includes(s)))
    .sort((a, b) => normalizuj(a.tytul).indexOf(slowa[0]) - normalizuj(b.tytul).indexOf(slowa[0]) || a.tytul.length - b.tytul.length).slice(0, MAKS_WYNIKOW);
}

function okno() {
  return id("okno-szukaj");
}

function rysujWyniki() {
  const lista = id("szukaj-wyniki");
  // Polecenie nie ma własnego przycisku w opcji listy (zagnieżdżony element interaktywny): klika się całą opcję, a klawiaturą wybiera Enter w polu.
  lista.replaceChildren(...SZUKAJ.wyniki.map((w, i) => h("li", {
    klasa: "szukaj-wynik", rola: "option", "aria-selected": i === SZUKAJ.wybrany ? "true" : "false", id: "szukaj-wynik-" + i,
    onclick: w.dziala ? () => { SZUKAJ.wybrany = i; przejdzDoWybranego(); } : null,
  },
    w.dziala ? h("span", { klasa: "szukaj-polecenie" }, h("strong", null, w.tytul), h("span", { klasa: "szukaj-opis" }, w.opis))
      : h("a", { href: w.adres, onclick: () => okno().close() }, h("strong", null, w.tytul), h("span", { klasa: "szukaj-opis" }, w.opis)))));
  const pole = id("szukaj-pole");
  pole.setAttribute("aria-activedescendant", SZUKAJ.wyniki.length ? "szukaj-wynik-" + SZUKAJ.wybrany : "");
  id("szukaj-stan").textContent = !pole.value.trim() ? "Wpisz nazwę strony, serwera, obszaru, miejsca albo polecenia (np. „napraw”, „synchronizuj”)." : (SZUKAJ.wyniki.length ? ilosc(SZUKAJ.wyniki.length, "wynik", "wyniki", "wyników") + "." : "Brak wyników.");
}

function przejdzDoWybranego() {
  const w = SZUKAJ.wyniki[SZUKAJ.wybrany];
  if (!w) return;
  okno().close();
  if (w.dziala) w.dziala();
  else location.hash = w.adres;
}

function przyKlawiszuPola(e) {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") {
    e.preventDefault();
    const n = SZUKAJ.wyniki.length;
    if (n) SZUKAJ.wybrany = (SZUKAJ.wybrany + (e.key === "ArrowDown" ? 1 : n - 1)) % n;
    rysujWyniki();
  } else if (e.key === "Enter") {
    e.preventDefault();
    przejdzDoWybranego();
  }
}

function otworzSzukanie() {
  if (!app.sesja && app.tryb === "na-zywo") return;
  const o = okno();
  if (o.open) return;
  const pole = id("szukaj-pole");
  pole.value = "";
  SZUKAJ.wyniki = [];
  SZUKAJ.wybrany = 0;
  rysujWyniki();
  o.showModal();
  pole.focus();
}

function zbudujOkno() {
  const o = okno();
  if (o.childElementCount) return;
  o.append(
    h("h2", { id: "okno-szukaj-tytul", klasa: "szukaj-tytul" }, "Szukaj i polecenia"),
    h("input", {
      type: "search", id: "szukaj-pole", klasa: "szukaj-pole", autocomplete: "off", spellcheck: "false", rola: "combobox", "aria-expanded": "true", "aria-controls": "szukaj-wyniki",
      etykieta: "Szukaj stron, serwerów, obszarów, miejsc i poleceń", placeholder: "np. koszty, procesor, napraw połączenia, synchronizuj…",
      oninput: (e) => { SZUKAJ.wyniki = szukaj(e.target.value, indeksSzukania()); SZUKAJ.wybrany = 0; rysujWyniki(); }, onkeydown: przyKlawiszuPola,
    }),
    h("p", { id: "szukaj-stan", klasa: "szukaj-stan", "aria-live": "polite" }),
    h("ul", { id: "szukaj-wyniki", klasa: "szukaj-wyniki", rola: "listbox", etykieta: "Wyniki wyszukiwania" }),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => o.close() }, "Zamknij"));
}

/* Skróty: „/” i Ctrl+K (Cmd+K) — paleta, „?” — okno skrótów, „g” i litera — przejście (w obszarach: bieżący serwer). */
const SKROTY_G = {
  p: ["Pulpit", () => adresPulpitu()], d: ["Danaco Config", () => adresDanacoConfig()], w: ["Wydania", () => adresWydan()], k: ["Koszty i limity", () => adresKosztow()],
  m: ["Konta modelu", () => adresKontModelu()], h: ["Pomoc", () => adresPomocy()], n: ["Centrum napraw", (s) => adresObszaru(s, "centrum-napraw")],
  c: ["Połączenia", (s) => adresObszaru(s, "polaczenia")], a: ["Automatyzacje", (s) => adresObszaru(s, "automatyzacje")], u: ["Uwierzytelnienia", (s) => adresObszaru(s, "uwierzytelnienia")],
  s: ["Sesje Claude", (s) => adresObszaru(s, "sesje")], r: ["Naprawy (historia)", (s) => adresObszaru(s, "naprawy")],
};
const SKROTY_OGOLNE = [["Ctrl+K albo /", "Szukaj i polecenia"], ["?", "To okno: skróty klawiszowe"], ["Esc", "Zamknij okno albo panel"],
  ["↑ ↓, Enter", "Wybór w palecie i w tabelach"], ["Spacja, Shift+klik", "Zaznaczanie w tabelach (zakres z Shift)"]];
let czasG = 0;

function serwerSkrotu() {
  return (app.trasa && app.trasa.serwer) || kolejnoscSerwerow()[0];
}

function otworzSkroty() {
  const o = id("okno-skrotow");
  if (o.open) return;
  const wiersz = (klawisz, opis, i) => h("tr", { klucz: "skrot|" + i }, h("th", { scope: "row" }, h("kbd", null, klawisz)), h("td", null, opis));
  o.replaceChildren(h("h2", { id: "okno-skrotow-tytul", klasa: "szukaj-tytul" }, "Skróty klawiszowe"),
    h("table", { klasa: "szukaj-skroty" }, h("caption", { klasa: "tylko-czytnik" }, "Skróty klawiszowe"), h("tbody", null,
      SKROTY_OGOLNE.map((s, i) => wiersz(s[0], s[1], i)), Object.entries(SKROTY_G).map(([k, [opis]], i) => wiersz("g " + k, "Przejdź: " + opis, "g" + i)))),
    h("p", { klasa: "szukaj-stan" }, "Skróty nie działają, gdy kursor jest w polu tekstowym. ", h("a", { href: adresPomocy(), onclick: () => o.close() }, "Pełna pomoc")),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", onclick: () => o.close() }, "Zamknij"));
  o.showModal();
}

/* Pisanie w polu, liście albo edytorze (także zagnieżdżonym: edytor kodu, terminal) nigdy nie uruchamia skrótu. */
function wPoluTekstowym(e) {
  const sciezka = (e.composedPath ? e.composedPath() : [e.target]).concat(document.activeElement || []);
  return sciezka.some((el) => !!el && el.nodeType === 1 && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName)
    || (el.classList && (el.classList.contains("cm-editor") || el.classList.contains("cm-content") || el.classList.contains("xterm")))));
}

function przyKlawiszu(e) {
  if (e.defaultPrevented) return;
  if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") { e.preventDefault(); otworzSzukanie(); return; }
  if (e.ctrlKey || e.metaKey || e.altKey || wPoluTekstowym(e) || document.querySelector("dialog[open]")) { czasG = 0; return; }
  if (e.key === "/") { e.preventDefault(); otworzSzukanie(); return; }
  if (e.key === "?") { e.preventDefault(); otworzSkroty(); return; }
  if (czasG && Date.now() - czasG < 1500 && SKROTY_G[e.key]) { czasG = 0; e.preventDefault(); nawiguj(SKROTY_G[e.key][1](serwerSkrotu())); return; }
  czasG = e.key === "g" ? Date.now() : 0;
}

/* Lupa w nagłówku i skrót „/” (poza polami tekstowymi). */
export function przygotujSzukanie() {
  zbudujOkno();
  const przycisk = id("przycisk-szukaj");
  przycisk.replaceChildren(ikona("lupa"));
  przycisk.setAttribute("aria-label", "Szukaj");
  przycisk.setAttribute("aria-keyshortcuts", "/ Control+K");
  przycisk.setAttribute("data-opis", "Szuka stron, serwerów, obszarów i miejsc oraz uruchamia polecenia (naprawa połączeń, synchronizacja, testy). Skróty: / albo Ctrl+K; ? — lista skrótów.");
  przycisk.onclick = otworzSzukanie;
  document.addEventListener("keydown", przyKlawiszu);
}
