import { CZAS, app } from "../../wspolne/stale.js";
import {
  dataGodzina,
  godzina,
  ilosc,
  liczba,
  liczbaLub,
  mnoga,
  ms,
  odniesienie,
  pobierz,
  procent,
  tablica,
  tekstLub,
  wiek,
  wiekOd,
  zKropka,
} from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import { adresCelu, adresPulpitu, adresStron } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { tabelaStopniowa, ustawListe } from "../lista-stopniowa/lista-stopniowa.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { stanSerwera } from "../../wspolne/dla-obszarow.js";
import { ladnyMaks, wykres } from "../wykres/wykres.js";
import { witrynyLinkiPrzejsciaCelu, witrynyLinkiPrzyciskTeraz, witrynyLinkiWynikTeraz } from "../witryny/witryny.js";
import { kolejnoscSerwerow, wylaczony } from "../../wspolne/serwery.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW } from "../okno-naprawy/okno-naprawy.js";
import { wylogujLokalnie } from "../logowanie/logowanie.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";

/* ---------- Strony i usługi firmy (sprawdzane z zewnątrz przez serwery Danaco) ---------- */
const GRUPY_STRON = [
  { id: "witryny", tytul: "Witryny" },
  { id: "uslugi", tytul: "Usługi dla klientów" },
  { id: "poczta", tytul: "Poczta" },
  { id: "testowe", tytul: "Testowe i zaparkowane", zwinieta: true },
];

const RODZAJE_CELU = { witryna: "Strona", usluga: "Usługa", testowa: "Strona testowa", zaparkowana: "Domena zaparkowana", poczta: "Poczta", domena: "Domena bez witryny" };

const NIEAKTUALNE_PO_CYKLACH = 5;

function rodzajCelu(c) {
  return RODZAJE_CELU[c.rodzaj] || "Pozycja";
}

export const WAGA_STANU_STRONY = { blad: 0, uwaga: 1, nieznany: 2, ok: 3 };

const KLUCZ_TESTOWYCH = "strony-testowe";

function sekcjeStron() {
  const wynik = [];
  for (const nazwa of kolejnoscSerwerow()) {
    const wpis = pobierz(app.stan, "serwery", nazwa);
    if (!wpis || wylaczony(wpis)) continue;
    const st = stanSerwera(wpis);
    const sekcja = st && st.strony;
    if (!sekcja || typeof sekcja !== "object" || sekcja.dostepne === false) continue;
    const zmierzono = ms(sekcja.zmierzono);
    const cykl = liczbaLub(sekcja.co_ile_s, 120) * 1000;
    wynik.push({ serwer: nazwa, sekcja, nieaktualna: wpis.osiagalny === false || zmierzono === null || odniesienie() - zmierzono > NIEAKTUALNE_PO_CYKLACH * cykl });
  }
  return wynik;
}

/* Cele ze wszystkich sekcji; wynik „z zewnątrz” (sprawdzenie przez inny serwer Danaco) jest główny, a gdy go nie ma albo jest nieświeży — własne. */
export function celeStron() {
  const mapa = new Map();
  for (const { serwer, sekcja, nieaktualna } of sekcjeStron()) {
    for (const c of tablica(sekcja.cele)) {
      if (!c || typeof c !== "object" || typeof c.id !== "string") continue;
      const wpis = mapa.get(c.id) || { id: c.id, cel: c, wyniki: [] };
      if (c.serwer === serwer) wpis.cel = c;
      mapa.set(c.id, wpis);
    }
    for (const w of tablica(sekcja.wyniki)) {
      const wpis = w && typeof w === "object" ? mapa.get(w.id) : null;
      if (wpis) wpis.wyniki.push(Object.assign({}, w, { sprawdzajacy: serwer, nieaktualny: nieaktualna }));
    }
  }
  for (const e of mapa.values()) {
    const swieze = e.wyniki.filter((w) => !w.nieaktualny);
    e.zewnatrz = swieze.find((w) => w.droga === "zewnatrz") || null;
    e.lokalnie = swieze.find((w) => w.droga === "lokalnie") || null;
    e.glowny = e.zewnatrz || e.lokalnie || e.wyniki[0] || null;
    e.nieaktualny = e.glowny ? e.glowny.nieaktualny === true : false;
    e.stan = e.glowny && WAGA_STANU_STRONY[e.glowny.stan] !== undefined ? e.glowny.stan : "nieznany";
    e.krytyczny = e.stan === "blad" && e.cel.poziom_maks !== "informacja";
  }
  return Array.from(mapa.values());
}

export function stanCeluStrony(e) {
  if (e.stan === "ok") return ["ok", "Działa"];
  if (e.stan === "uwaga") return ["uwaga", "Wymaga uwagi"];
  if (e.stan === "blad") return e.krytyczny ? ["krytyczne", "Nie działa"] : ["info", "Nie odpowiada"];
  return ["neutralna", "Brak wyniku"];
}

function podsumowanieStron(lista) {
  const dla = (grupy) => lista.filter((e) => grupy.includes(e.cel.grupa));
  const wazne = lista.filter((e) => e.cel.grupa !== "testowe");
  return {
    razem: lista.length, wazne: wazne.length,
    niedziala: lista.filter((e) => e.krytyczny),
    uwaga: wazne.filter((e) => e.stan === "uwaga" || (e.stan === "blad" && !e.krytyczny)),
    brak: wazne.filter((e) => e.stan === "nieznany"),
    testowe: dla(["testowe"]),
  };
}

function posortujCelePoWadze(lista) {
  const waga = (e) => (e.krytyczny ? 0 : (e.stan === "blad" ? 1 : WAGA_STANU_STRONY[e.stan] + 1));
  return lista.slice().sort((a, b) => waga(a) - waga(b) || String(a.cel.nazwa).localeCompare(String(b.cel.nazwa), "pl"));
}

function dostepnoscTekst(x) {
  return Number.isFinite(x) ? procent(x, x === 100 ? 0 : 2) : null;
}

export function czasOdpowiedziTekst(w) {
  return w && Number.isFinite(w.czas_ms) ? liczba(w.czas_ms, 0) + "\u00a0ms" : null;
}

export function certyfikatTekst(w) {
  if (!w || !Number.isFinite(w.certyfikat_dni)) return null;
  return w.certyfikat_dni < 0 ? "wygasł" : ilosc(w.certyfikat_dni, "dzień", "dni", "dni");
}

function zrodloWyniku(e) {
  if (!e.glowny) return null;
  if (e.glowny.droga === "zewnatrz") return "z serwera " + e.glowny.sprawdzajacy;
  return "z własnego serwera";
}

export function znacznikStron() {
  const sum = podsumowanieStron(celeStron());
  if (sum.niedziala.length) return { tekst: String(sum.niedziala.length), poziom: "krytyczne", etykieta: sum.niedziala.length + " " + mnoga(sum.niedziala.length, "strona lub usługa nie działa", "strony lub usługi nie działają", "stron lub usług nie działa") };
  if (sum.uwaga.length) return { tekst: String(sum.uwaga.length), poziom: "uwaga", etykieta: ilosc(sum.uwaga.length, "pozycja wymaga uwagi", "pozycje wymagają uwagi", "pozycji wymaga uwagi") };
  return null;
}

function werdyktStron(lista) {
  const sum = podsumowanieStron(lista);
  if (!lista.length) return { poziom: "neutralna", tekst: "Brak danych", opis: "Sprawdzanie stron nie jest włączone albo trwa pierwsze sprawdzenie.", sum };
  if (sum.niedziala.length) {
    const n = sum.niedziala.length;
    return { poziom: "krytyczne", tekst: n + " " + mnoga(n, "nie działa", "nie działają", "nie działa"), opis: sum.niedziala.slice(0, 3).map((e) => e.cel.nazwa).join(", ") + (n > 3 ? " i jeszcze " + (n - 3) : ""), sum };
  }
  if (sum.uwaga.length) {
    const n = sum.uwaga.length;
    return { poziom: "uwaga", tekst: n + " " + mnoga(n, "wymaga uwagi", "wymagają uwagi", "wymaga uwagi"), opis: sum.uwaga.slice(0, 3).map((e) => e.cel.nazwa).join(", ") + (n > 3 ? " i jeszcze " + (n - 3) : ""), sum };
  }
  return { poziom: "ok", tekst: "Wszystko działa", opis: ilosc(sum.wazne, "strona lub usługa", "strony i usługi", "stron i usług") + " bez zastrzeżeń", sum };
}

export function kafelekStron() {
  const lista = celeStron();
  const w = werdyktStron(lista);
  return h("a", {
    klasa: ["kafelek", "kafelek-stron", w.poziom === "neutralna" ? null : "kafelek-" + w.poziom], href: adresStron(), klucz: "kafelek-stron",
    etykieta: "Strony i usługi: " + w.tekst + (w.opis ? ", " + w.opis : "") + ". Otwórz listę.",
  },
    h("div", { klasa: "kafelek-gora" }, h("div", null,
      h("h2", { klasa: "k-tytul-karty kafelek-nazwa-serwera" }, ikona("serwer"), "Strony i usługi"),
      h("p", { klasa: "k-maly" }, "Sprawdzane z zewnątrz przez serwery Danaco"))),
    h("div", null, h("p", { klasa: ["kafelek-werdykt", "tekst-" + w.poziom] }, ikona(w.poziom === "neutralna" ? "neutralna" : w.poziom), w.tekst), h("p", { klasa: "k-maly" }, w.opis)),
    h("div", { klasa: "kafelek-stopka" }, h("span", { klasa: "kafelek-link-tekst" }, "Otwórz listę"), ikona("szewron-podwojny", "szewron kafelek-szewron")));
}

function wierszeGrupyStron(lista) {
  return posortujCelePoWadze(lista).map((e) => {
    const w = e.glowny;
    const [poziom, tekst] = stanCeluStrony(e);
    const dostepnosc = w && w.dostepnosc && typeof w.dostepnosc === "object" ? w.dostepnosc : {};
    const dni = w ? w.certyfikat_dni : null;
    return {
      klucz: e.id, klasa: e.krytyczny ? "tabela-blad" : (e.stan === "uwaga" ? "tabela-problem" : null),
      komorki: {
        nazwa: { tresc: [linkWiersza(tekstLub(e.cel.nazwa, e.id), adresCelu(e.id)), drugaLinia(rodzajCelu(e.cel) + " · " + tekstLub(e.cel.serwer, "—"))] },
        stan: { tresc: [plakietka(poziom, tekst), e.nieaktualny ? h("span", { klasa: "tabela-druga-linia", opis: "Wynik pochodzi sprzed kilku minut: serwer, który sprawdza, nie odpowiada." }, "nieaktualne") : null] },
        odpowiedz: czasOdpowiedziTekst(w),
        certyfikat: Number.isFinite(dni) ? { tresc: dni < 14 ? plakietka(dni < 0 ? "krytyczne" : "uwaga", certyfikatTekst(w)) : certyfikatTekst(w) } : null,
        h24: dostepnoscTekst(dostepnosc.h24), d7: dostepnoscTekst(dostepnosc.d7), d30: dostepnoscTekst(dostepnosc.d30),
        zrodlo: zrodloWyniku(e),
      },
    };
  });
}

function tabelaGrupyStron(grupa, lista) {
  return h("div", { klucz: "lista|tabela-strony-" + grupa.id, "data-lista": "tabela-strony-" + grupa.id }, tabelaStopniowa({
    id: "tabela-strony-" + grupa.id, rejestr: "strony", etykieta: grupa.tytul, start: 15, krok: 15,
    kolumny: [
      { id: "nazwa", naglowek: "Nazwa", glowna: true }, { id: "stan", naglowek: "Stan" },
      { id: "odpowiedz", naglowek: "Odpowiedź", liczba: true, priorytet: 2 }, { id: "certyfikat", naglowek: "Certyfikat", liczba: true, priorytet: 2 },
      { id: "h24", naglowek: "24 godz.", liczba: true, priorytet: 3 }, { id: "d7", naglowek: "7 dni", liczba: true, priorytet: 3 }, { id: "d30", naglowek: "30 dni", liczba: true, priorytet: 3 },
      { id: "zrodlo", naglowek: "Sprawdza", priorytet: 4 },
    ],
    wiersze: wierszeGrupyStron(lista), pusty: "Brak pozycji w tej grupie.",
  }));
}

function blokGrupyStron(grupa, lista) {
  if (!lista.length) return null;
  const sum = podsumowanieStron(lista);
  const rozwinieta = !grupa.zwinieta || app.ui.listy[KLUCZ_TESTOWYCH] === true;
  const bledy = lista.filter((e) => e.stan === "blad").length;
  const uwagi = lista.filter((e) => e.stan === "uwaga").length;
  const stan = bledy ? bledy + " " + mnoga(bledy, "nie odpowiada", "nie odpowiadają", "nie odpowiada") : (uwagi ? uwagi + " do sprawdzenia" : "wszystko w porządku");
  const przelacznik = grupa.zwinieta ? h("button", {
    type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", klucz: "strony|przelacznik|" + grupa.id, "data-wiecej": KLUCZ_TESTOWYCH,
    "aria-expanded": rozwinieta ? "true" : "false", "aria-controls": "tabela-strony-" + grupa.id,
    onclick: () => ustawListe(KLUCZ_TESTOWYCH, !rozwinieta, { klucz: KLUCZ_TESTOWYCH, przycisk: true }),
  }, rozwinieta ? "Zwiń grupę" : "Pokaż grupę") : null;
  return blok({ klucz: "strony-" + grupa.id, tytul: grupa.tytul, klasaTytulu: "k-tytul-karty", podtytul: ilosc(lista.length, "pozycja", "pozycje", "pozycji") + ", " + stan },
    przelacznik, rozwinieta ? tabelaGrupyStron(grupa, lista) : null);
}

function ostrzezeniaStron() {
  return sekcjeStron().flatMap(({ serwer, sekcja }) => tablica(sekcja.ostrzezenia).filter((t) => typeof t === "string").map((t) => ({ serwer, tekst: t })));
}

export function widokStrony() {
  const lista = celeStron();
  const w = werdyktStron(lista);
  const sum = w.sum;
  const okruszki = [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Strony i usługi" }];
  const sekcje = sekcjeStron();
  const ostatni = sekcje.map((x) => ms(x.sekcja.zmierzono)).filter((t) => t !== null).sort((a, b) => b - a)[0];
  let wstep;
  if (!lista.length) wstep = "Brak danych o stronach i usługach. Sprawdzanie jest wyłączone albo pierwsze sprawdzenie jeszcze trwa.";
  else if (w.poziom === "ok") wstep = "Wszystkie strony i usługi firmy działają bez zastrzeżeń.";
  else if (w.poziom === "krytyczne") wstep = "Nie działa: " + sum.niedziala.map((e) => e.cel.nazwa).join(", ") + ".";
  else wstep = "Działają, ale wymagają uwagi: " + sum.uwaga.map((e) => e.cel.nazwa).join(", ") + ".";
  const ostrzezenia = ostrzezeniaStron();
  return {
    tytul: "Strony i usługi", okruszki, nadtytul: "Danaco Group · Infrastruktura", h1: "Strony i usługi", wstep, znakWodny: true,
    skrot: lista.length ? kartaSkrotu([
      ["Sprawdzono", ostatni === undefined ? null : godzina(new Date(ostatni).toISOString(), true)],
      ["Pozycji", String(sum.razem)],
      ["Nie działa", String(sum.niedziala.length)],
      ["Wymaga uwagi", String(sum.uwaga.length)],
    ]) : null,
    tresc: [
      ostrzezenia.length ? h("div", { klasa: "komunikaty", klucz: "ostrzezenia-stron" }, ostrzezenia.map((o, i) => komunikat("uwaga", o.serwer + ": " + o.tekst))) : null,
      !lista.length ? pustyKomunikat("Nie ma jeszcze żadnych wyników sprawdzania.", "info") : null,
      sum.brak.length ? komunikat("info", "Nie udało się sprawdzić: " + sum.brak.map((e) => e.cel.nazwa).join(", ") + ".") : null,
      GRUPY_STRON.map((g) => blokGrupyStron(g, lista.filter((e) => e.cel.grupa === g.id))),
    ],
  };
}

function wierszPrzerwy(p, nazwaDrogi) {
  const od = ms(p.od);
  const doMs = ms(p.do);
  const trwa = doMs === null;
  const czas = od === null ? null : wiek(((trwa ? odniesienie() : doMs) - od) / 1000);
  return {
    klucz: nazwaDrogi + "|" + p.od,
    komorki: {
      od: dataGodzina(p.od), do: trwa ? { tresc: plakietka("krytyczne", "Trwa") } : dataGodzina(p.do),
      czas, powod: p.powod ? { tresc: p.powod } : null, droga: nazwaDrogi,
    },
  };
}

export function opisDrogi(w) {
  return w.droga === "zewnatrz" ? "Z zewnątrz, z serwera " + w.sprawdzajacy : "Własny serwer " + w.sprawdzajacy + " (przez adres publiczny)";
}

function opisOczekiwania(c) {
  const kody = tablica(c.kody).join(" albo ");
  if (c.typ === "poczta") return "Port " + c.port + " odpowiada i przedstawia się poprawnie" + (["smtps", "imaps", "pop3s"].includes(c.protokol) || c.protokol === "smtp" ? ", certyfikat ważny" : "");
  if (c.przekierowanie) return "Odpowiedź " + kody + ", przekierowanie na " + c.przekierowanie;
  if (c.kody && c.kody.length === 1 && c.kody[0] === 401) return "Odpowiedź 401: strona jest zamknięta hasłem";
  return "Odpowiedź " + kody;
}

export function widokCelStrony(t) {
  const e = celeStron().find((x) => x.id === t.id);
  const okruszki = [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Strony i usługi", adres: adresStron() }, { tekst: e ? e.cel.nazwa : "Nie ma takiej pozycji" }];
  if (!e) {
    return {
      tytul: "Nie ma takiej pozycji", okruszki, nadtytul: "Błąd adresu", h1: "Nie ma takiej pozycji", wstep: "Ta strona ani usługa nie jest już sprawdzana. Mogła zniknąć z konfiguracji serwera.",
      akcjePasma: [linkStrzalka("Strony i usługi", adresStron())], tresc: [],
    };
  }
  const c = e.cel;
  const w = e.glowny;
  const [poziom, tekst] = stanCeluStrony(e);
  let wstep;
  if (!w) wstep = "Nie ma jeszcze wyniku sprawdzenia.";
  else if (e.stan === "ok") wstep = "Działa" + (Number.isFinite(w.czas_ms) ? ": odpowiada w " + liczba(w.czas_ms, 0) + " ms." : ".");
  else if (e.stan === "blad") wstep = zKropka("Nie odpowiada od " + (wiekOd(w.od) || "chwili"));
  else if (e.stan === "uwaga") wstep = "Działa, ale wymaga uwagi.";
  else wstep = "Nie udało się sprawdzić.";
  if (e.nieaktualny) wstep += " Wynik jest nieaktualny: serwer, który sprawdza, nie odpowiada.";
  const dostepnosc = w && w.dostepnosc && typeof w.dostepnosc === "object" ? w.dostepnosc : {};
  const sz = szczegolyWyniku(e.id, w);
  const szereg = sz ? tablica(sz.szereg) : [];
  const cykl = liczbaLub(pobierz(sekcjeStron().find((x) => x.serwer === (w && w.sprawdzajacy)), "sekcja", "co_ile_s"), 120);
  const koniec = w ? ms(w.sprawdzono) : null;
  const czasy = szereg.map((_, i) => (koniec === null ? null : new Date(koniec - (szereg.length - 1 - i) * cykl * 1000).toISOString()));
  const wartosci = szereg.map((v) => (Number.isFinite(v) ? v : null));
  const skonczone = wartosci.filter((v) => v !== null);
  const wykresWezel = (sz ? null : brakSzczegolowStron(e.id)) || (szereg.length > 1 && koniec !== null
    ? wykres({
      klucz: "strony|" + e.id, tytul: "Czas odpowiedzi", nazwaWartosci: "czas odpowiedzi", czasy, serie: [{ nazwa: "Czas odpowiedzi", wartosci }],
      maks: ladnyMaks((skonczone.length ? Math.max(...skonczone) : 0) * 1.15, 200, 100), format: (v) => (Number.isFinite(v) ? liczba(v, 0) + " ms" : null),
      awarie: wartosci.map((v) => v === null), opisBraku: "brak odpowiedzi", okres: "w ostatnich sprawdzeniach", opis: "Czas odpowiedzi w ostatnich sprawdzeniach. Czerwona kreska to sprawdzenie bez odpowiedzi.",
    })
    : pustyKomunikat("Za mało sprawdzeń, żeby narysować wykres.", "info"));
  const wiersze = e.wyniki.slice().sort((a, b) => (a.droga === b.droga ? 0 : (a.droga === "zewnatrz" ? -1 : 1))).map((x) => {
    const d = x.dostepnosc && typeof x.dostepnosc === "object" ? x.dostepnosc : {};
    const [p, t2] = stanCeluStrony({ stan: WAGA_STANU_STRONY[x.stan] !== undefined ? x.stan : "nieznany", krytyczny: x.stan === "blad" && c.poziom_maks !== "informacja" });
    return {
      klucz: x.droga + "|" + x.sprawdzajacy,
      komorki: {
        droga: { tresc: [opisDrogi(x), x.nieaktualny ? h("span", { klasa: "tabela-druga-linia" }, "nieaktualne") : null] }, stan: { tresc: plakietka(p, t2) },
        kod: Number.isFinite(x.kod) ? String(x.kod) : null, czas: czasOdpowiedziTekst(x), sprawdzono: dataGodzina(x.sprawdzono),
        h24: dostepnoscTekst(d.h24), d7: dostepnoscTekst(d.d7), d30: dostepnoscTekst(d.d30),
      },
    };
  });
  const przerwy = e.wyniki.flatMap((x) => tablica((szczegolyWyniku(e.id, x) || {}).przerwy).map((p) => ({ p, x }))).sort((a, b) => String(b.p.od).localeCompare(String(a.p.od)));
  return {
    tytul: c.nazwa, okruszki, nadtytul: rodzajCelu(c) + " · " + tekstLub(c.serwer, "—"), h1: c.nazwa, tytulDlugi: c.nazwa.length > 28, plakietka: plakietka(poziom, tekst), wstep,
    akcjePasma: [c.typ === "https" && c.rodzaj !== "domena" ? h("a", { klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", href: "https://" + c.host + (c.sciezka || "/"), target: "_blank", rel: "noopener noreferrer", klucz: "otworz-strone" }, "Otwórz stronę") : null, witrynyLinkiPrzyciskTeraz(e), ...witrynyLinkiPrzejsciaCelu(c), linkStrzalka("Strony i usługi", adresStron())].filter(Boolean),
    skrot: kartaSkrotu([
      ["Oczekiwany stan", opisOczekiwania(c)], ["Serwer", c.serwer], ["Adres", c.typ === "poczta" ? c.host + ":" + c.port : c.host],
      ["Certyfikat", w && Number.isFinite(w.certyfikat_dni) ? certyfikatTekst(w) + (w.certyfikat_do ? " (do " + dataGodzina(w.certyfikat_do).replace(/, \d\d:\d\d$/, "") + ")" : "") : null],
    ]),
    statystyki: [
      { etykieta: "Dostępność, 24 godz.", wartosc: dostepnoscTekst(dostepnosc.h24) },
      { etykieta: "Dostępność, 7 dni", wartosc: dostepnoscTekst(dostepnosc.d7) },
      { etykieta: "Dostępność, 30 dni", wartosc: dostepnoscTekst(dostepnosc.d30) },
      { etykieta: "Czas odpowiedzi", wartosc: w && Number.isFinite(w.czas_ms) ? liczba(w.czas_ms, 0) : null, jednostka: w && Number.isFinite(w.czas_ms) ? "ms" : null },
    ],
    tresc: [
      e.stan !== "ok" && w && tablica(w.powody).length ? komunikat(e.krytyczny ? "krytyczne" : (e.stan === "blad" ? "info" : "uwaga"), tablica(w.powody).map(zKropka).join(" "),
        w.nieudane_z_rzedu > 0 && e.stan !== "blad" ? h("p", { klasa: "przyciszone" }, "Nieudane sprawdzenia z rzędu: " + w.nieudane_z_rzedu + ". Alarm pojawi się, gdy problem potrwa dłużej.") : null) : null,
      c.uwaga ? komunikat("info", c.uwaga) : null,
      witrynyLinkiWynikTeraz(e),
      blok({ klucz: "strony-wykres", tytul: "Czas odpowiedzi", klasaTytulu: "k-tytul-karty" }, wykresWezel),
      blok({ klucz: "strony-sprawdzenia", tytul: "Sprawdzenia", klasaTytulu: "k-tytul-karty" }, tabela({
        id: "tabela-sprawdzenia-strony", rejestr: "stronySprawdzenia", etykieta: "Sprawdzenia strony",
        kolumny: [
          { id: "droga", naglowek: "Skąd", glowna: true }, { id: "stan", naglowek: "Stan" }, { id: "kod", naglowek: "Kod", liczba: true, priorytet: 2 },
          { id: "czas", naglowek: "Odpowiedź", liczba: true, priorytet: 2 }, { id: "sprawdzono", naglowek: "Sprawdzono", priorytet: 3 },
          { id: "h24", naglowek: "24 godz.", liczba: true, priorytet: 3 }, { id: "d7", naglowek: "7 dni", liczba: true, priorytet: 4 }, { id: "d30", naglowek: "30 dni", liczba: true, priorytet: 4 },
        ],
        wiersze, pusty: "Brak wyników sprawdzenia.",
      })),
      blok({ klucz: "strony-przerwy", tytul: "Przerwy z ostatnich 30 dni", klasaTytulu: "k-tytul-karty" },
        brakSzczegolowStron(e.id) || (przerwy.length
          ? tabela({
            id: "tabela-przerwy-strony", rejestr: "stronyPrzerwy", etykieta: "Przerwy w działaniu",
            kolumny: [
              { id: "od", naglowek: "Początek", glowna: true }, { id: "do", naglowek: "Koniec" }, { id: "czas", naglowek: "Czas trwania", liczba: true },
              { id: "powod", naglowek: "Powód", priorytet: 2, szeroka: true }, { id: "droga", naglowek: "Sprawdzane", priorytet: 3 },
            ],
            wiersze: przerwy.map(({ p, x }) => wierszPrzerwy(p, x.droga === "zewnatrz" ? "z zewnątrz" : "z własnego serwera")), pusty: "Brak przerw.",
          })
          : pustyKomunikat("Nie było żadnej przerwy w ostatnich 30 dniach."))),
    ],
  };
}

/* ---------- Szczegóły celu strony: wykres i przerwy pobierane dopiero w widoku szczegółów ---------- */
export function pobierzSzczegolyStronGdyPotrzebne(t) {
  const sz = app.stronySzczegoly;
  if (t.widok !== "cel-strony" || app.tryb !== "na-zywo" || !app.adres || !app.sesja || sz.trwa) return;
  if (sz.id === t.id && Date.now() - sz.pobrano < CZAS.dziennikMs) return;
  if (sz.id !== t.id) Object.assign(sz, { id: t.id, dane: null, blad: null });
  sz.trwa = true;
  zadanieJson(app.adres, "/api/strony/szczegoly?cel=" + encodeURIComponent(t.id), { limit: CZAS.limitStan }).then((r) => {
    sz.trwa = false;
    sz.pobrano = Date.now();
    if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return; }
    if (r.status === 200 && r.dane && r.dane.ok === true && r.dane.szczegoly && typeof r.dane.szczegoly === "object") {
      if (sz.id === t.id) { sz.dane = r.dane.szczegoly; sz.blad = null; }
    } else if (sz.id === t.id) {
      sz.blad = "Nie udało się pobrać wykresu i przerw. Strona spróbuje ponownie za minutę.";
    }
    // Widok innego celu otwarty w trakcie tego pobierania pominął własne pobieranie; odświeżenie widoku je uruchomi.
    if (app.trasa && app.trasa.widok === "cel-strony") odswiezWidok();
  });
}

/* Szczegóły jednego wyniku (serwer sprawdzający i droga); `null`, gdy jeszcze ich nie ma. */
function szczegolyWyniku(idCelu, w) {
  const sz = app.stronySzczegoly;
  if (!w || sz.id !== idCelu || !sz.dane || typeof sz.dane !== "object") return null;
  return tablica(sz.dane[w.sprawdzajacy]).find((d) => d && d.droga === w.droga) || null;
}

/* Zastępnik wykresu albo tabeli przerw, gdy szczegółów nie ma: brak połączenia na żywo, trwające pobieranie albo błąd. */
function brakSzczegolowStron(idCelu) {
  const sz = app.stronySzczegoly;
  if (app.tryb !== "na-zywo") return pustyKomunikat("Wykres i przerwy są dostępne, gdy strona ma połączenie z usługą diagnostyki.", "info");
  if (sz.id === idCelu && sz.blad && !sz.dane) return komunikat("uwaga", sz.blad);
  if (sz.id !== idCelu || !sz.dane) return h("p", { klasa: "ladowanie", rola: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram szczegóły…");
  return null;
}
