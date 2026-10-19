import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { kontekstWdrozeniaPolityki } from "../../wspolne/config-zasoby-akcje.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { blokPodgladuZasobu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { komunikat } from "../komunikat/komunikat.js";
import { zarejestrujBlokadePrzeladowania } from "../nowa-wersja/nowa-wersja.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { plakietka } from "../plakietka/plakietka.js";

/* ---------- Okno „Polityka serwera”: ustawienia środowiska, język, wykluczenia i hooki zarządzanej polityki Code CLI serwera, z blokadami pozycji zabronionych i chronionych hooków ---------- */
const SERWERY = ["danaco-server", "danaco-nexus"];
const stanPolityki = { serwer: "danaco-server", id: null, baza: null, numer: 0, poczatek: null, biezace: null, env: [], autor: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0, nowyHook: { zdarzenie: "", matcher: "", polecenie: "", limit: "" } };

/* Niezapisane zmiany polityki serwera wstrzymują samoczynne przeładowanie na nową wersję programu. */
zarejestrujBlokadePrzeladowania(() => !!stanPolityki.poczatek && Object.keys(zmienionePolityki()).length > 0);

function kopiaPolityki(x) {
  return JSON.parse(JSON.stringify(x));
}

function stabilny(w) {
  if (Array.isArray(w)) return w.map(stabilny);
  if (w && typeof w === "object") return Object.fromEntries(Object.keys(w).sort().map((k) => [k, stabilny(w[k])]));
  return w;
}

function rownePolityki(a, b) {
  return JSON.stringify(stabilny(a)) === JSON.stringify(stabilny(b));
}

function zmianaPolityki() {
  Object.assign(stanPolityki, { podglad: null, blad: null });
  odswiezWidok();
}

function envJakoObiekt() {
  return Object.fromEntries(stanPolityki.env.filter(([n]) => n.trim() !== "").map(([n, w]) => [n.trim(), w]));
}

function przygotujPolityke(dane) {
  const klucz = dane.serwer;
  if (stanPolityki.id === klucz && stanPolityki.baza === dane.baza) return;
  const poczatek = { env: dane.env, language: dane.language || "", claudeMdExcludes: dane.claudeMdExcludes, hooks: dane.hooks };
  Object.assign(stanPolityki, { id: klucz, baza: dane.baza, numer: stanPolityki.numer + 1, poczatek, biezace: kopiaPolityki(poczatek), env: Object.entries(dane.env), autor: "wlasciciel", podglad: null, trwa: false, blad: null });
}

function zmienionePolityki() {
  const biezace = { ...stanPolityki.biezace, env: envJakoObiekt(), language: String(stanPolityki.biezace.language || "").trim() };
  const wynik = {};
  for (const pole of Object.keys(stanPolityki.poczatek)) if (!rownePolityki(biezace[pole], stanPolityki.poczatek[pole])) wynik[pole] = biezace[pole];
  return wynik;
}

async function przygotujPodgladPolityki(dane) {
  Object.assign(stanPolityki, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "polityka-serwera", serwer: dane.serwer, baza: dane.baza, autor: stanPolityki.autor, ...zmienionePolityki() });
  stanPolityki.trwa = false;
  if (odp.ok) {
    stanPolityki.podglad = odp.dane;
    stanPolityki.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanPolityki.blad = odp;
  }
  odswiezWidok();
}

function chroniony(dane, polecenie) {
  return tablica(dane.chronione_programy).includes(String(polecenie).split(" ")[0].split("/").pop());
}

function blokZmiennych() {
  return blok({ klucz: "config-polityka-env", tytul: "Ustawienia środowiska polityki", klasaTytulu: "k-tytul-karty", podtytul: "Obowiązują w każdej sesji na serwerze. Ustawień zabronionych w katalogu Code CLI i sekretów usługa nie przyjmie." },
    h("div", { klasa: "config-polityka-wiersze", klucz: "polityka|env|" + stanPolityki.numer }, stanPolityki.env.map(([nazwa, wartosc], i) => h("div", { klasa: "config-polityka-wiersz", klucz: "polityka|env|" + stanPolityki.numer + "|" + i },
      h("input", { type: "text", "aria-label": "Nazwa ustawienia środowiska", klucz: "polityka|env-n|" + stanPolityki.numer + "|" + i, wartosc: nazwa, autocomplete: "off", spellcheck: "false", oninput: (e) => { stanPolityki.env[i][0] = e.target.value; zmianaPolityki(); } }),
      h("input", { type: "text", "aria-label": "Wartość ustawienia " + nazwa, klucz: "polityka|env-w|" + stanPolityki.numer + "|" + i, wartosc, autocomplete: "off", spellcheck: "false", oninput: (e) => { stanPolityki.env[i][1] = e.target.value; zmianaPolityki(); } }),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", etykieta: "Usuń ustawienie " + nazwa, opis: "Usuwa ustawienie środowiska z polityki po zapisie.", onclick: () => { stanPolityki.env.splice(i, 1); zmianaPolityki(); } }, "Usuń"))),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", klucz: "polityka|env-dodaj", opis: "Dodaje pusty wiersz na nowe ustawienie środowiska.", onclick: () => { stanPolityki.env.push(["", ""]); zmianaPolityki(); } }, "Dodaj ustawienie")));
}

function blokJezyka() {
  return blok({ klucz: "config-polityka-jezyk", tytul: "Język i wykluczenia", klasaTytulu: "k-tytul-karty" },
    h("div", { klasa: "pole", klucz: "polityka|jezyk|" + stanPolityki.numer }, h("label", { for: "config-polityka-jezyk" }, "Język odpowiedzi modelu"),
      h("input", { type: "text", id: "config-polityka-jezyk", klucz: "polityka|j|" + stanPolityki.numer, wartosc: stanPolityki.biezace.language, autocomplete: "off", oninput: (e) => { stanPolityki.biezace.language = e.target.value; zmianaPolityki(); } })),
    h("div", { klasa: "pole config-polityka-szerokie", klucz: "polityka|wykluczenia|" + stanPolityki.numer }, h("label", { for: "config-polityka-wykluczenia" }, "Pliki CLAUDE.md pomijane w sesjach (wzorce, po jednym w wierszu)"),
      h("textarea", { klasa: "config-polityka-tekst", id: "config-polityka-wykluczenia", rows: "4", klucz: "polityka|w|" + stanPolityki.numer, spellcheck: "false", wartosc: stanPolityki.biezace.claudeMdExcludes.join("\n"),
        oninput: (e) => { stanPolityki.biezace.claudeMdExcludes = e.target.value.split("\n").map((x) => x.trim()).filter(Boolean); zmianaPolityki(); } })));
}

function usunHook(zdarzenie, g, i) {
  const grupy = stanPolityki.biezace.hooks[zdarzenie];
  grupy[g].hooks.splice(i, 1);
  if (!grupy[g].hooks.length) grupy.splice(g, 1);
  if (!grupy.length) delete stanPolityki.biezace.hooks[zdarzenie];
  zmianaPolityki();
}

function dodajHook() {
  const n = stanPolityki.nowyHook;
  const hook = { type: "command", command: n.polecenie.trim(), ...(n.limit ? { timeout: Number(n.limit) } : {}) };
  stanPolityki.biezace.hooks[n.zdarzenie] = (stanPolityki.biezace.hooks[n.zdarzenie] || []).concat({ matcher: n.matcher.trim(), hooks: [hook] });
  stanPolityki.nowyHook = { zdarzenie: "", matcher: "", polecenie: "", limit: "" };
  zmianaPolityki();
}

function blokHookow(dane) {
  const n = stanPolityki.nowyHook;
  const wiersze = Object.entries(stanPolityki.biezace.hooks).flatMap(([zdarzenie, grupy]) => grupy.flatMap((grupa, g) => tablica(grupa.hooks).map((hook, i) => ({ zdarzenie, g, i, matcher: grupa.matcher || "", polecenie: hook.command, limit: hook.timeout }))));
  return blok({ klucz: "config-polityka-hooki", tytul: "Hooki polityki", klasaTytulu: "k-tytul-karty", podtytul: "Hook to program, który serwer uruchamia w sesji przy wybranym zdarzeniu, np. przed użyciem narzędzia. Hooki chronione (straże i hooki sesji serwera) są zablokowane: nie można ich usunąć ani zmienić. Nowy hook musi być programem z /usr/local/sbin, który ma wiersz w manifeście serwera." },
    h("ul", { klasa: "config-polityka-hooki", klucz: "polityka|hooki|" + stanPolityki.numer }, wiersze.map((w) => {
      const zablokowany = chroniony(dane, w.polecenie);
      return h("li", { klasa: "config-polityka-hook", klucz: "polityka|hook|" + w.zdarzenie + "|" + w.g + "|" + w.i },
        h("strong", null, w.zdarzenie), w.matcher ? h("span", { klasa: "przyciszone" }, " (" + w.matcher + ")") : null, h("code", { klasa: "config-polityka-polecenie" }, w.polecenie),
        w.limit ? h("span", { klasa: "przyciszone" }, w.limit + " s") : null,
        zablokowany ? plakietka("info", "chroniony", "Guard albo hook sesji serwera: nie można go usunąć.", null)
          : h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", etykieta: "Usuń hook " + w.polecenie, opis: "Usuwa hook z polityki po zapisie.", onclick: () => usunHook(w.zdarzenie, w.g, w.i) }, "Usuń"));
    })),
    h("div", { klasa: "config-polityka-nowy", klucz: "polityka|nowy-hook|" + stanPolityki.numer },
      h("select", { "aria-label": "Zdarzenie hooka", klucz: "polityka|nz|" + stanPolityki.numer, onchange: (e) => { n.zdarzenie = e.target.value; } },
        h("option", { value: "" }, "(zdarzenie)"), tablica(dane.zdarzenia).map((z) => h("option", { value: z, selected: z === n.zdarzenie ? true : null, klucz: "polityka|z|" + z }, z))),
      h("input", { type: "text", "aria-label": "Dopasowanie narzędzia", placeholder: "dopasowanie (pusty = każde)", klucz: "polityka|nm|" + stanPolityki.numer, wartosc: n.matcher, autocomplete: "off", oninput: (e) => { n.matcher = e.target.value; } }),
      h("input", { type: "text", "aria-label": "Polecenie hooka", placeholder: "/usr/local/sbin/program argument", list: "config-polityka-polecenia", klucz: "polityka|np|" + stanPolityki.numer, wartosc: n.polecenie, autocomplete: "off", spellcheck: "false", oninput: (e) => { n.polecenie = e.target.value; } }),
      h("datalist", { id: "config-polityka-polecenia" }, tablica(dane.dostepne_polecenia).filter((p) => p.startsWith("/usr/local/sbin/")).map((p) => h("option", { value: p, klucz: "polityka|dl|" + p }))),
      h("input", { type: "number", min: "1", max: "600", "aria-label": "Limit czasu w sekundach", placeholder: "limit s", klucz: "polityka|nl|" + stanPolityki.numer, wartosc: n.limit, oninput: (e) => { n.limit = e.target.value; } }),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Dodaje hook do polityki po zapisie. Usługa sprawdzi program i limit przy podglądzie.",
        onclick: () => { if (n.zdarzenie && n.polecenie.trim()) dodajHook(); } }, "Dodaj hook")));
}

function blokWdrozenia(dane) {
  return blok({ klucz: "config-polityka-wdrozenie", tytul: "Wdrożenie do /etc/claude-code", klasaTytulu: "k-tytul-karty", podtytul: "Zapisana zmiana działa w sesjach dopiero po wdrożeniu. Usługa najpierw sprawdza politykę, potem ją zapisuje i porównuje z repozytorium." },
    h("p", { klasa: "przyciszone" }, "Miejsca przejmujące politykę tego serwera: " + (tablica(dane.miejsca).join(", ") || "brak") + "."),
    h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", klucz: "polityka|wdroz", opis: "Otwiera okno potwierdzenia wdrożenia polityki zatwierdzonej w repozytorium konfiguracji.", onclick: () => otworzOknoAkcji(kontekstWdrozeniaPolityki(dane.serwer)) },
      "Wdróż politykę serwera " + dane.serwer + "…"));
}

function formularzPolityki(dane, serwerZapisu) {
  przygotujPolityke(dane);
  const liczba = Object.keys(zmienionePolityki()).length;
  return [
    komunikat("uwaga", "Polityka obowiązuje w każdej sesji każdego konta na serwerze " + dane.serwer + ". Błąd w niej mógłby zablokować także sesje, którymi się ją naprawia, dlatego zmiana przechodzi wdrożenie próbne przed zapisem.", null),
    dane.inne_klucze.length ? komunikat("info", "Pozostałe ustawienia polityki (" + dane.inne_klucze.join(", ") + ") nie są zmieniane w tym oknie.", null) : null,
    blokZmiennych(), blokJezyka(), blokHookow(dane),
    blok({ klucz: "config-polityka-dzialania", tytul: "Podgląd i zapis", klasaTytulu: "k-tytul-karty" },
      h("div", { klasa: "config-polityka-przyciski", klucz: "polityka|przyciski|" + stanPolityki.numer },
        h("p", { klasa: "config-polityka-zmiany", "aria-live": "polite" }, liczba ? "Zmienione ustawienia: " + liczba + "." : "Nic nie zmieniono."),
        h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: liczba && !stanPolityki.trwa ? null : true, opis: "Sprawdza zmianę blokadami katalogu, wdrożeniem próbnym polityki i złożeniem miejsc; niczego nie zapisuje.", onclick: () => przygotujPodgladPolityki(dane) },
          stanPolityki.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: liczba ? null : true, opis: "Przywraca wartości z odczytu i odrzuca wpisane zmiany.", onclick: () => { stanPolityki.id = null; zmianaPolityki(); } }, "Odrzuć zmiany")),
      blokPodgladuZasobu(stanPolityki, { serwerZapisu, klucz: "polityka", tytul: "Podgląd zmiany polityki", poSukcesie: () => { stanPolityki.id = null; } })),
    blokWdrozenia(dane),
  ];
}

export function trescPolityki(raport) {
  const serwerZapisu = raport.serwer_zapisu;
  const wybor = h("div", { klasa: "config-polityka-serwery", klucz: "polityka|serwery", rola: "group", "aria-label": "Serwer" }, SERWERY.map((s) => h("button", {
    type: "button", klasa: ["przycisk okno-przycisk przycisk-maly", stanPolityki.serwer === s ? null : "przycisk-obrys"], klucz: "polityka|serwer|" + s, "aria-pressed": stanPolityki.serwer === s ? "true" : "false",
    onclick: () => { stanPolityki.serwer = s; odswiezWidok(); } }, s)));
  const sciezka = "/api/danaco-config/polityka-serwera?serwer=" + encodeURIComponent(stanPolityki.serwer);
  const wpis = wpisZasobu(sciezka);
  pobierzZasob(sciezka, false);
  if (!wpis.dane) return [wybor, wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasob(sciezka, true), "polityka|blad") : ladowanie("Wczytuję politykę serwera…", "polityka|ladowanie")];
  return [wybor, ...formularzPolityki(wpis.dane, serwerZapisu), h("p", { klasa: "k-maly", klucz: "polityka|licznik" }, ilosc(tablica(wpis.dane.hooki).length, "hook", "hooki", "hooków") + " w polityce.")];
}
