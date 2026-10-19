import { h } from "../../wspolne/drzewo-dom.js";
import { ilosc, tablica } from "../../wspolne/formatowanie.js";
import { miejscaRejestru } from "../../wspolne/config-model.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../wspolne/config-zasoby-dane.js";
import { bladPobierania, ladowanie } from "../../wspolne/elementy-config.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { blok } from "../blok/blok.js";
import { blokPodgladuZasobu } from "../config-podglad-zasobu/config-podglad-zasobu.js";
import { komunikat } from "../komunikat/komunikat.js";
import { zarejestrujBlokadePrzeladowania } from "../nowa-wersja/nowa-wersja.js";

/* ---------- Okno „Narzędzia Danaco”: wybór serwerów narzędzi (MCP), ich narzędzi i programów dostępnych w sesji miejsca ---------- */
const stanMcp = { miejsce: "", id: null, baza: null, numer: 0, poczatek: null, biezace: null, autor: "wlasciciel", podglad: null, trwa: false, blad: null, wygasaO: 0, nowe: {} };

/* Niezapisane zmiany narzędzi Danaco wstrzymują samoczynne przeładowanie na nową wersję programu. */
zarejestrujBlokadePrzeladowania(() => !!stanMcp.poczatek && Object.keys(zmienioneMcp()).length > 0);

function kopiaMcp(x) {
  return JSON.parse(JSON.stringify(x));
}

function zmianaMcp() {
  Object.assign(stanMcp, { podglad: null, blad: null });
  odswiezWidok();
}

/* Pole „po jednym w wierszu” → lista niepustych, przyciętych wierszy. */
function listaZWierszy(tekst) {
  return tekst.split("\n").map((w) => w.trim()).filter(Boolean);
}

function przygotujMcp(dane) {
  if (stanMcp.id === dane.id && stanMcp.baza === dane.baza) return;
  const poczatek = { mcp: dane.mcp, mcp_aplikacji: dane.mcp_aplikacji, mcp_tylko_z_miejsca: dane.mcp_tylko_z_miejsca === undefined ? null : dane.mcp_tylko_z_miejsca, programy: dane.programy === undefined ? null : dane.programy };
  Object.assign(stanMcp, { id: dane.id, baza: dane.baza, numer: stanMcp.numer + 1, poczatek, biezace: kopiaMcp(poczatek), autor: "wlasciciel", podglad: null, trwa: false, blad: null, nowe: {} });
}

function zmienioneMcp() {
  const wynik = {};
  for (const pole of Object.keys(stanMcp.poczatek)) {
    if (JSON.stringify(stanMcp.biezace[pole]) !== JSON.stringify(stanMcp.poczatek[pole]) && stanMcp.biezace[pole] !== null) wynik[pole] = stanMcp.biezace[pole];
  }
  return wynik;
}

async function przygotujPodgladMcp(dane) {
  Object.assign(stanMcp, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ rodzaj: "mcp", miejsce: dane.id, baza: dane.baza, autor: stanMcp.autor, ...zmienioneMcp() });
  stanMcp.trwa = false;
  if (odp.ok) {
    stanMcp.podglad = odp.dane;
    stanMcp.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    stanMcp.blad = odp;
  }
  odswiezWidok();
}

function przelaczMcp(lista, wartosc, zaznaczone) {
  const reszta = lista.filter((w) => w !== wartosc);
  return zaznaczone ? reszta.concat(wartosc) : reszta;
}

function pole(nazwa) {
  return stanMcp.biezace[nazwa];
}

function serwerMcp(s) {
  const calyId = "mcp__" + s.nazwa;
  const wybrane = pole("mcp");
  const calyWybrany = wybrane.includes(calyId);
  const znane = new Set(s.narzedzia);
  const dodatkowe = wybrane.filter((w) => w.startsWith(calyId + "__") && !znane.has(w.slice(calyId.length + 2)));
  const nazwy = s.narzedzia.concat(dodatkowe.map((w) => w.slice(calyId.length + 2)));
  return h("fieldset", { klasa: "config-mcp-zestaw", klucz: "mcp|serwer|" + stanMcp.numer + "|" + s.nazwa },
    h("legend", null, s.nazwa + (s.zrodlo === "aplikacja" ? " (serwer hostowany przez aplikację)" : "")),
    h("label", { klasa: "config-mcp-opcja", klucz: "mcp|caly|" + s.nazwa }, h("input", { type: "checkbox", checked: calyWybrany ? true : null,
      onchange: (e) => { stanMcp.biezace.mcp = przelaczMcp(wybrane, calyId, e.target.checked); zmianaMcp(); } }), h("span", null, "Cały serwer (wszystkie jego narzędzia)")),
    h("div", { klasa: "config-mcp-opcje" }, nazwy.map((n) => h("label", { klasa: "config-mcp-opcja", klucz: "mcp|n|" + s.nazwa + "|" + n },
      h("input", { type: "checkbox", disabled: calyWybrany ? true : null, checked: calyWybrany || wybrane.includes(calyId + "__" + n) ? true : null,
        onchange: (e) => { stanMcp.biezace.mcp = przelaczMcp(wybrane, calyId + "__" + n, e.target.checked); zmianaMcp(); } }), h("span", null, n)))),
    !s.pelna_lista ? h("div", { klasa: "config-mcp-dodaj", klucz: "mcp|dodaj|" + s.nazwa },
      h("input", { type: "text", "aria-label": "Nazwa narzędzia serwera " + s.nazwa, placeholder: "nazwa narzędzia", klucz: "mcp|dodaj-pole|" + stanMcp.numer + "|" + s.nazwa, autocomplete: "off", spellcheck: "false",
        wartosc: stanMcp.nowe[s.nazwa] || "", oninput: (e) => { stanMcp.nowe[s.nazwa] = e.target.value.trim(); } }),
      h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys przycisk-maly", opis: "Dodaje narzędzie do listy tego serwera. Czy nazwa istnieje, sprawdza składanie przed zapisem.",
        onclick: () => { const n = stanMcp.nowe[s.nazwa]; if (n) { stanMcp.biezace.mcp = przelaczMcp(stanMcp.biezace.mcp, calyId + "__" + n, true); stanMcp.nowe[s.nazwa] = ""; zmianaMcp(); } } }, "Dodaj narzędzie")) : null);
}

function blokProgramow(programy) {
  const p = pole("programy");
  const wszystkie = p === null || p.wszystkie === true;
  const ustaw = (zmiany) => { stanMcp.biezace.programy = { wszystkie: false, dziedziny: [], programy: [], ...(p && !p.wszystkie ? p : {}), ...zmiany }; zmianaMcp(); };
  const dziedziny = tablica(programy && programy.dziedziny);
  return blok({ klucz: "config-mcp-programy", tytul: "Programy dostępne w sesji", klasaTytulu: "k-tytul-karty", podtytul: "Serwer „danaco-programs” pokazuje i uruchamia tylko programy z tego przydziału." },
    h("fieldset", { klasa: "config-mcp-zestaw", klucz: "mcp|programy-tryb|" + stanMcp.numer }, h("legend", null, "Zakres"),
      [["wszystkie", "Cały katalog programów" + (p === null ? " (domyślnie, brak ograniczeń)" : "")], ["wybrane", "Tylko wybrane dziedziny i programy"]].map(([wartosc, tekst]) => h("label", { klasa: "config-mcp-opcja", klucz: "mcp|tryb|" + wartosc },
        h("input", { type: "radio", name: "config-mcp-programy", checked: (wartosc === "wszystkie") === wszystkie ? true : null,
          onchange: () => { stanMcp.biezace.programy = { wszystkie: wartosc === "wszystkie", dziedziny: [], programy: [] }; zmianaMcp(); } }), h("span", null, tekst)))),
    wszystkie ? null : [
      h("fieldset", { klasa: "config-mcp-zestaw", klucz: "mcp|dziedziny|" + stanMcp.numer }, h("legend", null, "Dziedziny"),
        dziedziny.length ? h("div", { klasa: "config-mcp-opcje" }, dziedziny.map((d) => h("label", { klasa: "config-mcp-opcja", klucz: "mcp|d|" + d.nazwa, opis: d.opis || null },
          h("input", { type: "checkbox", checked: p.dziedziny.includes(d.nazwa) ? true : null, onchange: (e) => ustaw({ dziedziny: przelaczMcp(p.dziedziny, d.nazwa, e.target.checked) }) }),
          h("span", null, d.nazwa + " (" + d.liczba + ")"))))
          : h("p", { klasa: "przyciszone" }, "Lista dziedzin jest niedostępna (katalog programów leży na danaco-nexus). Pojedyncze programy możesz wpisać w polu poniżej.")),
      h("div", { klasa: "pole config-mcp-szerokie", klucz: "mcp|programy-lista|" + stanMcp.numer }, h("label", { for: "config-mcp-programy-lista" }, "Pojedyncze programy (po jednym w wierszu)"),
        h("textarea", { klasa: "config-mcp-tekst", id: "config-mcp-programy-lista", rows: "6", klucz: "mcp|programy-tekst|" + stanMcp.numer, spellcheck: "false", wartosc: p.programy.join("\n"),
          oninput: (e) => { stanMcp.biezace.programy = { ...stanMcp.biezace.programy, programy: listaZWierszy(e.target.value) }; zmianaMcp(); } })),
    ]);
}

function formularzMcp(dane, programy, serwerZapisu) {
  przygotujMcp(dane);
  const liczba = Object.keys(zmienioneMcp()).length;
  const aplikacji = pole("mcp_aplikacji");
  return [
    blok({ klucz: "config-mcp-serwery", tytul: "Narzędzia Danaco (MCP)", klasaTytulu: "k-tytul-karty", podtytul: "Zaznacz narzędzia, które sesja tego miejsca może wywołać. Narzędzia pozostałych serwerów z rejestru zostaną zakazane." },
      dane.serwery.length ? dane.serwery.map(serwerMcp) : h("p", { klasa: "przyciszone" }, "Rejestr serwerów narzędzi Danaco jest pusty."),
      h("div", { klasa: "pole config-mcp-szerokie", klucz: "mcp|aplikacji|" + stanMcp.numer }, h("label", { for: "config-mcp-aplikacji" }, "Serwery narzędzi hostowane przez aplikację (po jednym w wierszu)"),
        h("p", { klasa: "pole-podpowiedz" }, "Ich definicję dostarcza aplikacja; miejsce tylko dopuszcza ich narzędzia."),
        h("textarea", { klasa: "config-mcp-tekst", id: "config-mcp-aplikacji", rows: "3", klucz: "mcp|aplikacji-tekst|" + stanMcp.numer, spellcheck: "false", wartosc: aplikacji.join("\n"),
          oninput: (e) => { stanMcp.biezace.mcp_aplikacji = listaZWierszy(e.target.value); zmianaMcp(); } })),
      h("label", { klasa: "config-mcp-opcja", klucz: "mcp|tylko-z-miejsca|" + stanMcp.numer }, h("input", { type: "checkbox", checked: pole("mcp_tylko_z_miejsca") === true ? true : null,
        onchange: (e) => { stanMcp.biezace.mcp_tylko_z_miejsca = e.target.checked; zmianaMcp(); } }), h("span", null, "Tylko serwery narzędzi z miejsca (bez serwerów dodanych przez użytkownika albo aplikację)"))),
    blokProgramow(programy),
    blok({ klucz: "config-mcp-dzialania", tytul: "Podgląd i zapis", klasaTytulu: "k-tytul-karty" },
      h("div", { klasa: "config-mcp-przyciski", klucz: "mcp|przyciski|" + stanMcp.numer },
        h("p", { klasa: "config-mcp-zmiany", "aria-live": "polite" }, liczba ? "Zmienione ustawienia: " + liczba + "." : "Nic nie zmieniono."),
        h("button", { type: "button", klasa: "przycisk okno-przycisk", disabled: liczba && !stanMcp.trwa ? null : true, opis: "Sprawdza zmianę i składa miejsce na próbę, niczego nie zapisując.", onclick: () => przygotujPodgladMcp(dane) },
          stanMcp.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
        h("button", { type: "button", klasa: "przycisk okno-przycisk przycisk-obrys", disabled: liczba ? null : true, opis: "Przywraca wartości z odczytu i odrzuca wybrane zmiany.",
          onclick: () => { stanMcp.biezace = kopiaMcp(stanMcp.poczatek); stanMcp.numer += 1; zmianaMcp(); } }, "Odrzuć zmiany")),
      blokPodgladuZasobu(stanMcp, { serwerZapisu, klucz: "mcp", tytul: "Podgląd zmiany narzędzi", poSukcesie: () => { stanMcp.id = null; } })),
  ];
}

export function trescMcp(raport) {
  const serwerZapisu = raport.serwer_zapisu;
  const miejsca = miejscaRejestru(raport.miejsca);
  const wybor = h("div", { klasa: "pole", klucz: "mcp|wybor" }, h("label", { for: "config-mcp-miejsce" }, "Miejsce"),
    h("select", { id: "config-mcp-miejsce", klucz: "mcp|miejsce", onchange: (e) => { stanMcp.miejsce = e.target.value; odswiezWidok(); } },
      h("option", { value: "", selected: !stanMcp.miejsce ? true : null }, "(wybierz miejsce)"),
      miejsca.map((m) => h("option", { value: m.id, selected: m.id === stanMcp.miejsce ? true : null, klucz: "mcp|m|" + m.id }, m.funkcja + " (" + m.id + ")"))));
  if (!stanMcp.miejsce) return [wybor, komunikat("info", "Wybierz miejsce, któremu chcesz przydzielić narzędzia Danaco i programy (" + ilosc(miejsca.length, "miejsce", "miejsca", "miejsc") + " do wyboru).", null)];
  const sciezka = "/api/danaco-config/mcp?id=" + encodeURIComponent(stanMcp.miejsce);
  const wpis = wpisZasobu(sciezka);
  const wpisProgramow = wpisZasobu("/api/danaco-config/programy");
  pobierzZasob(sciezka, false);
  pobierzZasob("/api/danaco-config/programy", false);
  if (!wpis.dane) return [wybor, wpis.blad ? bladPobierania(wpis.blad, () => pobierzZasob(sciezka, true), "mcp|blad") : ladowanie("Wczytuję narzędzia Danaco i przydział miejsca…", "mcp|ladowanie")];
  return [wybor, ...formularzMcp(wpis.dane, wpisProgramow.dane, serwerZapisu)];
}
