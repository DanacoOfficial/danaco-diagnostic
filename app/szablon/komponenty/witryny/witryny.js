import { app } from "../../wspolne/stale.js";
import { dataGodzina, ilosc, tablica, tekstLub, zKropka } from "../../wspolne/formatowanie.js";
import { h } from "../../wspolne/drzewo-dom.js";
import { drugaLinia } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresCelu, adresObszaru, sciezkaPoprawna } from "../../wspolne/trasy.js";
import { elementSciezki } from "../element-sciezki/element-sciezki.js";
import { plakietka } from "../plakietka/plakietka.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { filtrListy, filtry, pasujeDoTekstu, pustyPoFiltrze } from "../filtry/filtry.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import { kontekstZarzadzania, pobierzOdczytZarzadzania, wpisZarzadzania, wstepZarzadzania } from "../../wspolne/zarzadzanie.js";
import { KONTEKSTY_ZARZADZANIA, ODCZYTY_OBSZAROW } from "../../wspolne/rejestry-zarzadzania.js";
import { kolejnoscSerwerow, kontekstSerwera } from "../../wspolne/serwery.js";
import {
  WAGA_STANU_STRONY,
  celeStron,
  certyfikatTekst,
  czasOdpowiedziTekst,
  opisDrogi,
  stanCeluStrony,
} from "../strony/strony.js";
import { faktySzczegolow } from "../szczegoly/szczegoly.js";
import { adresOdwiedzin } from "../odwiedziny/odwiedziny.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";

/* ---------- Witryny i certyfikaty Caddy ---------- */
ODCZYTY_OBSZAROW.witryny = "witryny";

const PROG_WYGASANIA_CERTYFIKATU_DNI = 14;

const RODZAJE_CELU_WITRYNY = { proxy: "Przekazuje ruch do usługi", pliki: "Serwuje pliki", odpowiedz: "Odpowiada stałą treścią", przekierowanie: "Przekierowuje", inne: "Inna konfiguracja" };

const STANY_CERTYFIKATU = { ok: "ok", uwaga: "uwaga", krytyczne: "krytyczne", blad: "neutralna" };

Object.assign(OPISY.zarzadzanie.kolumny, {
  witryny: {
    witryna: "Adresy, pod którymi Caddy obsługuje witrynę, i plik konfiguracji, w którym jest zapisana.",
    cel: "Co Caddy robi z ruchem do witryny: przekazuje go do usługi (podany adres), serwuje pliki, odpowiada stałą treścią albo przekierowuje.",
    certyfikat: "Do kiedy ważny jest certyfikat, który Caddy podaje klientom tej witryny. Odczytany z połączenia z bramą, więc to ten sam certyfikat, który widzi przeglądarka.",
  },
});

Object.assign(OPISY.zarzadzanie.przyciski, {
  przeladujCaddy: "Sprawdza pliki ustawień poleceniem caddy validate na koncie usługi Caddy i dopiero wtedy każe bramie wczytać je od nowa, bez przerywania połączeń. Przy błędzie w plikach niczego nie przeładowuje. Wymaga potwierdzenia.",
});

KONTEKSTY_ZARZADZANIA["przeladuj-caddy"] = {
  tytul: "Przeładować Caddy?", przycisk: "Przeładuj Caddy", ryzyko: { poziom: "niskie", powod: "Ustawienia przeszły sprawdzenie, a przeładowanie jest łagodne." },
  cofniecie: "Poprzednich ustawień nie przywraca żaden przycisk; wystarczy poprawić plik i przeładować Caddy jeszcze raz.", coSieStanie: ["Caddy wczyta pliki ustawień od nowa i zastosuje je bez przerywania połączeń."],
};

function daneWitryn(ctx) {
  const d = wpisZarzadzania(ctx.nazwa + "|witryny").dane;
  if (!d || !Array.isArray(d.witryny)) return null;
  const witryny = tablica(d.witryny).filter((x) => x && Array.isArray(x.adresy));
  const certyfikaty = witryny.flatMap((x) => tablica(x.certyfikaty));
  const prog = Number.isFinite(d.prog_dni) ? d.prog_dni : PROG_WYGASANIA_CERTYFIKATU_DNI;
  const dni = certyfikaty.map((c) => c.dni).filter(Number.isFinite);
  return { d, witryny, certyfikaty, prog, najblizsze: dni.length ? Math.min(...dni) : null, wygasajace: certyfikaty.filter((c) => Number.isFinite(c.dni) && c.dni < prog) };
}

export function ocenaObszaruWitryny(ctx) {
  const dane = daneWitryn(ctx);
  if (!dane) return { poziom: "neutralna", fakt: "Witryny Caddy i certyfikaty" };
  const { wygasajace, prog, witryny, najblizsze } = dane;
  const wygasle = wygasajace.filter((c) => c.dni < 0).length;
  const znacznik = (poziom, etykieta) => ({ tekst: String(wygasajace.length), poziom, etykieta: ilosc(wygasajace.length, etykieta[0], etykieta[1], etykieta[2]) });
  if (wygasle) return { poziom: "krytyczne", fakt: ilosc(wygasle, "certyfikat wygasł", "certyfikaty wygasły", "certyfikatów wygasło"), znacznik: znacznik("krytyczne", ["certyfikat do odnowienia", "certyfikaty do odnowienia", "certyfikatów do odnowienia"]) };
  if (wygasajace.length) return { poziom: "uwaga", fakt: ilosc(wygasajace.length, "certyfikat wygasa", "certyfikaty wygasają", "certyfikatów wygasa") + " w ciągu " + prog + " dni", znacznik: znacznik("uwaga", ["certyfikat wygasa wkrótce", "certyfikaty wygasają wkrótce", "certyfikatów wygasa wkrótce"]) };
  return { poziom: "ok", fakt: ilosc(witryny.length, "witryna", "witryny", "witryn") + (Number.isFinite(najblizsze) ? ", najbliższe wygaśnięcie za " + ilosc(najblizsze, "dzień", "dni", "dni") : "") };
}

function opisDniCertyfikatu(c, prog) {
  if (!Number.isFinite(c.dni)) return "brak odczytu";
  if (c.dni < 0) return "wygasł " + ilosc(-c.dni, "dzień", "dni", "dni") + " temu";
  if (c.dni === 0) return "wygasa dziś";
  return (c.dni < prog ? "wygasa za " : "ważny jeszcze ") + ilosc(c.dni, "dzień", "dni", "dni");
}

function komorkaCertyfikatow(w, prog) {
  const lista = tablica(w.certyfikaty);
  if (!lista.length) return h("span", { klasa: "przyciszone", opis: "Ta witryna nie ma certyfikatu do sprawdzenia: działa po HTTP, ma adres IP, wildcard albo nietypowy port." }, "Bez sprawdzenia");
  return h("span", { klasa: "witryny-certyfikaty" }, lista.map((c) => h("span", { klasa: "witryny-certyfikat", klucz: "witryny|cert|" + c.host },
    plakietka(STANY_CERTYFIKATU[c.stan] || "neutralna", opisDniCertyfikatu(c, prog), c.wazny_do ? "Ważny do " + dataGodzina(c.wazny_do) + (c.wystawca ? ", wystawca: " + c.wystawca : "") + "." : c.komunikat),
    lista.length > 1 ? drugaLinia(c.host, true, c.host) : null)));
}

function wierszeWitryn(serwer, witryny, prog, monitoring) {
  return witryny.map((w) => {
    const stany = tablica(w.certyfikaty).map((c) => c.stan);
    const dniMin = Math.min(...tablica(w.certyfikaty).map((c) => (Number.isFinite(c.dni) ? c.dni : Infinity)));
    return {
      klucz: w.adresy.join(",") + "|" + w.plik, klasa: stany.includes("krytyczne") ? "tabela-blad" : (stany.includes("uwaga") ? "tabela-problem" : null), dniMin,
      komorki: {
        witryna: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza mono tabela-mono odwiedziny-mono" }, w.adresy.join(", ")), sciezkaPoprawna(w.sciezka_pliku)
          ? elementSciezki(serwer, w.sciezka_pliku, { rodzaj: "plik", zwarty: true, etykieta: "plik konfiguracji Caddy", klucz: "witryny" })
          : drugaLinia(w.plik, true, "Plik konfiguracji Caddy, w którym jest ta witryna."), witrynyLinkiWiersza(w, monitoring)] },
        cel: { tresc: [RODZAJE_CELU_WITRYNY[w.rodzaj] || w.rodzaj, w.cel ? drugaLinia(w.cel, true, "Adres usługi, do której Caddy przekazuje ruch.") : null,
          sciezkaPoprawna(w.katalog) ? elementSciezki(serwer, w.katalog, { zwarty: true, etykieta: "katalog plików witryny", klucz: "witryny-katalog" }) : null] },
        certyfikat: { tresc: komorkaCertyfikatow(w, prog) },
      },
    };
  });
}

function przyciskPrzeladowaniaCaddy(ctx) {
  return przyciskAkcji({
    klucz: "witryny|przeladuj", tekst: "Przeładuj Caddy", maly: false, wariant: "przycisk-obrys", dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Przeładuj Caddy na serwerze " + ctx.nazwa, opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zarzadzanie.przyciski.przeladujCaddy,
    dziala: () => otworzOknoAkcji(kontekstZarzadzania("przeladuj-caddy", ctx.nazwa, {}, "Witryny", [["Serwer", ctx.nazwa]])),
  });
}

export function trescWitryny(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|witryny");
  const d = w.dane;
  const { wstep } = wstepZarzadzania(ctx, "witryny", { bezPolaczenia: "Witryny są dostępne, gdy strona ma połączenie z usługą diagnostyki.", ladowanie: "Pobieram witryny i certyfikaty…" });
  const przeladowanie = blok({ klucz: "witryny-przeladowanie", kicker: "Brama HTTPS", tytul: "Ustawienia Caddy" }, h("div", { klasa: "dostep-przyciski", klucz: "witryny|przyciski" }, witrynyLinkiPrzyciskSprawdzenia(ctx), przyciskPrzeladowaniaCaddy(ctx)),
    witrynyLinkiWynikSprawdzenia(ctx));
  if (!d) return { statystyki: [], tresc: [wstep, notatkaNapraw(ctx), przeladowanie] };
  const { witryny, certyfikaty, wygasajace, najblizsze, prog } = daneWitryn(ctx) || { witryny: [], certyfikaty: [], wygasajace: [], najblizsze: null, prog: PROG_WYGASANIA_CERTYFIKATU_DNI };
  const klucz = ctx.nazwa + "|witryny";
  const f = filtrListy(klucz);
  const filtr = {
    wszystkie: () => true,
    wygasajace: (x) => tablica(x.certyfikaty).some((c) => Number.isFinite(c.dni) && c.dni < prog),
    "bez-odczytu": (x) => tablica(x.certyfikaty).some((c) => c.stan === "blad"),
    "bez-certyfikatu": (x) => !tablica(x.certyfikaty).length,
  };
  const widoczne = witryny.filter(filtr[f.grupa] || filtr.wszystkie).filter((x) => pasujeDoTekstu(x.adresy.join(" ") + " " + x.plik + " " + (x.cel || ""), f.tekst));
  const wiersze = wierszeWitryn(ctx.nazwa, widoczne, prog, witrynyLinkiCeleMonitoringu()).sort((a, b) => a.dniMin - b.dniMin || a.klucz.localeCompare(b.klucz));
  const listy = ["tabela-witryny"];
  return {
    statystyki: [
      { etykieta: "Witryny", wartosc: String(witryny.length) },
      { etykieta: "Certyfikaty", wartosc: String(certyfikaty.length), kontekst: "odczytane z bramy" },
      {
        etykieta: "Najbliższe wygaśnięcie", wartosc: najblizsze === null ? null : (najblizsze < 0 ? "Wygasł" : String(najblizsze)), jednostka: najblizsze === null || najblizsze < 0 ? null : "dni",
        slowna: najblizsze !== null && najblizsze < 0, kontekst: najblizsze !== null && najblizsze < 0 ? ilosc(-najblizsze, "dzień", "dni", "dni") + " temu" : null,
        plakietka: najblizsze !== null && najblizsze < prog ? plakietka(najblizsze < 0 ? "krytyczne" : "uwaga", najblizsze < 0 ? "Wygasł" : "Wkrótce") : null,
      },
      { etykieta: "Wygasają w ciągu " + prog + " dni", wartosc: String(wygasajace.length), plakietka: wygasajace.length ? plakietka("uwaga", "Do odnowienia") : null },
    ],
    tresc: [
      wstep, notatkaNapraw(ctx),
      blok({ klucz: "witryny-lista" },
        filtry({
          klucz, listy, etykieta: "Filtr witryn", szukaj: "Szukaj witryny",
          grupy: [
            { wartosc: "wszystkie", tekst: "Wszystkie", liczba: witryny.length },
            { wartosc: "wygasajace", tekst: "Wygasają wkrótce", liczba: witryny.filter(filtr.wygasajace).length, opis: "Pokazuje witryny z certyfikatem, który wygasa w ciągu " + prog + " dni albo już wygasł." },
            { wartosc: "bez-odczytu", tekst: "Bez odczytu", liczba: witryny.filter(filtr["bez-odczytu"]).length, opis: "Pokazuje witryny, których certyfikatu nie udało się odczytać z bramy." },
            { wartosc: "bez-certyfikatu", tekst: "Bez certyfikatu", liczba: witryny.filter(filtr["bez-certyfikatu"]).length, opis: "Pokazuje witryny, które działają po HTTP albo mają adres, którego certyfikatu nie da się sprawdzić." },
          ],
        }),
        h("div", { klucz: "lista|tabela-witryny", "data-lista": "tabela-witryny" }, tabelaStopniowa({
          id: "tabela-witryny", rejestr: "zarzadzanie", etykieta: "Witryny Caddy i ważność certyfikatów", start: 15, krok: 25,
          kolumny: [
            { id: "witryna", naglowek: "Witryna", glowna: true, opisRef: "zarzadzanie.kolumny.witryny.witryna" }, { id: "cel", naglowek: "Cel", priorytet: 3, opisRef: "zarzadzanie.kolumny.witryny.cel" },
            { id: "certyfikat", naglowek: "Certyfikat", opisRef: "zarzadzanie.kolumny.witryny.certyfikat" },
          ],
          wiersze, pusty: witryny.length ? pustyPoFiltrze(klucz, listy, "Żadna witryna nie pasuje do filtra.") : "W plikach Caddy nie ma witryn.",
        }))),
      przeladowanie,
      w.pobrano ? h("p", { klasa: "przyciszone", klucz: "witryny|pobrano" }, "Pobrano " + dataGodzina(d.pobrano)) : null,
    ],
  };
}

/* ---------- Witryny: przejścia i sprawdzenia na żądanie, przedrostek klas „witryny-linki-” ----------
   Witryny Caddy: przy każdej witrynie strona w nowej karcie, monitoring strony i odwiedziny domeny; „Sprawdź ustawienia” to caddy validate
   bez przeładowania (odczyt caddy-sprawdzenie) z plikiem i wierszem błędu. Szczegóły celu strony: „Sprawdź teraz” (odczyt strona-sprawdzenie
   na serwerze, który sprawdza cel w cyklu; wynik nie zmienia historii ani alarmów) oraz przejścia do Witryn Caddy i odwiedzin. Karta wizyty:
   wizyty z tego samego adresu, odwiedziny witryny i każda odwiedzona strona w nowej karcie.
   Etap 16 (komponenty): blok przechodzi do modułu „witryny-linki”, reguły „.witryny-linki-*” do jego pliku stylu. Wywołują go wierszeWitryn,
   trescWitryny, widokCelStrony i trescKartyWizyty; z resztą programu łączą go funkcje wspólne celeStron, stanCeluStrony, opisDrogi,
   adresCelu, adresObszaru, adresOdwiedzin, elementSciezki, sciezkaPoprawna, pobierzOdczytZarzadzania, wpisZarzadzania, przyciskAkcji, blok,
   komunikat, plakietka, faktySzczegolow, kontekstSerwera, kolejnoscSerwerow, odswiezWidok i OPISY.zarzadzanie. */
const WITRYNY_LINKI_ODCZYT_CADDY = "caddy-sprawdzenie";

const WITRYNY_LINKI_ODCZYT_STRONY = "strona-sprawdzenie";

const WITRYNY_LINKI_ZNAK_MASKI = "•";

// Znacznik, którym zbieranie odwiedzin zastępuje w ścieżce identyfikatory, tokeny i adresy e-mail (odwiedziny_zbieranie.ZNACZNIK_IDENTYFIKATORA).
const WITRYNY_LINKI_ZNACZNIK_IDENTYFIKATORA = ":id";

const WITRYNY_LINKI_HOST = /^[a-z0-9.-]+(:\d{1,5})?$/i;

Object.assign(OPISY.zarzadzanie.przyciski, {
  sprawdzUstawieniaCaddy: "Sprawdza pliki ustawień Caddy poleceniem caddy validate na koncie usługi Caddy. Niczego nie przeładowuje ani nie zmienia; przy błędzie pokazuje plik i wiersz.",
  otworzStroneWitryny: "Otwiera witrynę w nowej karcie przeglądarki.",
  monitoringWitryny: "Przechodzi do szczegółów sprawdzania tej strony: dostępność, czas odpowiedzi i przerwy.",
  odwiedzinyWitryny: "Przechodzi do statystyk odwiedzin tej domeny.",
  sprawdzStroneTeraz: "Sprawdza tę pozycję od razu, tak jak robi to zwykłe sprawdzanie. Wynik nie zmienia historii dostępności ani alarmów.",
  wizytyZAdresu: "Pokazuje wszystkie wizyty z tego adresu IP z ostatnich 90 dni, także robotów.",
  otworzKrokWizyty: "Otwiera tę stronę witryny w nowej karcie przeglądarki.",
});

function witrynyLinkiOdnosnik(o) {
  const zewnetrzny = /^https?:\/\//.test(o.adres);
  return h("a", {
    klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", href: o.adres, klucz: o.klucz, opis: o.opis, "aria-label": o.etykieta + (zewnetrzny ? " (otwiera się w nowej karcie)" : ""),
    target: zewnetrzny ? "_blank" : null, rel: zewnetrzny ? "noopener noreferrer" : null,
  }, o.tekst);
}

function witrynyLinkiCeleMonitoringu() {
  const mapa = new Map();
  for (const e of celeStron()) {
    const c = e.cel;
    if (c.typ !== "https" || typeof c.host !== "string") continue;
    const host = c.host.toLowerCase();
    // Ten sam host może mieć kilka celów (np. podstronę); przejście prowadzi do celu strony głównej.
    if (!mapa.has(host) || ((c.sciezka || "/") === "/" && (mapa.get(host).cel.sciezka || "/") !== "/")) mapa.set(host, e);
  }
  return mapa;
}

function witrynyLinkiWiersza(w, monitoring) {
  const domeny = tablica(w.domeny).filter((d) => typeof d === "string" && WITRYNY_LINKI_HOST.test(d));
  const adresStrony = typeof w.adres_strony === "string" && /^https?:\/\/[^\s/]+\/$/.test(w.adres_strony) ? w.adres_strony : null;
  if (!domeny.length) return null;
  const e = domeny.map((d) => monitoring.get(d)).find(Boolean);
  const nazwa = domeny[0];
  return h("span", { klasa: "witryny-linki", rola: "group", "aria-label": "Przejścia: " + nazwa, klucz: "witryny-linki" },
    adresStrony ? witrynyLinkiOdnosnik({ klucz: "strona", adres: adresStrony, tekst: "Otwórz stronę", etykieta: "Otwórz stronę " + nazwa, opis: OPISY.zarzadzanie.przyciski.otworzStroneWitryny }) : null,
    e ? witrynyLinkiOdnosnik({ klucz: "monitoring", adres: adresCelu(e.id), tekst: "Monitoring", etykieta: "Monitoring strony " + e.cel.nazwa, opis: OPISY.zarzadzanie.przyciski.monitoringWitryny }) : null,
    witrynyLinkiOdnosnik({ klucz: "odwiedziny", adres: adresOdwiedzin("przeglad", { witryna: nazwa }), tekst: "Odwiedziny", etykieta: "Odwiedziny domeny " + nazwa, opis: OPISY.zarzadzanie.przyciski.odwiedzinyWitryny }));
}

/* Sprawdzenie ustawień Caddy (bez przeładowania) */
function witrynyLinkiPrzyciskSprawdzenia(ctx) {
  const klucz = ctx.nazwa + "|" + WITRYNY_LINKI_ODCZYT_CADDY;
  const w = wpisZarzadzania(klucz);
  const powod = app.tryb !== "na-zywo" ? "Sprawdzenie wymaga połączenia z usługą diagnostyki." : (w.trwa ? "Sprawdzenie już trwa." : null);
  return przyciskAkcji({
    klucz: "witryny|sprawdz", tekst: w.trwa ? "Sprawdzam…" : "Sprawdź ustawienia", maly: false, wariant: "przycisk-obrys", dostepna: !powod, powodBlokady: powod,
    etykietaDostepna: "Sprawdź ustawienia Caddy na serwerze " + ctx.nazwa, opis: OPISY.zarzadzanie.przyciski.sprawdzUstawieniaCaddy,
    dziala: () => { pobierzOdczytZarzadzania(ctx.nazwa, WITRYNY_LINKI_ODCZYT_CADDY, {}, klucz); odswiezWidok(); },
  });
}

function witrynyLinkiWynikSprawdzenia(ctx) {
  const w = wpisZarzadzania(ctx.nazwa + "|" + WITRYNY_LINKI_ODCZYT_CADDY);
  const d = w.dane;
  let tresc = null;
  if (w.blad) tresc = komunikat("uwaga", "Nie udało się sprawdzić ustawień Caddy: " + zKropka(w.blad));
  else if (w.trwa && !d) tresc = h("p", { klasa: "ladowanie", klucz: "witryny|sprawdzenie|trwa" }, h("span", { klasa: "ladowanie-kolko" }), "Sprawdzam pliki ustawień Caddy…");
  else if (d && d.poprawne) {
    tresc = h("p", { klasa: "witryny-linki-poprawne", klucz: "witryny|sprawdzenie|ok" }, plakietka("ok", "Poprawne"),
      h("span", null, "Ustawienia Caddy przeszły sprawdzenie" + (d.plik_ustawien ? " (" + d.plik_ustawien + ")" : "") + ". Sprawdzono " + tekstLub(dataGodzina(d.sprawdzono), "przed chwilą") + "."));
  } else if (d) {
    const b = d.blad && typeof d.blad === "object" ? d.blad : {};
    const miejsce = sciezkaPoprawna(b.plik) ? elementSciezki(ctx.nazwa, b.plik, { rodzaj: "plik", etykieta: "plik z błędem w ustawieniach Caddy", klucz: "witryny-blad-caddy" }) : null;
    tresc = komunikat("krytyczne", "Ustawienia Caddy zawierają błąd, więc przeładowanie zostanie wstrzymane, a brama działa dalej na poprzednich ustawieniach.", [
      h("p", { klucz: "opis" }, b.wiersz ? h("strong", null, "Wiersz " + b.wiersz + (b.opis ? ": " : ".")) : null, b.opis ? zKropka(b.opis) : (b.wiersz ? null : "Przyczynę podaje komunikat Caddy poniżej.")),
      miejsce,
      b.tekst_caddy ? h("pre", { klasa: "blok-polecenia", klucz: "tekst", tabindex: "0", rola: "region", "aria-label": "Komunikat Caddy" }, b.tekst_caddy) : null,
      h("p", { klasa: "przyciszone", klucz: "kiedy" }, "Sprawdzono " + tekstLub(dataGodzina(d.sprawdzono), "przed chwilą") + "."),
    ]);
  }
  return h("div", { klasa: "witryny-linki-wynik", rola: "status", "aria-live": "polite", klucz: "witryny|sprawdzenie" }, tresc);
}

/* „Sprawdź teraz” w szczegółach celu strony */
function witrynyLinkiSerwerSprawdzajacy(c) {
  const dostepne = kolejnoscSerwerow().filter((n) => { const ctx = kontekstSerwera(n); return !ctx.niedostepny && !ctx.wylaczony; });
  // Jak w cyklu: cel sprawdza z zewnątrz drugi serwer, a dopiero bez niego serwer, który obsługuje cel.
  return dostepne.find((n) => n !== c.serwer) || dostepne.find((n) => n === c.serwer) || null;
}

export function witrynyLinkiPrzyciskTeraz(e) {
  const serwer = witrynyLinkiSerwerSprawdzajacy(e.cel);
  const klucz = "strony|teraz|" + e.id;
  const w = wpisZarzadzania(klucz);
  const powod = app.tryb !== "na-zywo" ? "Sprawdzenie wymaga połączenia z usługą diagnostyki." : (!serwer ? "Żaden serwer nie odpowiada, więc nie ma kto sprawdzić tej pozycji." : (w.trwa ? "Sprawdzenie już trwa." : null));
  return przyciskAkcji({
    klucz: "strony|sprawdz-teraz", tekst: w.trwa ? "Sprawdzam…" : "Sprawdź teraz", dostepna: !powod, powodBlokady: powod,
    etykietaDostepna: "Sprawdź teraz: " + e.cel.nazwa, opis: OPISY.zarzadzanie.przyciski.sprawdzStroneTeraz,
    dziala: () => { pobierzOdczytZarzadzania(serwer, WITRYNY_LINKI_ODCZYT_STRONY, { id: e.id }, klucz); odswiezWidok(); },
  });
}

export function witrynyLinkiPrzejsciaCelu(c) {
  if (c.typ !== "https") return [];
  return [
    kolejnoscSerwerow().includes(c.serwer) ? witrynyLinkiOdnosnik({ klucz: "witryny-caddy", adres: adresObszaru(c.serwer, "witryny"), tekst: "Witryny Caddy", etykieta: "Witryny Caddy na serwerze " + c.serwer, opis: "Przechodzi do witryn bramy Caddy na serwerze " + c.serwer + ": pliki konfiguracji, certyfikaty i sprawdzenie ustawień." }) : null,
    WITRYNY_LINKI_HOST.test(c.host || "") ? witrynyLinkiOdnosnik({ klucz: "odwiedziny", adres: adresOdwiedzin("przeglad", { witryna: c.host.toLowerCase() }), tekst: "Odwiedziny", etykieta: "Odwiedziny domeny " + c.host, opis: OPISY.zarzadzanie.przyciski.odwiedzinyWitryny }) : null,
  ];
}

export function witrynyLinkiWynikTeraz(e) {
  const w = wpisZarzadzania("strony|teraz|" + e.id);
  if (!w.trwa && !w.dane && !w.blad) return null;
  const d = w.dane;
  let wynik = null;
  if (d) {
    const stan = WAGA_STANU_STRONY[d.stan] !== undefined ? d.stan : "nieznany";
    const [poziom, tekst] = stanCeluStrony({ stan, krytyczny: stan === "blad" && e.cel.poziom_maks !== "informacja" });
    const minuty = Number.isFinite(d.co_ile_s) ? Math.max(1, Math.round(d.co_ile_s / 60)) : null;
    wynik = [
      faktySzczegolow([
        ["Stan", plakietka(poziom, tekst)], ["Kod odpowiedzi", Number.isFinite(d.kod) ? String(d.kod) : null], ["Odpowiedź", czasOdpowiedziTekst(d)],
        ["Certyfikat", certyfikatTekst(d)], ["Skąd", opisDrogi({ droga: d.droga, sprawdzajacy: d.sprawdzajacy })], ["Sprawdzono", dataGodzina(d.sprawdzono)],
      ]),
      tablica(d.powody).length ? komunikat(stan === "blad" ? "krytyczne" : "uwaga", tablica(d.powody).map(zKropka).join(" ")) : null,
      h("p", { klasa: "przyciszone", klucz: "teraz|uwaga" }, "Wynik nie zmienia historii dostępności ani alarmów" + (minuty ? "; zwykłe sprawdzenie odbywa się co " + ilosc(minuty, "minutę", "minuty", "minut") : "") + "."),
    ];
  }
  return blok({ klucz: "strony-teraz", tytul: "Sprawdzenie na żądanie", klasaTytulu: "k-tytul-karty" },
    h("div", { klasa: "witryny-linki-wynik", rola: "status", "aria-live": "polite", klucz: "teraz|wynik" },
      w.trwa ? h("p", { klasa: "ladowanie", klucz: "teraz|trwa" }, h("span", { klasa: "ladowanie-kolko" }), "Sprawdzam teraz…") : null,
      w.blad && !w.trwa ? komunikat("uwaga", "Nie udało się sprawdzić: " + zKropka(w.blad) + (d ? " Poniżej poprzedni wynik." : "")) : null,
      wynik));
}

/* Karta wizyty w odwiedzinach */
function witrynyLinkiAdresKroku(w, sciezka) {
  if (typeof w.witryna !== "string" || !WITRYNY_LINKI_HOST.test(w.witryna) || typeof sciezka !== "string" || !sciezka.startsWith("/")) return null;
  const segmenty = sciezka.split("/");
  // Zamaskowana ścieżka (identyfikatory, tokeny, adresy e-mail) nie prowadzi do prawdziwej strony.
  if (segmenty.includes(WITRYNY_LINKI_ZNACZNIK_IDENTYFIKATORA) || sciezka.includes(WITRYNY_LINKI_ZNAK_MASKI) || /[\s\u0000-\u001f\u007f]/.test(sciezka)) return null;
  // Ścieżka jest zapisana po zdekodowaniu, więc segmenty kodujemy ponownie: „?”, „#” i „%” z nazwy strony nie mogą zmienić adresu.
  return "https://" + w.witryna.toLowerCase() + segmenty.map(encodeURIComponent).join("/");
}

export function witrynyLinkiKrokWizyty(w, o) {
  const adres = witrynyLinkiAdresKroku(w, o.sciezka);
  if (!adres) return h("span", { klasa: "mono tabela-mono odwiedziny-mono odwiedziny-adres-kroku" }, o.sciezka);
  return h("a", { klasa: "mono tabela-mono odwiedziny-mono odwiedziny-adres-kroku witryny-linki-krok", href: adres, target: "_blank", rel: "noopener noreferrer", opis: OPISY.zarzadzanie.przyciski.otworzKrokWizyty, "aria-label": "Otwórz stronę " + w.witryna.toLowerCase() + o.sciezka + " (otwiera się w nowej karcie)" }, o.sciezka);
}

export function witrynyLinkiWizyty(w) {
  const ip = typeof w.ip === "string" && w.ip ? w.ip : null;
  const witryna = typeof w.witryna === "string" && WITRYNY_LINKI_HOST.test(w.witryna) ? w.witryna.toLowerCase() : null;
  if (!ip && !witryna) return null;
  return h("span", { klasa: "witryny-linki", rola: "group", "aria-label": "Przejścia z wizyty", klucz: "odw|przejscia" },
    ip ? witrynyLinkiOdnosnik({ klucz: "ip", adres: adresOdwiedzin("wizyty", { ip, okres: "90", kto: "wszyscy", grupa: "wszystkie" }), tekst: "Wizyty z tego adresu", etykieta: "Wszystkie wizyty z adresu " + ip, opis: OPISY.zarzadzanie.przyciski.wizytyZAdresu }) : null,
    witryna ? witrynyLinkiOdnosnik({ klucz: "witryna", adres: adresOdwiedzin("przeglad", { witryna }), tekst: "Odwiedziny witryny", etykieta: "Odwiedziny witryny " + witryna, opis: OPISY.zarzadzanie.przyciski.odwiedzinyWitryny }) : null,
    witryna ? witrynyLinkiOdnosnik({ klucz: "strona", adres: "https://" + witryna + "/", tekst: "Otwórz witrynę", etykieta: "Otwórz witrynę " + witryna, opis: OPISY.zarzadzanie.przyciski.otworzStroneWitryny }) : null);
}
