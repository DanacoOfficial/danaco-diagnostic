// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { h } from "../../common/dom-tree.js";
import { ilosc, tablica } from "../../common/formatting.js";
import { miejscaRejestru } from "../../common/config-model.js";
import { pobierzZasob, podgladZasobu, wpisZasobu } from "../../common/config-resources-data.js";
import { odswiezWidok } from "../../common/view-rendering.js";
import { blok } from "../block/block.js";
import { stanOdczytu } from "../confirm-adapter/confirm-adapter.js";
import { blokPodgladuZasobu } from "../config-resource-preview/config-resource-preview.js";
import { komunikat } from "../message/message.js";
import { plakietka } from "../badge/badge.js";
import { rozwijanyBlok } from "../expandable-block/expandable-block.js";
import { layerBlocksContent, selectLayerPlace } from "../config-layer-blocks/config-layer-blocks.js";

/* ---------- Okno „Instrukcja”: treść podstawy, dopisek właściciela i bloki miejsca oraz edycja bloków wspólnych ---------- */
const ETYKIETY_SPOSOBU = { zastap: "zastępuje standardową instrukcję Code CLI", dopisz: "jest dopisywana do standardowej instrukcji" };
const ETYKIETY_DROGI = { flaga: "przez flagę uruchomienia", hook: "przez hook sesji" };
const ETYKIETY_TYPU = {
  zwykly: "Zwykły plik: zapis wprost.", dowiazanie: "Dowiązanie do pliku zasad serwera: zapisuje się plik docelowy, a dowiązanie zostaje.",
  generowany: "Kopia odtwarzana ze źródeł: zapisuje się źródła, a kopia powstaje z nich automatycznie.", "tylko-odczyt": "Dowiązanie do pliku, którego panel nie zmienia.",
};

function pustyEdytor() {
  return { id: null, baza: null, numer: 0, poczatek: null, biezace: null, autor: "danaco_official", podglad: null, trwa: false, blad: null, wygasaO: 0 };
}

const stanInstrukcji = { zakladka: "miejsce", miejsce: "", blok: "", dodawany: "", e: pustyEdytor(), b: pustyEdytor() };

function zmianaInstrukcji(e) {
  e.podglad = null;
  e.blad = null;
  odswiezWidok();
}

function przygotujInstrukcje(e, id, baza, poczatek) {
  if (e.id === id && e.baza === baza) return;
  Object.assign(e, { id, baza, numer: e.numer + 1, poczatek, biezace: JSON.parse(JSON.stringify(poczatek)), autor: "danaco_official", podglad: null, trwa: false, blad: null });
}

function zmienioneInstrukcji(e) {
  const wynik = {};
  for (const pole of Object.keys(e.poczatek)) {
    if (JSON.stringify(e.biezace[pole]) !== JSON.stringify(e.poczatek[pole])) wynik[pole] = e.biezace[pole];
  }
  return wynik;
}

async function podglad(e, cialo) {
  Object.assign(e, { trwa: true, blad: null, podglad: null });
  odswiezWidok();
  const odp = await podgladZasobu({ ...cialo, autor: e.autor });
  e.trwa = false;
  if (odp.ok) {
    e.podglad = odp.dane;
    e.wygasaO = Date.now() + (odp.dane.wygasa_s || 1800) * 1000;
  } else {
    e.blad = odp;
  }
  odswiezWidok();
}

function poleTekstoweInstrukcji(e, pole, etykieta, opis, wiersze, id) {
  const tekst = e.biezace[pole] || "";
  return h("div", { klasa: "field config-system-prompt-szerokie", klucz: "instrukcja|pole|" + e.numer + "|" + pole },
    h("label", { for: id }, etykieta, h("span", { klasa: "przyciszone config-system-prompt-licznik" }, " " + tekst.length + " znaków")),
    opis ? h("p", { klasa: "field-podpowiedz", id: id + "-opis" }, opis) : null,
    h("textarea", { klasa: "config-system-prompt-tekst", id, rows: String(wiersze), klucz: "instrukcja|" + e.numer + "|" + pole, "aria-describedby": opis ? id + "-opis" : null, spellcheck: "true",
      wartosc: tekst, oninput: (ev) => { e.biezace[pole] = ev.target.value; zmianaInstrukcji(e); } }));
}

function wyborAutoraInstrukcji(e, nazwa) {
  const opcje = [["danaco_official", "Przygotowałem tę zmianę sam"], ["agent", "Zmianę przygotował agent, ja ją zatwierdzam"]];
  return h("fieldset", { klasa: "config-system-prompt-zestaw", klucz: "instrukcja|autor|" + nazwa }, h("legend", null, "Kto przygotował zmianę"),
    opcje.map(([wartosc, tekst]) => h("label", { klasa: "config-system-prompt-opcja", klucz: "instrukcja|autor|" + nazwa + "|" + wartosc },
      h("input", { type: "radio", name: "config-instrukcja-autor-" + nazwa, value: wartosc, checked: e.autor === wartosc ? true : null, onchange: () => { e.autor = wartosc; zmianaInstrukcji(e); } }), h("span", null, tekst))));
}

function przyciskiPodgladu(e, cialo, opis) {
  const liczba = Object.keys(zmienioneInstrukcji(e)).length;
  return h("div", { klasa: "config-system-prompt-przyciski", klucz: "instrukcja|przyciski|" + e.numer },
    h("p", { klasa: "config-system-prompt-zmiany", "aria-live": "polite" }, liczba ? "Zmienione pola: " + liczba + "." : "Nic nie zmieniono."),
    h("button", { type: "button", klasa: "button window-przycisk", disabled: liczba && !e.trwa ? null : true, opis, onclick: () => podglad(e, cialo()) }, e.trwa ? "Przygotowuję podgląd…" : "Podgląd zmian"),
    h("button", { type: "button", klasa: "button window-przycisk button-obrys", disabled: liczba ? null : true, opis: "Przywraca wartości z odczytu i odrzuca wpisane zmiany.",
      onclick: () => { e.biezace = JSON.parse(JSON.stringify(e.poczatek)); zmianaInstrukcji(e); } }, "Odrzuć zmiany"));
}

/* ---------- Instrukcja miejsca ---------- */
function opcjeBlokow(dane) {
  const wskazania = new Map(tablica(dane.bloki_dostepne).map((b) => [b.sciezka, b.nazwa + " (używa " + ilosc(tablica(b.miejsca).length, "miejsce", "miejsca", "miejsc") + ")"]));
  for (const b of stanInstrukcji.e.poczatek.bloki) if (!wskazania.has(b)) wskazania.set(b, b.split("/").pop() + (b.includes("<serwer>") ? " (wspólny dla obu serwerów)" : " (spoza listy bloków)"));
  return [...wskazania.entries()];
}

function przelaczBlok(sciezka, zaznaczony) {
  const lista = stanInstrukcji.e.biezace.bloki.filter((b) => b !== sciezka);
  stanInstrukcji.e.biezace.bloki = zaznaczony ? lista.concat(sciezka) : lista;
  zmianaInstrukcji(stanInstrukcji.e);
}

/* ---------- Instrukcja konta: jedna uporządkowana lista plików `source` + treść własnego pliku (bez podziału na podstawę i bloki) ---------- */
const MAKS_ZRODEL = 20;

function przesunZrodlo(indeks, krok) {
  const e = stanInstrukcji.e;
  const lista = e.biezace.zrodlo.slice();
  const cel = indeks + krok;
  if (cel < 0 || cel >= lista.length) return;
  [lista[indeks], lista[cel]] = [lista[cel], lista[indeks]];
  e.biezace.zrodlo = lista;
  zmianaInstrukcji(e);
}

function usunZrodlo(indeks) {
  const e = stanInstrukcji.e;
  e.biezace.zrodlo = e.biezace.zrodlo.filter((_, i) => i !== indeks);
  zmianaInstrukcji(e);
}

function dodajZrodlo() {
  const e = stanInstrukcji.e;
  const sciezka = stanInstrukcji.dodawany;
  if (!sciezka || e.biezace.zrodlo.includes(sciezka) || e.biezace.zrodlo.length >= MAKS_ZRODEL) return;
  e.biezace.zrodlo = e.biezace.zrodlo.concat(sciezka);
  stanInstrukcji.dodawany = "";
  zmianaInstrukcji(e);
}

function wierszZrodla(dane, sciezka, indeks, ostatni) {
  const e = stanInstrukcji.e;
  const wpis = tablica(dane.pliki).find((p) => p.sciezka === sciezka);
  const przycisk = (tekst, opis, wlaczony, akcja, klucz) => h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: "instrukcja|zrodlo|" + klucz + "|" + sciezka,
    disabled: wlaczony ? null : true, "aria-label": opis + ": " + sciezka, opis, onclick: akcja }, tekst);
  return h("li", { klasa: "config-system-prompt-opcja", klucz: "instrukcja|zrodlo|" + e.numer + "|" + sciezka },
    h("span", { klasa: "config-system-prompt-numer" }, String(indeks + 1) + "."),
    h("span", { opis: sciezka }, sciezka.split("/").slice(1).join("/"),
      sciezka === dane.wlasny_plik ? h("span", { klasa: "przyciszone" }, " (własny plik konta)") : null,
      wpis && !wpis.istnieje ? h("span", { klasa: "przyciszone" }, " (brak pliku)") : null,
      wpis && wpis.dowiazanie ? h("span", { klasa: "przyciszone" }, " (dowiązanie)") : null),
    przycisk("W górę", "Przesuwa wpis wyżej", indeks > 0, () => przesunZrodlo(indeks, -1), "gora"),
    przycisk("W dół", "Przesuwa wpis niżej", !ostatni, () => przesunZrodlo(indeks, 1), "dol"),
    przycisk("Usuń", "Usuwa wpis z listy (plik zostaje na dysku)", true, () => usunZrodlo(indeks), "usun"));
}

function listaZrodel(dane) {
  const e = stanInstrukcji.e;
  const lista = e.biezace.zrodlo;
  const dostepne = tablica(dane.pliki_dostepne).filter((p) => !lista.includes(p));
  return h("fieldset", { klasa: "config-system-prompt-zestaw", klucz: "instrukcja|zrodlo|" + e.numer }, h("legend", null, "Lista source (kolejność ma znaczenie)"),
    h("p", { klasa: "field-podpowiedz" }, "Pliki Markdown z katalogu instrukcji, sklejane po kolei po warstwie obowiązkowej. Lista może być pusta."),
    lista.length ? h("ol", { klasa: "config-system-prompt-opcje" }, lista.map((s, i) => wierszZrodla(dane, s, i, i === lista.length - 1))) : h("p", { klasa: "przyciszone" }, "Lista jest pusta."),
    h("div", { klasa: "config-system-prompt-siatka", klucz: "instrukcja|dodaj|" + e.numer },
      h("div", { klasa: "field" }, h("label", { for: "config-instrukcja-dodaj" }, "Dodaj plik do listy"),
        h("select", { id: "config-instrukcja-dodaj", klucz: "instrukcja|d|" + e.numer, onchange: (ev) => { stanInstrukcji.dodawany = ev.target.value; odswiezWidok(); } },
          h("option", { value: "", selected: !stanInstrukcji.dodawany ? true : null }, "(wybierz plik)"),
          dostepne.map((p) => h("option", { value: p, selected: p === stanInstrukcji.dodawany ? true : null, klucz: "instrukcja|do|" + p }, p.split("/").slice(1).join("/"))))),
      h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: "instrukcja|dodaj-przycisk",
        disabled: stanInstrukcji.dodawany && lista.length < MAKS_ZRODEL ? null : true, opis: "Dopisuje wybrany plik na koniec listy.", onclick: dodajZrodlo }, "Dodaj na koniec")));
}

function formularzKonta(dane, serwerZapisu) {
  przygotujInstrukcje(stanInstrukcji.e, dane.id, dane.baza, { tresc: dane.wlasny_tresc || "", zrodlo: tablica(dane.zrodlo).slice() });
  const e = stanInstrukcji.e;
  const zlozona = dane.zlozona ? rozwijanyBlok("config-instrukcja-zlozona|" + dane.id, "Instrukcja złożona obecnie (cała)", h("pre", { klasa: "config-system-prompt-plik", tabindex: "0", "aria-label": "Instrukcja złożona obecnie" }, dane.zlozona), false) : null;
  if (dane.tylko_odczyt) {
    return [komunikat("info", "Instrukcja pochodzi z warstwy 5-blokowej; edytuj w edytorze bloków warstwy.", null),
      h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: "instrukcja|do-warstwy", opis: "Otwiera kartę „Bloki warstwy konta” z tym kontem.",
        onclick: () => { selectLayerPlace(dane.id); stanInstrukcji.zakladka = "warstwa"; odswiezWidok(); } }, "Otwórz bloki warstwy"), zlozona];
  }
  const cialo = () => ({ rodzaj: "instrukcja", miejsce: dane.id, baza: dane.baza, ...zmienioneInstrukcji(e) });
  return [
    blok({ klucz: "config-instrukcja-wlasny", tytul: "Własny plik instrukcji konta", klasaTytulu: "k-tytul-karty",
      podtytul: "Treść pliku " + dane.wlasny_plik + (dane.wlasny_w_zrodle ? "." : ". Plik powstanie przy pierwszej zmianie treści i zostanie dopisany na początek listy source.") },
      poleTekstoweInstrukcji(e, "tresc", "Treść instrukcji konta", null, 14, "config-instrukcja-podstawa"),
      dane.szablon_podstawy ? h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: "instrukcja|wstaw",
        opis: "Wstawia do okna tekst wspólnej podstawy sesji. Niczego nie zapisuje, dopóki nie zatwierdzisz zmiany.",
        onclick: () => { e.biezace.tresc = dane.szablon_podstawy; zmianaInstrukcji(e); } }, "Wstaw podstawę sesji") : null),
    blok({ klucz: "config-instrukcja-zrodla", tytul: "Pliki instrukcji konta (source)", klasaTytulu: "k-tytul-karty" }, listaZrodel(dane)),
    blok({ klucz: "config-instrukcja-dzialania", tytul: "Podgląd i zapis", klasaTytulu: "k-tytul-karty" }, wyborAutoraInstrukcji(e, "miejsce"),
      przyciskiPodgladu(e, cialo, "Sprawdza zmianę i składa konto na próbę, niczego nie zapisując."),
      blokPodgladuZasobu(e, { serwerZapisu, klucz: "instrukcja", tytul: "Podgląd zmiany instrukcji", poSukcesie: () => { e.id = null; } })),
    zlozona,
  ];
}

function formularzMiejsca(dane, serwerZapisu) {
  if (dane.uklad === "konto") return formularzKonta(dane, serwerZapisu);
  przygotujInstrukcje(stanInstrukcji.e, dane.id, dane.baza, { podstawa_tresc: dane.podstawa_tresc || "", dopisek: dane.dopisek || "", sposob: dane.sposob || null, przez: dane.przez || null,
    dla_podagentow: dane.dla_podagentow === undefined ? null : dane.dla_podagentow, bloki: dane.bloki_wskazane || tablica(dane.bloki).map((b) => b.wskazanie).filter((w, i, t) => t.indexOf(w) === i) });
  const e = stanInstrukcji.e;
  const cialo = () => ({ rodzaj: "instrukcja", miejsce: dane.id, baza: dane.baza, ...Object.fromEntries(Object.entries(zmienioneInstrukcji(e)).map(([k, w]) => [k === "podstawa_tresc" ? "podstawa_tresc" : k, w])) });
  const sposob = e.biezace.sposob;
  return [
    dane.wspolna_podstawa ? komunikat("info", "Podstawa tego miejsca to plik wspólny (" + dane.podstawa + "). Zapis utworzy własny plik podstawy tego miejsca, a wspólny zostanie bez zmian.", null) : null,
    blok({ klucz: "config-instrukcja-tresc", tytul: "Treść instrukcji miejsca", klasaTytulu: "k-tytul-karty", podtytul: "Tekst, który wpisujesz, trafia na początek instrukcji tego miejsca. Pozostałe części (bloki wspólne i dopisek) doklejają się po nim." },
      poleTekstoweInstrukcji(e, "podstawa_tresc", "Podstawa instrukcji", "Plik: " + dane.podstawa_zapis + ".", 14, "config-instrukcja-podstawa"),
      dane.szablon_podstawy ? h("button", { type: "button", klasa: "button window-przycisk button-obrys button-maly", klucz: "instrukcja|wstaw",
        opis: "Wstawia do okna tekst wspólnej podstawy sesji właściciela. Niczego nie zapisuje, dopóki nie zatwierdzisz zmiany.",
        onclick: () => { e.biezace.podstawa_tresc = dane.szablon_podstawy; zmianaInstrukcji(e); } }, "Wstaw podstawę sesji właściciela") : null,
      poleTekstoweInstrukcji(e, "dopisek", "Dopisek właściciela", "Krótka uwaga doklejana na końcu instrukcji tego miejsca.", 5, "config-instrukcja-dopisek")),
    blok({ klucz: "config-instrukcja-ustawienia", tytul: "Jak instrukcja trafia do sesji", klasaTytulu: "k-tytul-karty" },
      h("div", { klasa: "config-system-prompt-siatka" },
        h("div", { klasa: "field", klucz: "instrukcja|sposob|" + e.numer }, h("label", { for: "config-instrukcja-sposob" }, "Sposób podania"),
          h("select", { id: "config-instrukcja-sposob", klucz: "instrukcja|s|" + e.numer, onchange: (ev) => { e.biezace.sposob = ev.target.value || null; zmianaInstrukcji(e); } },
            h("option", { value: "", selected: !sposob ? true : null }, "(domyślny)"),
            tablica(dane.sposoby).map((s) => h("option", { value: s, selected: s === sposob ? true : null, klucz: "instrukcja|so|" + s }, s + ": " + ETYKIETY_SPOSOBU[s])))),
        h("div", { klasa: "field", klucz: "instrukcja|przez|" + e.numer }, h("label", { for: "config-instrukcja-przez" }, "Droga podania"),
          h("select", { id: "config-instrukcja-przez", klucz: "instrukcja|p|" + e.numer, onchange: (ev) => { e.biezace.przez = ev.target.value || null; zmianaInstrukcji(e); } },
            h("option", { value: "", selected: !e.biezace.przez ? true : null }, "(domyślna)"),
            tablica(dane.drogi).map((s) => h("option", { value: s, selected: s === e.biezace.przez ? true : null, klucz: "instrukcja|dr|" + s }, s + ": " + ETYKIETY_DROGI[s])))),
        h("label", { klasa: "config-system-prompt-opcja", klucz: "instrukcja|podagenci|" + e.numer },
          h("input", { type: "checkbox", checked: e.biezace.dla_podagentow === true ? true : null, onchange: (ev) => { e.biezace.dla_podagentow = ev.target.checked; zmianaInstrukcji(e); } }),
          h("span", null, "Instrukcja (bloki i dopisek) obowiązuje także podagentów"))),
      h("fieldset", { klasa: "config-system-prompt-zestaw", klucz: "instrukcja|bloki|" + e.numer }, h("legend", null, "Bloki wspólne tego miejsca"),
        h("div", { klasa: "config-system-prompt-opcje" }, opcjeBlokow(dane).map(([sciezka, tekst]) => h("label", { klasa: "config-system-prompt-opcja", klucz: "instrukcja|blok|" + sciezka, opis: sciezka },
          h("input", { type: "checkbox", checked: e.biezace.bloki.includes(sciezka) ? true : null, onchange: (ev) => przelaczBlok(sciezka, ev.target.checked) }), h("span", null, tekst)))))),
    blok({ klucz: "config-instrukcja-dzialania", tytul: "Podgląd i zapis", klasaTytulu: "k-tytul-karty" }, wyborAutoraInstrukcji(e, "miejsce"),
      przyciskiPodgladu(e, cialo, "Sprawdza zmianę i składa miejsce na próbę, niczego nie zapisując."),
      blokPodgladuZasobu(e, { serwerZapisu, klucz: "instrukcja", tytul: "Podgląd zmiany instrukcji", poSukcesie: () => { e.id = null; } })),
    dane.zlozona ? rozwijanyBlok("config-instrukcja-zlozona|" + dane.id, "Instrukcja złożona obecnie (cała)", h("pre", { klasa: "config-system-prompt-plik", tabindex: "0", "aria-label": "Instrukcja złożona obecnie" }, dane.zlozona), false) : null,
  ];
}

function wyborMiejsca(raport) {
  const miejsca = miejscaRejestru(raport.miejsca);
  return h("div", { klasa: "field", klucz: "instrukcja|wybor-miejsca" }, h("label", { for: "config-instrukcja-miejsce" }, "Miejsce"),
    h("select", { id: "config-instrukcja-miejsce", klucz: "instrukcja|miejsce", onchange: (ev) => { stanInstrukcji.miejsce = ev.target.value; odswiezWidok(); } },
      h("option", { value: "", selected: !stanInstrukcji.miejsce ? true : null }, "(wybierz miejsce)"),
      miejsca.map((m) => h("option", { value: m.id, selected: m.id === stanInstrukcji.miejsce ? true : null, klucz: "instrukcja|m|" + m.id }, m.funkcja + " (" + m.id + ")"))));
}

function widokMiejsca(raport, serwerZapisu) {
  const wybor = wyborMiejsca(raport);
  if (!stanInstrukcji.miejsce) return [wybor, komunikat("info", "Wybierz miejsce, którego instrukcję chcesz zobaczyć albo zmienić.", null)];
  const sciezka = "/api/danaco-config/instrukcja?id=" + encodeURIComponent(stanInstrukcji.miejsce);
  const wpis = wpisZasobu(sciezka);
  pobierzZasob(sciezka, false);
  if (!wpis.dane) return [wybor, stanOdczytu(wpis, () => pobierzZasob(sciezka, true), "instrukcję miejsca", "instrukcja")];
  return [wybor, ...formularzMiejsca(wpis.dane, serwerZapisu)];
}

/* ---------- Bloki wspólne ---------- */
function formularzBloku(dane, serwerZapisu) {
  const zrodla = dane.typ === "generowany" ? dane.zrodla : null;
  przygotujInstrukcje(stanInstrukcji.b, dane.nazwa, dane.baza, zrodla ? { zrodla_instrukcja: zrodla.instrukcja.tresc || "", zrodla_zasady: zrodla.zasady.tresc || "" } : { tresc: dane.tresc || "" });
  const e = stanInstrukcji.b;
  const cialo = () => {
    const z = zmienioneInstrukcji(e);
    return zrodla ? { rodzaj: "blok", nazwa: dane.nazwa, baza: dane.baza, zrodla: { ...("zrodla_instrukcja" in z ? { instrukcja: z.zrodla_instrukcja } : {}), ...("zrodla_zasady" in z ? { zasady: z.zrodla_zasady } : {}) } }
      : { rodzaj: "blok", nazwa: dane.nazwa, baza: dane.baza, tresc: e.biezace.tresc };
  };
  return [
    komunikat(dane.typ === "tylko-odczyt" ? "uwaga" : "info", ETYKIETY_TYPU[dane.typ] || "", null),
    h("p", { klasa: "przyciszone", klucz: "instrukcja|blok-miejsca" }, "Blok czyta " + ilosc(tablica(dane.miejsca).length, "miejsce", "miejsca", "miejsc") + (tablica(dane.miejsca).length ? ": " + dane.miejsca.join(", ") : "") + "."),
    dane.typ === "tylko-odczyt" ? h("pre", { klasa: "config-system-prompt-plik", tabindex: "0", "aria-label": "Treść bloku" }, dane.tresc || "") : [
      zrodla ? [poleTekstoweInstrukcji(e, "zrodla_instrukcja", "Instrukcja właściciela (" + zrodla.instrukcja.sciezka + ")", null, 10, "config-instrukcja-zrodlo-instrukcja"),
        poleTekstoweInstrukcji(e, "zrodla_zasady", "Zasady serwera z sekcjami (" + zrodla.zasady.sciezka + ")", "Sekcje oznaczone komentarzem „zakres” trafiają do kopii bloku.", 14, "config-instrukcja-zrodlo-zasady")]
        : poleTekstoweInstrukcji(e, "tresc", "Treść bloku" + (dane.cel ? " (zapis w pliku " + dane.cel + ")" : ""), null, 16, "config-instrukcja-tresc-bloku"),
      wyborAutoraInstrukcji(e, "blok"), przyciskiPodgladu(e, cialo, "Sprawdza zmianę i składa wszystkie miejsca, które czytają blok, niczego nie zapisując."),
      blokPodgladuZasobu(e, { serwerZapisu, klucz: "blok", tytul: "Podgląd zmiany bloku", poSukcesie: () => { e.id = null; } }),
    ],
  ];
}

function widokBlokow(serwerZapisu) {
  const lista = wpisZasobu("/api/danaco-config/bloki");
  pobierzZasob("/api/danaco-config/bloki", false);
  if (!lista.dane) return [stanOdczytu(lista, () => pobierzZasob("/api/danaco-config/bloki", true), "bloki wspólne", "instrukcja-bloki")];
  const wybor = h("div", { klasa: "field", klucz: "instrukcja|wybor-bloku" }, h("label", { for: "config-instrukcja-wybor-bloku" }, "Blok wspólny"),
    h("select", { id: "config-instrukcja-wybor-bloku", klucz: "instrukcja|wb", onchange: (ev) => { stanInstrukcji.blok = ev.target.value; odswiezWidok(); } },
      h("option", { value: "", selected: !stanInstrukcji.blok ? true : null }, "(wybierz blok)"),
      lista.dane.bloki.map((b) => h("option", { value: b.nazwa, selected: b.nazwa === stanInstrukcji.blok ? true : null, klucz: "instrukcja|b|" + b.nazwa }, b.nazwa + " — " + ilosc(b.miejsca.length, "miejsce", "miejsca", "miejsc")))));
  if (!stanInstrukcji.blok) return [wybor, komunikat("info", "Blok wspólny to tekst doklejany do instrukcji wielu miejsc naraz. Zmiana dotyczy wszystkich miejsc, które go czytają.", null)];
  const sciezka = "/api/danaco-config/blok?nazwa=" + encodeURIComponent(stanInstrukcji.blok);
  const wpis = wpisZasobu(sciezka);
  pobierzZasob(sciezka, false);
  if (!wpis.dane) return [wybor, stanOdczytu(wpis, () => pobierzZasob(sciezka, true), "blok", "instrukcja-blok")];
  return [wybor, ...formularzBloku(wpis.dane, serwerZapisu)];
}

export function trescInstrukcji(raport) {
  const serwerZapisu = raport.serwer_zapisu;
  const karty = [["miejsce", "Instrukcja miejsca"], ["bloki", "Bloki wspólne"], ["warstwa", "Bloki warstwy konta"]];
  return [
    h("div", { klasa: "config-system-prompt-karty", klucz: "instrukcja|karty", rola: "group", "aria-label": "Rodzaj instrukcji" }, karty.map(([id, tekst]) => h("button", {
      type: "button", klasa: ["button window-przycisk button-maly", stanInstrukcji.zakladka === id ? null : "button-obrys"], klucz: "instrukcja|karta|" + id, "aria-pressed": stanInstrukcji.zakladka === id ? "true" : "false",
      onclick: () => { stanInstrukcji.zakladka = id; odswiezWidok(); } }, tekst))),
    stanInstrukcji.zakladka === "miejsce" ? widokMiejsca(raport, serwerZapisu) : (stanInstrukcji.zakladka === "warstwa" ? layerBlocksContent(raport) : widokBlokow(serwerZapisu)),
    !serwerZapisu ? plakietka("uwaga", "Brak serwera zapisu: zapis wyłączony", null) : null,
  ];
}
