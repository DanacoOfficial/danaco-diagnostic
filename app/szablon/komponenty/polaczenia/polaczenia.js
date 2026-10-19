import { h } from "../../wspolne/drzewo-dom.js";
import { dataGodzina, liczba, tablica } from "../../wspolne/formatowanie.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru } from "../../wspolne/trasy.js";
import { ladowanie } from "../../wspolne/elementy-config.js";
import { notatkaNapraw, ryzykoPlakietka } from "../../wspolne/dla-obszarow.js";
import { blok } from "../blok/blok.js";
import { tabela } from "../tabela/tabela.js";
import { plakietka } from "../plakietka/plakietka.js";
import { komunikat } from "../komunikat/komunikat.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { testujPolaczenia, wynikTestuPolaczen } from "./polaczenia-ladowanie.js";

/* ---------- Połączenia (pakiet na żądanie „obszary”): lista połączeń serwera ze stanem z testu na żywo, „Napraw wszystkie” jednym kliknięciem
   i naprawa pojedyncza. Naprawa idzie zwykłą drogą akcji „napraw-polaczenia” (przygotuj → okno skutków → wykonaj): usługa sama testuje,
   naprawia z zamkniętej listy, testuje ponownie i oddaje dziennik kroków. Klasy z przedrostkiem „polaczenia-”. ---------- */
const AKCJA_NAPRAWY_POLACZEN = "napraw-polaczenia";
const STANY_POLACZEN = { ok: ["ok", "Działa"], uwaga: ["uwaga", "Nie odpowiada"], blad: ["krytyczne", "Nie działa"] };
const ostatnieNaprawyPolaczen = new Map();

OPISY.kolumny.polaczenia = {
  polaczenie: "Pod nazwą: grupa i cel połączenia (konto i serwer, adres albo usługa i port). Co jest sprawdzane: SSH i sieć prywatna do pozostałych serwerów, tunel, komputer właściciela, usługi sieciowe tego serwera i Danaco Too.",
  stan: "Wynik ostatniego testu: działa, nie odpowiada (do decyzji, bez automatu) albo nie działa.",
  wynik: "Co zwrócił test: opis odpowiedzi albo błędu (bez haseł i tokenów).",
  czas: "Ile trwał test połączenia.",
  naprawa: "Co zrobi naprawa z zamkniętej listy; połączenia bez automatu mają radę, co sprawdzić.",
  akcja: "Napraw: test → naprawa → ponowny test, zawsze przez okno skutków.",
};

function kontekstNaprawyPolaczen(serwer, p) {
  const jedno = !!p;
  return {
    serwer, akcja: AKCJA_NAPRAWY_POLACZEN, cel: jedno ? { polaczenie: p.id } : {}, nadtytul: "Połączenia", naprawa: true,
    tytul: jedno ? "Naprawić połączenie: " + p.nazwa + "?" : "Naprawić niedziałające połączenia?", przycisk: jedno ? "Napraw" : "Napraw wszystkie",
    fakty: [["Serwer", serwer]].concat(jedno ? [["Połączenie", p.nazwa], ["Wynik testu", p.wynik]] : []),
    coSieStanie: ["Usługa testuje połączenia jeszcze raz, naprawia niedziałające naprawą z zamkniętej listy i testuje je ponownie.", "Dziennik kroków pokaże się po wykonaniu i trafi do dziennika napraw."],
    ryzyko: { poziom: jedno && p.naprawa ? p.naprawa.ryzyko : "srednie", powod: "Restart tunelu albo usługi przerywa na kilka sekund jej połączenia." },
    cofniecie: "Restartów nie trzeba cofać; przywrócone klucze i ustawienia SSH pochodzą ze wzorca dostępu.", ostrzezenia: [],
    tytulSukcesu: "Naprawa połączeń wykonana", tytulBledu: "Naprawa połączeń się nie udała",
    poSukcesie: (dane) => { ostatnieNaprawyPolaczen.set(serwer, { czas: new Date().toISOString(), komunikat: dane.komunikat, wiersze: tablica(dane.wiersze) }); testujPolaczenia(serwer, true); },
  };
}

function wierszPolaczenia(ctx, p) {
  const [poziom, tekst] = STANY_POLACZEN[p.stan] || STANY_POLACZEN.blad;
  return {
    klucz: p.id, dane: p,
    komorki: {
      polaczenie: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, p.nazwa), h("span", { klasa: "polaczenia-grupa" }, p.grupa + " · ", h("code", { klasa: "polaczenia-cel" }, p.cel))] },
      stan: { tresc: plakietka(poziom, tekst) },
      wynik: p.wynik,
      czas: Number.isFinite(p.czas_ms) ? liczba(p.czas_ms, p.czas_ms < 10 ? 1 : 0) + " ms" : null,
      naprawa: p.stan === "ok" ? "—" : (p.naprawa ? { tresc: [h("span", { opis: p.naprawa.opis }, p.naprawa.nazwa || p.naprawa.opis), " ", ryzykoPlakietka(p.naprawa.ryzyko)] } : h("span", { klasa: "polaczenia-rada" }, p.rada || "Bez automatycznej naprawy.")),
      akcja: p.stan !== "ok" && p.naprawa ? przyciskAkcji({
        klucz: "polaczenia|napraw|" + p.id, tekst: "Napraw", maly: true, wSiatce: true, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
        etykietaDostepna: "Napraw: " + p.nazwa, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : "Test → naprawa → ponowny test tego połączenia; najpierw okno skutków.",
        dziala: () => otworzOknoAkcji(kontekstNaprawyPolaczen(ctx.nazwa, p)),
      }) : null,
    },
  };
}

function dziennikNaprawyPolaczen(serwer) {
  const n = ostatnieNaprawyPolaczen.get(serwer);
  if (!n) return null;
  return blok({ klucz: "polaczenia-dziennik", tytul: "Ostatnia naprawa", klasaTytulu: "k-tytul-karty", podtytul: dataGodzina(n.czas) + " — " + (n.komunikat || "") },
    h("ol", { klasa: "polaczenia-dziennik", klucz: "polaczenia|dziennik" }, n.wiersze.map((w, i) => h("li", { klucz: "pd|" + i }, w))),
    h("p", { klasa: "polaczenia-dalej", klucz: "polaczenia|historia" }, linkStrzalka("Historia wszystkich napraw", adresObszaru(serwer, "naprawy"))));
}

export function trescPolaczenia(ctx) {
  const w = wynikTestuPolaczen(ctx.nazwa);
  if (!w.pobrano && !w.trwa) testujPolaczenia(ctx.nazwa, false);
  const lista = tablica(w.dane && w.dane.polaczenia);
  const zle = lista.filter((p) => p.stan !== "ok");
  const doNaprawy = zle.filter((p) => p.naprawa);
  const przyciski = h("div", { klasa: "polaczenia-przyciski", klucz: "polaczenia|przyciski" },
    przyciskAkcji({
      klucz: "polaczenia|testuj", tekst: w.trwa ? "Testuję…" : "Testuj ponownie", ikona: "odswiez", maly: false, wariant: "przycisk-obrys", dostepna: !w.trwa,
      powodBlokady: "Test właśnie trwa.", opis: "Sprawdza wszystkie połączenia tego serwera od nowa. Niczego nie zmienia i nie trafia do dziennika napraw.",
      dziala: () => testujPolaczenia(ctx.nazwa, true),
    }),
    przyciskAkcji({
      klucz: "polaczenia|napraw-wszystkie", tekst: "Napraw wszystkie", maly: false, wariant: null,
      dostepna: !ctx.blokada && doNaprawy.length > 0 && !w.trwa,
      powodBlokady: ctx.blokada || (w.trwa ? "Test właśnie trwa." : "Nie ma niedziałających połączeń z automatyczną naprawą."),
      opis: "Jedno kliknięcie: test → naprawa każdego niedziałającego połączenia → ponowny test, z dziennikiem kroków. Najpierw okno skutków.",
      dziala: () => otworzOknoAkcji(kontekstNaprawyPolaczen(ctx.nazwa, null)),
    }));
  const tabelaPolaczen = lista.length ? tabela({
    id: "tabela-polaczen", rejestr: "polaczenia", etykieta: "Połączenia serwera " + ctx.nazwa,
    kolumny: [{ id: "polaczenie", naglowek: "Połączenie", glowna: true }, { id: "stan", naglowek: "Stan" },
      { id: "wynik", naglowek: "Wynik", priorytet: 2 }, { id: "czas", naglowek: "Czas", priorytet: 4, liczba: true }, { id: "naprawa", naglowek: "Naprawa", priorytet: 2 },
      { id: "akcja", naglowek: "Działanie", akcja: true }],
    wiersze: lista.map((p) => wierszPolaczenia(ctx, p)), pusty: "Brak połączeń do sprawdzenia.",
  }) : (w.trwa ? ladowanie("Testuję połączenia serwera " + ctx.nazwa + "…", "polaczenia|ladowanie") : null);
  return {
    statystyki: [
      { etykieta: "Połączenia", wartosc: lista.length ? String(lista.length) : "—", opis: "Ile połączeń sprawdza test tego serwera." },
      { etykieta: "Nie działa", wartosc: lista.length ? String(zle.length) : "—" },
      { etykieta: "Do naprawy", wartosc: lista.length ? String(doNaprawy.length) : "—", opis: "Niedziałające połączenia z gotową naprawą z zamkniętej listy." },
    ],
    tresc: [notatkaNapraw(ctx),
      blok({ klucz: "polaczenia", tytul: "Połączenia", klasaTytulu: "k-tytul-karty", akcja: przyciski,
        podtytul: "Test na żywo: SSH i sieć prywatna do pozostałych serwerów, tunel, komputer właściciela, serwer SSH, DNS, GitHub, Caddy i Danaco Too (API i WebSocket)." +
          (w.dane && w.dane.sprawdzono ? " Sprawdzono: " + dataGodzina(w.dane.sprawdzono) + "." : "") },
      w.blad ? komunikat("krytyczne", "Test się nie udał: " + w.blad + (ctx.nazwa ? " Gdy serwer " + ctx.nazwa + " nie odpowiada, otwórz stronę na innym serwerze Danaco." : "")) : null,
      zle.length && !doNaprawy.length ? komunikat("uwaga", "Niedziałające połączenia nie mają automatycznej naprawy — rada jest w kolumnie Naprawa.") : null,
      tabelaPolaczen),
      dziennikNaprawyPolaczen(ctx.nazwa)],
  };
}
