// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
// Danaco Agent [danaco-agent-5-0] · Danaco Code CLI by Danaco Official
import { app } from "../../common/stale.js";
import { serviceConnected } from "../../common/service-connection.js";
import { ilosc, tablica } from "../../common/formatting.js";
import { OPISY } from "../../common/descriptions.js";
import { adresObszaru } from "../../common/routes.js";
import { komunikat } from "../message/message.js";
import { bladPobierania, ladowanie } from "../../common/elements-config.js";
import { pakietNaZadanieBlad, pakietNaZadanieGotowy, ponowPakietNaZadanie, zaladujPakietNaZadanie } from "../../common/on-demand-package.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../common/management.js";
import { KONTEKSTY_ZARZADZANIA, ODCZYTY_OBSZAROW } from "../../common/management-registries.js";
import { kolejnoscSerwerow, kontekstSerwera } from "../../common/servers.js";
import { adresOdwiedzin } from "../visits/visits-addresses.js";
import { odswiezWidok } from "../../common/view-rendering.js";

/* ---------- Witryny i certyfikaty Caddy: ocena kafla, wpisy rejestrów i odnośniki; widok obszaru jest w pakiecie „platforms” (`sites/sites-view.js`) ---------- */
ODCZYTY_OBSZAROW.witryny = "witryny";

const PROG_WYGASANIA_CERTYFIKATU_DNI = 14;

Object.assign(OPISY.zarzadzanie.przyciski, {
  przeladujCaddy: "Sprawdza pliki ustawień poleceniem caddy validate na koncie usługi Caddy i dopiero wtedy każe Caddy wczytać je od nowa, bez przerywania połączeń. Przy błędzie w plikach niczego nie przeładowuje. Wymaga potwierdzenia.",
});

KONTEKSTY_ZARZADZANIA["przeladuj-caddy"] = {
  tytul: "Przeładować Caddy?", przycisk: "Przeładuj Caddy", ryzyko: { poziom: "niskie", powod: "Ustawienia przeszły sprawdzenie, a przeładowanie jest łagodne." },
  cofniecie: "Poprzednich ustawień nie przywraca żaden przycisk; wystarczy poprawić plik i przeładować Caddy jeszcze raz.", coSieStanie: ["Caddy wczyta pliki ustawień od nowa i zastosuje je bez przerywania połączeń."],
};

export function daneWitryn(ctx) {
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

/* Treść obszaru z pakietu „platforms”; do czasu załadowania (albo bez połączenia) krótki komunikat. */
export function trescWitryny(ctx) {
  const api = pakietNaZadanieGotowy("platforms");
  if (api) return api.witrynyObszarView(ctx);
  if (!serviceConnected()) return { statystyki: [], tresc: [komunikat("info", "Witryny są dostępne, gdy strona ma połączenie z usługą diagnostyki.")] };
  zaladujPakietNaZadanie("platforms");
  const blad = pakietNaZadanieBlad("platforms");
  return { statystyki: [], tresc: [blad ? bladPobierania("Nie udało się wczytać witryn: " + blad, () => ponowPakietNaZadanie("platforms"), "witryny|pakiet-blad") : ladowanie("Wczytuję witryny…", "witryny|pakiet-ladowanie")] };
}

/* ---------- Witryny: przejścia i sprawdzenia na żądanie ----------
   Witryny Caddy: przy każdej witrynie strona w nowej karcie, monitoring strony i odwiedziny domeny; „Sprawdź ustawienia” to caddy validate bez przeładowania (odczyt caddy-sprawdzenie).
   Szczegóły celu strony: „Sprawdź teraz” (odczyt strona-sprawdzenie na serwerze, który sprawdza cel w cyklu; wynik nie zmienia historii ani alarmów) i przejścia do Witryn Caddy i odwiedzin.
   Karta wizyty: wizyty z tego samego adresu, odwiedziny witryny i każda odwiedzona strona w nowej karcie. Widoki składają z tego listy odnośników `{ id, label, href, external }`. */
export const WITRYNY_ODCZYT_CADDY = "caddy-sprawdzenie";

const WITRYNY_LINKI_ODCZYT_STRONY = "strona-sprawdzenie";

const WITRYNY_LINKI_ZNAK_MASKI = "•";

// Znacznik, którym zbieranie odwiedzin zastępuje w ścieżce identyfikatory, tokeny i adresy e-mail (odwiedziny_zbieranie.ZNACZNIK_IDENTYFIKATORA).
const WITRYNY_LINKI_ZNACZNIK_IDENTYFIKATORA = ":id";

export const WITRYNY_LINKI_HOST = /^[a-z0-9.-]+(:\d{1,5})?$/i;

Object.assign(OPISY.zarzadzanie.przyciski, {
  sprawdzUstawieniaCaddy: "Sprawdza pliki ustawień Caddy poleceniem caddy validate na koncie usługi Caddy. Niczego nie przeładowuje ani nie zmienia; przy błędzie pokazuje plik i wiersz.",
  sprawdzStroneTeraz: "Sprawdza tę pozycję od razu, tak jak robi to zwykłe sprawdzanie. Wynik nie zmienia historii dostępności ani alarmów.",
});

/* Odnośniki witryny (domeny z konfiguracji Caddy) do monitoringu, odwiedzin i samej strony; `monitoring` to mapa host → cel strony (z `celeStron`). */
export function witrynyLinkiWitryny(w, monitoring) {
  const domeny = tablica(w.domeny).filter((d) => typeof d === "string" && WITRYNY_LINKI_HOST.test(d));
  const adresStrony = typeof w.adres_strony === "string" && /^https?:\/\/[^\s/]+\/$/.test(w.adres_strony) ? w.adres_strony : null;
  if (!domeny.length) return [];
  const e = domeny.map((d) => monitoring.get(d)).find(Boolean);
  return [
    adresStrony ? { id: "strona", label: "Otwórz stronę", href: adresStrony, external: true } : null,
    e ? { id: "monitoring", label: "Monitoring", href: "#/strony/" + encodeURIComponent(e.id) } : null,
    { id: "odwiedziny", label: "Odwiedziny domeny", href: adresOdwiedzin("przeglad", { witryna: domeny[0] }) },
  ].filter(Boolean);
}

/* Przejścia z celu strony: Witryny Caddy serwera i odwiedziny domeny. */
export function witrynyLinkiCelu(c) {
  if (c.typ !== "https") return [];
  return [
    kolejnoscSerwerow().includes(c.serwer) ? { id: "witryny-caddy", label: "Witryny Caddy", href: adresObszaru(c.serwer, "witryny") } : null,
    WITRYNY_LINKI_HOST.test(c.host || "") ? { id: "odwiedziny", label: "Odwiedziny domeny", href: adresOdwiedzin("przeglad", { witryna: c.host.toLowerCase() }) } : null,
  ].filter(Boolean);
}

/* „Sprawdź teraz”: serwer sprawdzający jak w cyklu (cel sprawdza z zewnątrz drugi serwer, a dopiero bez niego serwer, który obsługuje cel). */
function witrynyLinkiSerwerSprawdzajacy(c) {
  const dostepne = kolejnoscSerwerow().filter((n) => { const ctx = kontekstSerwera(n); return !ctx.niedostepny && !ctx.wylaczony; });
  return dostepne.find((n) => n !== c.serwer) || dostepne.find((n) => n === c.serwer) || null;
}

export function witrynyLinkiAkcjaTeraz(e) {
  const serwer = witrynyLinkiSerwerSprawdzajacy(e.cel);
  const klucz = "strony|teraz|" + e.id;
  const w = wpisZarzadzania(klucz);
  const powod = app.tryb !== "na-zywo" ? "Sprawdzenie wymaga połączenia z usługą diagnostyki." : (!serwer ? "Żaden serwer nie odpowiada, więc nie ma kto sprawdzić tej pozycji." : (w.trwa ? "Sprawdzenie już trwa." : null));
  return { powod, wpis: w, uruchom: () => { pobierzOdczytZarzadzania(serwer, WITRYNY_LINKI_ODCZYT_STRONY, { id: e.id }, klucz); odswiezWidok(); } };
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

/* Adres strony odwiedzonej w wizycie (null dla ścieżki zamaskowanej). */
export function witrynyLinkiKrokWizyty(w, sciezka) {
  return witrynyLinkiAdresKroku(w, sciezka);
}

/* Przejścia z wizyty: wszystkie wizyty z tego adresu, odwiedziny witryny i sama witryna. */
export function witrynyLinkiWizyty(w) {
  const ip = typeof w.ip === "string" && w.ip ? w.ip : null;
  const witryna = typeof w.witryna === "string" && WITRYNY_LINKI_HOST.test(w.witryna) ? w.witryna.toLowerCase() : null;
  return [
    ip ? { id: "ip", label: "Wizyty z adresu", href: adresOdwiedzin("wizyty", { ip, okres: "90", kto: "wszyscy", grupa: "wszystkie" }) } : null,
    witryna ? { id: "witryna", label: "Odwiedziny witryny", href: adresOdwiedzin("przeglad", { witryna }) } : null,
    witryna ? { id: "strona", label: "Otwórz witrynę", href: "https://" + witryna + "/", external: true } : null,
  ].filter(Boolean);
}
