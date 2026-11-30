// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
import { app } from "../../common/stale.js";
import { h } from "../../common/dom-tree.js";
import { dataGodzina, ilosc, tablica, wiekOd } from "../../common/formatting.js";
import { adresMiejscaConfig } from "../../common/routes.js";
import { opisAutora } from "../../common/config-model.js";
import { rozbierzRozniceZunifikowane } from "../../common/differences-model.js";
import { serviceConnected } from "../../common/service-connection.js";
import { zadanieJson } from "../../common/communication.js";
import { historiaConfig, pobierzDalejHistorii, pobierzHistorie } from "../../common/config-data.js";
import { kontekstCofniecia, kontekstPublikacji } from "../../common/config-actions.js";
import { zasobZWpisu, potwierdzAkcje } from "../confirm-adapter/confirm-adapter.js";
import { dataTable } from "../data-table/data-table.js";
import { filterList } from "../filter-list/filter-list.js";
import { komunikat } from "../message/message.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../repair-window/repair-window.js";
import { plakietka } from "../badge/badge.js";
import { powiadom } from "../notification/notification.js";
import { resourceView } from "../resource-state/resource-state.js";
import { widokRoznic } from "../differences/differences.js";
import { section } from "../section/section.js";
import { wylogujLokalnie } from "../login/login.js";

/* ---------- Historia zmian konfiguracji: zmiany jako data-table z filter-list, różnice w wierszu rozwijanym (?row=), „Cofnij” i „Wypchnij zmiany” przez repair potwierdzenia (confirm) ---------- */
async function odczytajRozniceZmiany(commit) {
  const r = await zadanieJson(app.adres, "/api/danaco-config/zmiana?commit=" + encodeURIComponent(commit), { limit: 20000 });
  if (r.siec && r.dane && r.dane.ok === true) return r.dane;
  const b = bladZOdpowiedzi(r);
  if (b.kod === "sesja-wygasla") wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]);
  throw new Error(b.message + (b.pomoc ? " " + b.pomoc : ""));
}

function roznicaZmiany(zmiana, dane) {
  const pliki = rozbierzRozniceZunifikowane(dane.roznice);
  if (!pliki.length) return h("p", { klasa: "przyciszone" }, "Zatwierdzenie nie ma różnic tekstowych do pokazania.");
  return h("div", { klucz: "zmiana|roznice|" + zmiana.commit },
    pliki.map((p) => h("div", { klucz: "zmiana|plik|" + zmiana.commit + "|" + p.plik },
      h("p", { klasa: "mono config-changes-plik" }, p.plik), widokRoznic({ klucz: "zmiana-" + zmiana.commit + "-" + p.plik, etykieta: "Różnice w pliku " + p.plik, wiersze: p.wiersze }))),
    dane.przyciete ? h("p", { klasa: "k-maly" }, "Różnice przycięto do 64 KB.") : null);
}

/* Cofnięcie: akcja główna tylko gdy zmianę da się cofnąć; w przeciwnym razie pozycja „Cofnij” w menu „⋯” jest nieaktywna i podaje powód (akcja główna data-table nie pokazuje powodu blokady). */
function dzialaniaCofniecia(zmiana, serwerZapisu) {
  if (zmiana.cofniete || zmiana.cofnieto_commit) return {};
  const opis = "Cofa tę zmianę i sprawdza konfigurację próbnym uruchomieniem Code CLI. Wymaga potwierdzenia w oknie.";
  if (zmiana.mozna_cofnac === true && serwerZapisu) return { main: { label: "Cofnij", icon: "szewron", attrs: { "data-akcja-zmiany": "revert" }, opis, onclick: () => potwierdzAkcje(kontekstCofniecia(serwerZapisu, zmiana)) } };
  return { more: [{ id: "revert", label: "Cofnij", disabled: true, reason: zmiana.powod_blokady || "Brak serwera zapisu konfiguracji.", opis }] };
}

/* Lista zmian (karta Historia zmian i strona miejsca): `klucz` odróżnia tabele na jednej stronie, `pusty` to tekst bez zmian. */
export function listaZmian(zmiany, serwerZapisu, pusty, klucz, krok) {
  const k = klucz || "config-zmiany";
  const lista = tablica(zmiany).map((z) => Object.assign({}, z, { id: z.commit, rodzajAutora: opisAutora(z.autor).tekst }));
  return filterList({
    key: k, items: lista, label: "Filtry zmian", step: krok || 10, emptyText: pusty || "Nie ma jeszcze zapisanych zmian konfiguracji miejsc.", text: (z) => [z.commit, z.temat, z.rodzajAutora, tablica(z.miejsca).join(" ")].join(" "),
    dimensions: [{ id: "autor", label: "Autor", value: (z) => z.rodzajAutora, options: [...new Set(lista.map((z) => z.rodzajAutora))].map((value) => ({ value, label: value })) }],
    render: (widoczne) => dataTable({
      key: k + "-tabela", label: "Zmiany konfiguracji", rows: widoczne, rowLabel: (z) => "Zmiana " + z.commit, emptyText: pusty || "Nie ma jeszcze zapisanych zmian konfiguracji miejsc.",
      columns: [
        { id: "temat", label: "Zmiana", priority: 1, main: true, value: (z) => z.temat, render: (z) => [h("span", { klasa: "mono config-changes-skrot" }, z.commit), " ", h("span", { klasa: "config-changes-temat" }, z.temat),
          tablica(z.utworzone).length ? h("p", { klasa: "k-maly", klucz: "zmiana|utworzone|" + z.commit }, "Ta zmiana utworzyła plik: " + tablica(z.utworzone).map((p) => String(p).split("/").pop()).join(", ") + ". Jej cofnięcie go usunie.") : null] },
        { id: "autor", label: "Autor", priority: 1, value: (z) => z.rodzajAutora, render: (z) => { const a = opisAutora(z.autor); return plakietka(a.poziom, a.tekst, "Kto zmienił konfigurację: " + a.tekst.toLowerCase() + "."); } },
        { id: "czas", label: "Kiedy", priority: 2, sortable: true, value: (z) => z.czas || "", render: (z) => h("span", { klasa: "przyciszone", opis: dataGodzina(z.czas) }, (wiekOd(z.czas) || "chwilę") + " temu") },
        { id: "miejsca", label: "Miejsca i pliki", priority: 3, value: (z) => tablica(z.miejsca).join(", "), render: (z) => [tablica(z.miejsca).length ? tablica(z.miejsca).map((m, i) => [i ? ", " : "", h("a", { href: adresMiejscaConfig(m), klucz: "zmiana|" + z.commit + "|m|" + m }, m)]) : "Pliki spoza miejsc", " · " + ilosc(tablica(z.pliki).length, "plik", "pliki", "plików")] },
        { id: "stan", label: "Stan", priority: 2, value: (z) => (z.cofniete ? "cofnięta" : (z.cofnieto_commit ? "cofnięcie" : "")), render: (z) => (z.cofniete ? plakietka("neutralna", "Cofnięta", "Ta zmiana została już cofnięta.") : (z.cofnieto_commit ? plakietka("neutralna", "Cofnięcie", "Ta zmiana sama cofa zmianę " + z.cofnieto_commit.slice(0, 7) + ".") : null)) },
      ],
      actions: (z) => dzialaniaCofniecia(z, serwerZapisu),
      expand: { what: "różnice zmiany", height: 160, load: (z) => odczytajRozniceZmiany(z.commit), render: (z, dane) => roznicaZmiany(z, dane) },
    }),
  });
}

export function trescHistorii(raport) {
  const hi = historiaConfig();
  const serwerZapisu = raport.serwer_zapisu;
  const zasob = zasobZWpisu(hi, () => pobierzHistorie(null, true));
  zasob.data = hi.zmiany.length || hi.dane ? hi.zmiany : null;
  const tresc = resourceView(zasob, { key: "config-historia", what: "historię zmian", emptyWhat: "zmian", height: 240, render: () => [
    listaZmian(hi.zmiany, serwerZapisu, null, "config-zmiany"),
    hi.dalej ? h("div", { klasa: "config-changes-dalej", klucz: "config-historia|dalej" },
      h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "history-more", "aria-disabled": hi.trwaDalej ? "true" : null, opis: "Wczytuje starsze zmiany konfiguracji.", onclick: () => pobierzDalejHistorii() }, hi.trwaDalej ? "Wczytuję…" : "Pokaż starsze zmiany")) : null,
    hi.blad && hi.zmiany.length ? komunikat("krytyczne", hi.blad, null) : null,
  ] });
  return section({ key: "config-historia", title: "Historia zmian konfiguracji", subtitle: "Zmiany konfiguracji miejsc: kto je zrobił (właściciel czy agent), kiedy i co zmieniły. Cofnięcie jest nową zmianą w historii, więc nic z niej nie znika.",
    actions: h("button", { type: "button", klasa: "button button-obrys button-maly", "data-akcja": "publish", "aria-disabled": serwerZapisu && serviceConnected() ? null : "true",
      opis: "Wypycha zatwierdzenia konfiguracji do repozytorium zdalnego, z którego drugi serwer pobiera zmiany. Wymaga potwierdzenia w oknie.",
      onclick: () => { if (serwerZapisu && serviceConnected()) potwierdzAkcje(kontekstPublikacji(serwerZapisu)); else powiadom("Brak połączenia z serwerem zapisu konfiguracji.", "info"); } }, "Wypchnij zmiany") }, tresc);
}
