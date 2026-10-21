import { app } from "../../wspolne/stale.js";
import { bajty, dataGodzina, ilosc, liczba, liczbaLub, pobierz, tablica, tekstLub, wiekOd } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { drugaLinia, linkWiersza, tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, adresPlikow, adresSesji, sciezkaPoprawna, segment } from "../../wspolne/trasy.js";
import { adresTerminala } from "../terminal/terminal.js";
import { plakietka } from "../plakietka/plakietka.js";
import { tabelaStopniowa } from "../lista-stopniowa/lista-stopniowa.js";
import { filtrListy, filtry, pasujeDoTekstu, wartoscWymiaru, zmienFiltr } from "../filtry/filtry.js";
import { kartaSkrotu } from "../naglowek-strony/naglowek-strony.js";
import { blok } from "../blok/blok.js";
import { linkStrzalka } from "../link-strzalka/link-strzalka.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { niemozliwoscWKomorce, przyciskAkcji } from "../przycisk/przycisk.js";
import { notatkaNapraw } from "../../wspolne/dla-obszarow.js";
import { podsumowaniePorzadku } from "../procesy/procesy.js";
import { plakietkaStanuSesji } from "../uslugi/uslugi.js";
import { pobierzOdczytZarzadzania, wpisZarzadzania } from "../../wspolne/zarzadzanie.js";
import { kolejnoscSerwerow, kontekstSerwera, wylaczony } from "../../wspolne/serwery.js";
import { faktySzczegolow, sekcjaSzczegolow, szkieletSzczegolow } from "../szczegoly/szczegoly.js";
import { panelAkcji } from "../panel-akcji/panel-akcji.js";
import { przyciskKopiuj } from "../poczta/poczta.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";
import { wykonajNaprawe, zaznaczanie } from "../zaznaczanie-hurtowe/zaznaczanie-hurtowe.js";

/* ---------- Sesje Claude: procesy ze stanu i sesje zapisane z odczytu „sesje-claude” wszystkich serwerów, przebieg, opis, przejęcie (przedrostek klas „sesje-claude-”) ---------- */
export const ODCZYT_SESJI_CLAUDE = "sesje-claude";

const ODSWIEZANIE_SESJI_CLAUDE_MS = 60000;

const AKCJA_USUN_SESJE = "usun-sesje-claude";

export const AKCJA_ZAKONCZ_SESJE = "zakoncz-sesje-claude";

export const RODZAJE_SESJI_CLAUDE = {
  "wlasciciel-aplikacja": { tekst: "Aplikacja Claude", opis: "Sesja właściciela otwarta w aplikacji Claude na komputerze i połączona z serwerem przez SSH." },
  "wlasciciel-terminal": { tekst: "Terminal", opis: "Sesja właściciela uruchomiona poleceniem claude w terminalu serwera." },
  podagent: { tekst: "Podagent", opis: "Pomocnik uruchomiony przez inną sesję do części jej pracy." },
  asystent: { tekst: "Asystent diagnostyki", opis: "Rozmowa asystenta tej strony." },
  aplikacja: { tekst: "Code CLI aplikacji", opis: "Code CLI uruchomiony przez aplikację Danaco (np. Nexus) dla jej użytkowników." },
  inne: { tekst: "Inne", opis: "Inne uruchomienie Claude Code, np. program korzystający z SDK." },
};

const RODZAJ_Z_DAWNEGO_POLA = { podagent: "podagent", nexus: "aplikacja" };

const STANY_SESJI_NA_LISCIE = {
  aktywna: { poziom: "ok", tekst: "Aktywna" },
  bezczynna: { poziom: "neutralna", tekst: "Bezczynna" },
  zapisana: { poziom: "info", tekst: "Zapisana", opis: "Proces sesji nie działa. Rozmowa jest zapisana na dysku: można ją przejrzeć, wznowić albo usunąć do kosza." },
  osierocona: { poziom: "uwaga", tekst: "Osierocona", opis: "Proces działa, ale stracił terminal albo połączenie SSH. Zamknij go albo przejmij rozmowę." },
  urwana: { poziom: "uwaga", tekst: "Urwana", opis: "Sesja była aktywna, a jej proces już nie działa. Rozmowę można przejąć." },
  limit: { poziom: "uwaga", tekst: "Przerwana limitem", opis: "Ostatnia odpowiedź to błąd limitu konta modelu. Przejmij, żeby wznowić na koncie terminala." },
  token: { poziom: "krytyczne", tekst: "Błąd uwierzytelnienia", opis: "Konto modelu odrzuciło token. Sprawdź obszar Uwierzytelnienia, potem przejmij rozmowę." },
};
/* Rozmowa urwana nie z woli użytkownika: „Przejmij” i „Kopiuj” na liście. */
const STANY_DO_ODZYSKANIA = ["osierocona", "urwana", "limit", "token"];

const ROLE_PRZEBIEGU = { pytanie: "Pytanie", odpowiedz: "Odpowiedź", narzedzie: "Narzędzie", wynik: "Wynik narzędzia", zdarzenie: "Zdarzenie" };

Object.assign(OPISY.kolumny.sesje, {
  sesja: "Tytuł sesji (nazwa nadana w aplikacji, cel z opisu sesji albo pierwsze pytanie), a pod nim cel i katalog projektu. Tytuł prowadzi do szczegółów: opisu, przebiegu rozmowy i poleceń przejęcia.",
  stan: "Aktywna: proces sesji działa i niedawno pracował. Bezczynna: proces działa, ale sesja czeka na użytkownika. Zapisana: procesu nie ma, rozmowa leży na dysku. Osierocona, urwana, przerwana limitem, błąd uwierzytelnienia: można przejąć.",
  rodzaj: "Skąd jest sesja: aplikacja Claude albo terminal właściciela, podagent innej sesji, asystent diagnostyki, Code CLI aplikacji (z miejscem projektu) albo inne uruchomienie.",
  konto: "Konto systemowe, na którym działa albo zapisała się sesja.",
  serwer: "Serwer, na którym jest sesja.",
  aktywnosc: "Kiedy sesja ostatnio coś zapisała albo zrobiła.",
  rozmiar: "Ile miejsca na dysku zajmują katalog sesji i transkrypt rozmowy.",
  pamiec: "Ile pamięci RAM zajmuje proces działającej sesji razem z programami, które uruchomiła.",
  akcja: "Katalog otwiera pliki sesji w eksploratorze. Zakończ kończy proces sesji (sesja w użyciu ma w oknie wysokie ryzyko). Usuń przenosi zapisaną sesję do kosza.",
});

Object.assign(OPISY.kolumny.katalogiSesji, {
  dzialajace: "Ile sesji tego konta ma teraz działający proces.",
  rozmiar: "Ile miejsca zajmują zapisane sesje tego konta.",
});

OPISY.sesjeClaude = { przyciski: {
  katalogSesji: "Otwiera katalog sesji w eksploratorze plików (opis, notatki robocze, transkrypt).",
  katalogProjektu: "Otwiera w eksploratorze plików katalog, w którym sesja pracowała.",
  usunSesje: "Przenosi katalog sesji i transkrypt rozmowy do kosza serwera. Tylko dla sesji, której proces nie działa. Wymaga potwierdzenia.",
  zakonczSesje: "Kończy proces sesji: najpierw prośba o zakończenie, po 10 sekundach zakończenie siłą. Rozmowa zostaje zapisana. Sesja w użyciu ma w oknie wysokie ryzyko, bo zakończenie przerwie trwającą w niej pracę.",
  pokazOpis: "Pobiera opis sesji (README.md z katalogu sesji). Hasła i klucze są zasłonięte.",
  pokazPrzebieg: "Pobiera przebieg rozmowy: pytania, odpowiedzi i skrót wywołań narzędzi. Hasła i klucze są zasłonięte.",
  ponow: "Pobiera listę sesji z serwera jeszcze raz. Niczego nie zmienia na serwerze.",
} };

export function sesjeClaude(st) {
  return tablica(pobierz(st, "sesje", "claude")).filter((x) => x && typeof x === "object" && x.pid !== undefined);
}

export function nazwaSesji(x) {
  return typeof x.nazwa === "string" && x.nazwa ? x.nazwa : "Sesja bez nazwy · PID " + x.pid;
}

export function procesSesji(x) {
  return {
    pid: x.pid, start: x.start, nazwa: x.nazwa ? "sesja Claude " + x.nazwa : "sesja Claude (PID " + x.pid + ")", uzytkownik: x.konto, grupa: "sesja Claude",
    pamiec_b: x.pamiec_b, od: x.od, akcje: x.akcje, niemozliwe: x.niemozliwe, niemozliwe_rodzaj: x.niemozliwe_rodzaj, w_uzyciu: x.w_uzyciu, krytyczny: x.krytyczny, krytyczny_rodzaj: x.krytyczny_rodzaj, skutek: x.skutek, ryzyko: x.ryzyko, polecenie: null, powod: null,
  };
}

export function adresSesjiZapisanej(n, klucz) { return adresObszaru(n, "sesje") + "/" + segment(klucz); }

export function kluczListySesjiClaude(serwer) { return serwer + "|" + ODCZYT_SESJI_CLAUDE; }

/* Lista sesji zapisanych jest pobierana na żądanie z każdego serwera (obszar Sesje Claude) albo z jednego (szczegóły sesji). */
export function pobierzSesjeClaude(t) {
  if (!t || !app.sesja || app.tryb !== "na-zywo" || !app.adres) return;
  const naLiscie = t.widok === "obszar" && t.obszar === "sesje";
  if (!naLiscie && t.widok !== "sesja") return;
  const serwery = naLiscie ? kolejnoscSerwerow().filter((n) => !wylaczony(pobierz(app.stan, "serwery", n))) : [t.serwer];
  for (const serwer of serwery) {
    const w = wpisZarzadzania(kluczListySesjiClaude(serwer));
    if (!w.trwa && Date.now() - w.pobrano >= ODSWIEZANIE_SESJI_CLAUDE_MS) pobierzOdczytZarzadzania(serwer, ODCZYT_SESJI_CLAUDE, {}, kluczListySesjiClaude(serwer));
  }
}

export function listaSesjiZapisanych(serwer) {
  const w = app.zarzadzanie[kluczListySesjiClaude(serwer)];
  return w && w.dane ? tablica(w.dane.sesje).filter((s) => s && typeof s === "object" && typeof s.klucz === "string") : null;
}

/* Znaczniki i podpowiedzi szablonu README („<!-- … -->”, „(cel sesji - uzupełnia agent)”) nigdy nie trafiają na stronę. */
export function tekstSesjiClaude(x) {
  if (typeof x !== "string") return null;
  const t = x.trim();
  return !t || t.includes("<!--") || /^\(.*\)$/.test(t) ? null : t;
}

function stanWierszaSesji(p, z) {
  if (!p) {
    const przerwanie = z && z.przerwanie && typeof z.przerwanie === "object" ? z.przerwanie.rodzaj : null;
    if (przerwanie === "limit") return "limit";
    if (przerwanie === "uwierzytelnienie") return "token";
    return z && z.zapis_aktywnej === true ? "urwana" : "zapisana";
  }
  if (p.osierocona === true) return "osierocona";
  if (p.stan_sesji === "bezczynna" || p.stan_sesji === "aktywna") return p.stan_sesji;
  return p.w_uzyciu === true ? "aktywna" : "bezczynna";
}

export function wierszSesjiClaude(serwer, zapis, proces) {
  const kategoria = (proces && proces.kategoria) || (zapis && zapis.kategoria) || (proces && RODZAJ_Z_DAWNEGO_POLA[proces.rodzaj]) || "inne";
  const katalogProjektu = tekstSesjiClaude(zapis && zapis.katalog_projektu) || tekstSesjiClaude(proces && proces.katalog_roboczy);
  const aktywnosci = [zapis && zapis.ostatnia_aktywnosc, proces && proces.ostatnia_aktywnosc].filter((x) => typeof x === "string" && x).sort();
  const tytul = tekstSesjiClaude(zapis && zapis.tytul) || tekstSesjiClaude(proces && proces.nazwa) || tekstSesjiClaude(proces && proces.cel);
  return {
    serwer, zapis, proces, kategoria, katalogProjektu, tytul,
    klucz: serwer + "|" + (zapis ? "z:" + zapis.klucz : "p:" + proces.pid + ":" + proces.start),
    stan: stanWierszaSesji(proces, zapis),
    miejsce: tekstSesjiClaude((proces && proces.miejsce) || (zapis && zapis.miejsce)),
    konto: (zapis && zapis.konto) || (proces && proces.konto) || null,
    cel: tekstSesjiClaude(zapis && zapis.cel) || tekstSesjiClaude(proces && proces.cel),
    ostatnia: aktywnosci.length ? aktywnosci[aktywnosci.length - 1] : null,
    adres: zapis ? adresSesjiZapisanej(serwer, zapis.klucz) : adresSesji(serwer, proces),
  };
}

/* Wiersze wszystkich serwerów: sesja zapisana i jej działający proces (po identyfikatorze sesji) to jeden wiersz. */
export function wierszeSesjiClaude() {
  const wynik = [];
  for (const serwer of kolejnoscSerwerow()) {
    const st = kontekstSerwera(serwer).st;
    const procesy = st ? sesjeClaude(st) : [];
    const poId = new Map(procesy.filter((p) => typeof p.identyfikator === "string" && p.rodzaj !== "podagent").map((p) => [p.identyfikator, p]));
    const polaczone = new Set();
    for (const z of listaSesjiZapisanych(serwer) || []) {
      const p = z.identyfikator ? poId.get(z.identyfikator) || null : null;
      if (p) polaczone.add(p);
      wynik.push(wierszSesjiClaude(serwer, z, p));
    }
    for (const p of procesy) if (!polaczone.has(p)) wynik.push(wierszSesjiClaude(serwer, null, p));
  }
  const kolejnosc = { osierocona: 0, token: 1, limit: 2, urwana: 3, aktywna: 4, bezczynna: 5, zapisana: 6 };
  return wynik.sort((a, b) => kolejnosc[a.stan] - kolejnosc[b.stan] || String(b.ostatnia || "").localeCompare(String(a.ostatnia || "")));
}

export function plakietkaWierszaSesji(r) {
  if (r.proces && r.proces.stan_sesji && r.stan !== "osierocona") return plakietkaStanuSesji(r.proces.stan_sesji, r.proces.bezczynna_od_s);
  const s = STANY_SESJI_NA_LISCIE[r.stan];
  return plakietka(s.poziom, s.tekst, s.opis || OPISY.stanySesjiClaude[r.stan] || null);
}

export function tekstRodzajuSesji(r) {
  const rodzaj = RODZAJE_SESJI_CLAUDE[r.kategoria] || RODZAJE_SESJI_CLAUDE.inne;
  return rodzaj.tekst + (r.miejsce ? " · " + r.miejsce : "");
}

export function sciezkaRodzica(sciezka) {
  const i = sciezka.lastIndexOf("/");
  return i > 0 ? sciezka.slice(0, i) : "/";
}

function katalogPlikowSesji(z) {
  if (!z) return null;
  return tekstSesjiClaude(z.katalog_sesji) || (tablica(z.transkrypty).length ? sciezkaRodzica(String(z.transkrypty[0])) : null);
}

export function kontekstUsunSesje(r) {
  const z = r.zapis;
  return {
    serwer: r.serwer, akcja: AKCJA_USUN_SESJE, cel: { sesja: z.klucz }, kicker: "Sesje Claude", tytul: "Usunąć sesję do kosza?", przycisk: "Usuń do kosza",
    fakty: [["Serwer", r.serwer], ["Sesja", r.tytul || "bez tytułu"], ["Konto", tekstLub(z.konto, null)], ["Rozmiar", bajty(z.rozmiar_b)]],
    coSieStanie: ["Katalog sesji (opis, notatki robocze) i transkrypt rozmowy trafią do kosza serwera.", "Przed usunięciem usługa jeszcze raz sprawdzi, że proces sesji nie działa i że sesja niczego właśnie nie zapisuje."],
    ryzyko: { poziom: "niskie", powod: "Sesja nie działa, a pliki trafiają do kosza, z którego można je przywrócić." },
    cofniecie: "Tak, przed najbliższym czyszczeniem kosza: przywróć wpisy w eksploratorze plików (Kosz).", ostrzezenia: [],
  };
}

export function kontekstZakonczSesje(r) {
  const p = r.proces;
  const wUzyciu = p.w_uzyciu === true;
  return {
    serwer: r.serwer, akcja: AKCJA_ZAKONCZ_SESJE, cel: { pid: p.pid, start: p.start }, kicker: "Sesje Claude", tytul: wUzyciu ? "Zakończyć sesję w użyciu?" : "Zakończyć sesję?", przycisk: "Zakończ sesję",
    fakty: [["Serwer", r.serwer], ["Sesja", r.tytul || "bez tytułu"], ["Konto", tekstLub(p.konto, null)], ["PID", String(p.pid)], ["Katalog roboczy", tekstLub(p.katalog_roboczy, null)]],
    coSieStanie: ["Proces sesji dostanie prośbę o zakończenie, a jeśli nie zareaguje w ciągu 10 sekund, zostanie zakończony siłą.", "Rozmowa zostaje zapisana na dysku i można ją wznowić."],
    ryzyko: wUzyciu ? { poziom: "wysokie", powod: "W sesji właśnie trwa praca; zakończenie ją przerwie." } : { poziom: "srednie", powod: "Sesja czeka na użytkownika; zakończenie przerwie tylko jej oczekiwanie." },
    cofniecie: "Częściowo: proces się zakończy, ale rozmowę można wznowić poleceniem claude --resume.",
    ostrzezenia: wUzyciu ? ["Sesja jest w użyciu: w ostatnich minutach trwała w niej praca, a zakończenie ją przerwie."] : [],
  };
}

export function przyciskiSesjiClaude(r, opcje) {
  const o = opcje || {};
  const ctx = kontekstSerwera(r.serwer);
  const lista = [];
  const katalog = katalogPlikowSesji(r.zapis);
  if (katalog && !o.bezKatalogu) {
    lista.push(h("a", {
      klasa: ["przycisk tabela-przycisk", "przycisk-obrys", !o.duze && "przycisk-maly"], href: adresPlikow(r.serwer, katalog), tabindex: o.duze ? null : "-1",
      klucz: "sesje-claude|" + r.klucz + "|katalog", opis: OPISY.sesjeClaude.przyciski.katalogSesji, "aria-label": "Otwórz katalog sesji " + (r.tytul || "bez tytułu"),
    }, ikona("katalog"), "Katalog"));
  }
  if (r.proces && tablica(r.proces.akcje).includes(AKCJA_ZAKONCZ_SESJE)) {
    lista.push(przyciskAkcji({
      klucz: "sesje-claude|" + r.klucz + "|zakoncz", tekst: o.duze ? "Zakończ sesję" : "Zakończ", maly: !o.duze, wSiatce: !o.duze, wariant: o.duze ? "przycisk-niebezpieczny" : null,
      dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: "Zakończ sesję " + (r.tytul || "bez tytułu") + ", PID " + r.proces.pid,
      opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.sesjeClaude.przyciski.zakonczSesje,
      dziala: () => otworzOknoAkcji(kontekstZakonczSesje(r)),
    }));
  } else if (r.proces) {
    lista.push(niemozliwoscWKomorce(r.proces, "sesje-claude|" + r.klucz + "|blokada"));
  } else if (r.zapis) {
    lista.push(przyciskAkcji({
      klucz: "sesje-claude|" + r.klucz + "|usun", tekst: o.duze ? "Usuń do kosza" : "Usuń", maly: !o.duze, wSiatce: !o.duze, wariant: o.duze ? "przycisk-niebezpieczny" : null,
      dostepna: !ctx.blokada, powodBlokady: ctx.blokada, etykietaDostepna: "Usuń do kosza sesję " + (r.tytul || "bez tytułu"),
      opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.sesjeClaude.przyciski.usunSesje,
      dziala: () => otworzOknoAkcji(kontekstUsunSesje(r)),
    }));
  }
  if (STANY_DO_ODZYSKANIA.includes(r.stan) && r.zapis && !o.bezPrzejecia) {
    const przejecie = poleceniaPrzejecia(r.zapis).find((x) => x.klucz === "przejmij");
    if (przejecie) {
      lista.unshift(h("a", {
        klasa: ["przycisk tabela-przycisk", !o.duze && "przycisk-maly"], href: adresTerminala(r.serwer, { katalog: przejecie.katalog, wstaw: przejecie.wstaw }), tabindex: o.duze ? null : "-1",
        klucz: "sesje-claude|" + r.klucz + "|przejmij", "aria-label": "Przejmij sesję " + (r.tytul || "bez tytułu") + " w terminalu",
        opis: "Otwiera terminal serwera " + r.serwer + " i wstawia polecenie przejęcia (" + przejecie.polecenie + ") bez wykonania; uruchamiasz je klawiszem Enter.",
      }, ikona("terminal"), "Przejmij"));
      lista.push(przyciskKopiuj(przejecie.polecenie, "sesje-claude|" + r.klucz + "|kopiuj", "Kopiuje do schowka polecenie przejęcia: " + przejecie.polecenie));
    }
  }
  return lista.length ? h("span", { klasa: "przycisk-grupa tabela-grupa-akcji", klucz: "sesje-claude|" + r.klucz + "|akcje" }, lista) : h("span", { klasa: "brak" }, "—");
}

/* ---------- Zaznaczanie hurtowe sesji: usunięcie zapisanych do kosza i zakończenie bezczynnych procesów sesji (sesje w użyciu tylko pojedynczo) ---------- */
function elementSesji(r) {
  const moznaUsunac = !r.proces && !!r.zapis;
  const moznaZakonczyc = !!(r.proces && tablica(r.proces.akcje).includes(AKCJA_ZAKONCZ_SESJE));
  return {
    id: r.klucz, etykieta: (r.tytul || "Sesja bez tytułu") + " · " + r.serwer + (r.konto ? " · " + r.konto : ""), dostepny: moznaUsunac || moznaZakonczyc,
    powod: "Tej sesji nie da się teraz ani usunąć, ani zakończyć.", dane: { r },
  };
}

export function akcjeHurtoweSesji() {
  return [
      {
        id: "usun", tekst: "Usuń do kosza", niszczaca: true, rownolegle: 3, tytul: "Usunąć zaznaczone sesje do kosza?", przycisk: "Usuń do kosza", pytanie: "Usunięcie sesji zapisanych",
        opis: "Przenosi katalogi i transkrypty zaznaczonych zapisanych sesji do kosza serwera. Dotyczy tylko sesji, których proces nie działa.", ryzyko: "niskie",
        coSieStanie: ["Katalog sesji i transkrypt rozmowy każdej sesji trafią do kosza serwera.", "Przed usunięciem usługa sprawdzi, że proces sesji nie działa i że sesja niczego nie zapisuje."],
        cofniecie: "Tak, przed najbliższym czyszczeniem kosza: przywróć wpisy w obszarze Kosz.",
        dostepnaDla: (el) => (!el.dane.r.proces && el.dane.r.zapis ? true : "Proces sesji działa — najpierw ją zakończ."),
        wykonaj: (el) => wykonajNaprawe(el.dane.r.serwer, AKCJA_USUN_SESJE, { sesja: el.dane.r.zapis.klucz }),
      },
      {
        id: "zakoncz", tekst: "Zakończ", niszczaca: true, rownolegle: 4, tytul: "Zakończyć zaznaczone sesje?", przycisk: "Zakończ sesje", pytanie: "Zakończenie procesów sesji",
        opis: "Kończy procesy zaznaczonych sesji (prośba o zamknięcie, po 10 s siłą); rozmowy zostają zapisane i można je wznowić. Sesje w użyciu są pomijane.", ryzyko: "srednie",
        coSieStanie: ["Proces każdej sesji dostanie prośbę o zakończenie, a po 10 sekundach — jeśli nadal działa — zostanie zakończony siłą.", "Rozmowy zostają zapisane na dysku i można je wznowić."],
        cofniecie: "Częściowo: proces się zakończy, a rozmowę wznawia się z karty sesji (Przejmij sesję).",
        dostepnaDla: (el) => {
          const p = el.dane.r.proces;
          if (!p || !tablica(p.akcje).includes(AKCJA_ZAKONCZ_SESJE)) return "Proces tej sesji nie działa albo nie da się go zakończyć.";
          return p.w_uzyciu === true ? "Sesja w użyciu — zakończ ją pojedynczo, z opisem skutku." : true;
        },
        wykonaj: (el) => wykonajNaprawe(el.dane.r.serwer, AKCJA_ZAKONCZ_SESJE, { pid: el.dane.r.proces.pid, start: el.dane.r.proces.start }),
      },
  ];
}

function zaznaczanieSesji(elementy) {
  return zaznaczanie("sesje-claude|zh", { etykieta: "sesje Claude", elementy, akcje: akcjeHurtoweSesji() });
}

function wierszTabeliSesji(r) {
  const z = r.zapis;
  const opisDrugiej = [r.cel, r.katalogProjektu ? "Katalog projektu: " + r.katalogProjektu : null].filter(Boolean).join(" ");
  return {
    klucz: r.klucz,
    komorki: {
      nazwa: { tresc: [
        linkWiersza(r.tytul || "Sesja bez tytułu", r.adres, r.tytul ? null : "Sesja nie ma tytułu ani uzupełnionego opisu."),
        r.cel ? (r.cel !== r.tytul ? drugaLinia(r.cel, false, opisDrugiej) : null) : drugaLinia("bez opisu", false, "Sesja nie uzupełniła celu w swoim opisie (README.md)."),
        r.katalogProjektu ? drugaLinia(r.katalogProjektu, true, "Katalog projektu: " + r.katalogProjektu) : null,
      ] },
      stan: { tresc: plakietkaWierszaSesji(r) },
      rodzaj: { tresc: tekstRodzajuSesji(r), opis: (RODZAJE_SESJI_CLAUDE[r.kategoria] || RODZAJE_SESJI_CLAUDE.inne).opis },
      konto: r.konto,
      serwer: r.serwer,
      aktywnosc: { tresc: r.ostatnia ? (wiekOd(r.ostatnia) || "chwilę") + " temu" : h("span", { klasa: "brak" }, "brak śladów"), opis: r.ostatnia ? "Ostatnia aktywność: " + dataGodzina(r.ostatnia) + "." : "Sesja nie zostawiła na dysku śladów pracy." },
      rozmiar: z ? { tresc: bajty(z.rozmiar_b) || "—", opis: z.rozmiar_pelny === false ? "Policzono tylko część plików (bardzo dużo wpisów)." : null } : null,
      pamiec: r.proces ? bajty(r.proces.pamiec_b) : null,
      akcja: przyciskiSesjiClaude(r),
    },
  };
}

function wymiaryListySesji(wiersze) {
  const opcje = (pole, etykietaWszystkich, nazwa, opis) => {
    const liczby = new Map();
    for (const r of wiersze) liczby.set(r[pole] || "brak", (liczby.get(r[pole] || "brak") || 0) + 1);
    return [{ wartosc: "wszystkie", tekst: etykietaWszystkich, liczba: wiersze.length }]
      .concat([...liczby.entries()].sort((a, b) => nazwa(a[0]).localeCompare(nazwa(b[0]))).map(([w, n]) => ({ wartosc: w, tekst: nazwa(w), liczba: n, opis: opis ? opis(w) : null })));
  };
  return [
    { pole: "serwer", etykieta: "Filtr według serwera", opcje: opcje("serwer", "Wszystkie serwery", (w) => w) },
    { pole: "konto", etykieta: "Filtr według konta", opcje: opcje("konto", "Wszystkie konta", (w) => (w === "brak" ? "Konto nieznane" : w)) },
    { pole: "rodzaj", etykieta: "Filtr według rodzaju", opcje: opcje("kategoria", "Każdy rodzaj", (w) => (RODZAJE_SESJI_CLAUDE[w] || RODZAJE_SESJI_CLAUDE.inne).tekst, (w) => (RODZAJE_SESJI_CLAUDE[w] || RODZAJE_SESJI_CLAUDE.inne).opis) },
  ];
}

function zgodnyZFiltremSesji(r, f) {
  const wymiar = (pole) => wartoscWymiaru(f, pole);
  return (f.grupa === "wszystkie" || r.stan === f.grupa)
    && (wymiar("serwer") === "wszystkie" || r.serwer === wymiar("serwer"))
    && (wymiar("konto") === "wszystkie" || (r.konto || "brak") === wymiar("konto"))
    && (wymiar("rodzaj") === "wszystkie" || r.kategoria === wymiar("rodzaj"))
    && pasujeDoTekstu([r.tytul, r.cel, r.katalogProjektu, r.zapis && r.zapis.katalog_sesji, r.zapis && r.zapis.identyfikator, r.konto, r.serwer, r.miejsce].filter(Boolean).join(" "), f.tekst);
}

function stanPobieraniaSesji() {
  if (app.tryb !== "na-zywo") return { komunikat: pustyKomunikat("Sesje zapisane na dysku są widoczne, gdy strona ma połączenie z usługą diagnostyki. Poniżej tylko działające procesy sesji.", "info") };
  if (!app.sesja) return { komunikat: pustyKomunikat("Zaloguj się, żeby zobaczyć sesje zapisane na dysku. Poniżej tylko działające procesy sesji.", "info") };
  const serwery = kolejnoscSerwerow().filter((n) => !wylaczony(pobierz(app.stan, "serwery", n)));
  const wpisy = serwery.map((n) => [n, app.zarzadzanie[kluczListySesjiClaude(n)]]);
  const ladowanie = wpisy.filter(([, w]) => !w || (!w.dane && !w.blad)).map(([n]) => n);
  const bledy = wpisy.filter(([, w]) => w && w.blad).map(([n, w]) => n + ": " + w.blad);
  const ponow = h("button", {
    type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", klucz: "sesje-claude|ponow", opis: OPISY.sesjeClaude.przyciski.ponow,
    onclick: () => { for (const [n] of wpisy) wpisZarzadzania(kluczListySesjiClaude(n)).pobrano = 0; odswiezWidok(); },
  }, "Spróbuj ponownie");
  return {
    komunikat: [
      ladowanie.length ? h("p", { klasa: "ladowanie", rola: "status", klucz: "sesje-claude|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram sesje zapisane na dysku (" + ladowanie.join(", ") + ")…") : null,
      bledy.length ? komunikat("uwaga", "Nie udało się pobrać sesji zapisanych — " + bledy.join("; "), ponow) : null,
    ],
  };
}

export function ocenaObszaruSesje(ctx) {
  const s0 = pobierz(ctx.st, "sesje");
  if (!s0 || typeof s0 !== "object" || s0.dostepne === false) return { poziom: "neutralna", fakt: "Brak danych o sesjach" };
  const lista = sesjeClaude(ctx.st);
  const razem = lista.reduce((a, x) => a + liczbaLub(x.pamiec_b, 0), 0);
  return { poziom: "info", fakt: lista.length ? ilosc(lista.length, "sesja", "sesje", "sesji") + ", " + (bajty(razem) || "—") + " pamięci" : "Brak otwartych sesji" };
}

function tabelaKontSesji(ctx, zapisane) {
  if (zapisane) {
    const procesy = sesjeClaude(ctx.st).filter((x) => x.rodzaj !== "podagent");
    const konta = tablica(pobierz(app.zarzadzanie[kluczListySesjiClaude(ctx.nazwa)], "dane", "konta")).filter((k) => k && typeof k === "object");
    return tabela({
      id: "tabela-katalogi-sesji", rejestr: "katalogiSesji", etykieta: "Zapisane sesje według kont",
      kolumny: [{ id: "konto", naglowek: "Konto", glowna: true }, { id: "dzialajace", naglowek: "Działające", liczba: true }, { id: "razem", naglowek: "Zapisane", liczba: true }, { id: "rozmiar", naglowek: "Na dysku", liczba: true, priorytet: 2 }, { id: "ostatnia", naglowek: "Ostatnia aktywność", priorytet: 2 }],
      wiersze: konta.map((k) => ({ klucz: String(k.konto), komorki: {
        konto: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, tekstLub(k.konto, "—")) }, dzialajace: liczba(procesy.filter((p) => p.konto === k.konto).length, 0), razem: liczba(k.sesje, 0), rozmiar: bajty(k.rozmiar_b),
        ostatnia: { tresc: wiekOd(k.ostatnia_aktywnosc) ? wiekOd(k.ostatnia_aktywnosc) + " temu" : null, opis: k.ostatnia_aktywnosc ? "Ostatnia aktywność: " + dataGodzina(k.ostatnia_aktywnosc) + "." : null },
      } })),
      pusty: "Na tym serwerze nie ma zapisanych sesji.",
    });
  }
  const katalogi = tablica(pobierz(ctx.st, "sesje", "katalogi")).filter((k) => k && typeof k === "object");
  return katalogi.length ? tabela({
    id: "tabela-katalogi-sesji", rejestr: "katalogiSesji", etykieta: "Zapisane sesje według kont",
    kolumny: [{ id: "konto", naglowek: "Konto", glowna: true }, { id: "aktywne", naglowek: "Aktywne", liczba: true }, { id: "razem", naglowek: "Zapisane", liczba: true }, { id: "ostatnia", naglowek: "Ostatnia aktywność", priorytet: 2 }],
    wiersze: katalogi.map((k) => ({ klucz: String(k.konto), komorki: { konto: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, tekstLub(k.konto, "—")) }, aktywne: liczba(k.aktywne, 0), razem: liczba(k.razem, 0), ostatnia: { tresc: wiekOd(k.ostatnia_aktywnosc) ? wiekOd(k.ostatnia_aktywnosc) + " temu" : null, opis: k.ostatnia_aktywnosc ? "Ostatnia aktywność: " + dataGodzina(k.ostatnia_aktywnosc) + "." : null } } })),
  }) : null;
}

export function trescSesje(ctx) {
  const s0 = pobierz(ctx.st, "sesje");
  if (!s0 || typeof s0 !== "object" || s0.dostepne === false) return { statystyki: [], tresc: [komunikat("uwaga", "Nie udało się odczytać: " + tekstLub(s0 && s0.powod, "brak danych o sesjach").replace(/\.$/, "") + ".")] };
  const procesy = sesjeClaude(ctx.st);
  const glowne = procesy.filter((x) => x.rodzaj !== "podagent");
  const razem = procesy.reduce((a, x) => a + liczbaLub(x.pamiec_b, 0), 0);
  const zapisane = listaSesjiZapisanych(ctx.nazwa);
  const klucz = "sesje-claude";
  const listy = ["tabela-sesje"];
  const f = filtrListy(klucz);
  if (!f.serwer) f.serwer = ctx.nazwa;
  const wszystkie = wierszeSesjiClaude();
  const widoczne = wszystkie.filter((r) => zgodnyZFiltremSesji(r, f));
  const naSerwerze = wszystkie.filter((r) => r.serwer === ctx.nazwa);
  const elementySesji = widoczne.map(elementSesji);
  const zs = zaznaczanieSesji(elementySesji);
  const wyczysc = h("button", {
    type: "button", klasa: "link-strzalka", opis: OPISY.przyciski.wyczyscFiltr,
    onclick: () => zmienFiltr(klucz, listy, { grupa: "wszystkie", tekst: "", serwer: "wszystkie", konto: "wszystkie", rodzaj: "wszystkie" }),
  }, "Wyczyść filtr");
  return {
    statystyki: [
      { etykieta: "Działające sesje", wartosc: String(glowne.length), kontekst: "procesy Claude na tym serwerze" },
      { etykieta: "Bezczynne", wartosc: String(glowne.filter((x) => x.stan_sesji === "bezczynna").length), kontekst: "proces działa, sesja czeka", opis: OPISY.stanySesjiClaude.bezczynna },
      { etykieta: "W użyciu", wartosc: String(procesy.filter((x) => x.w_uzyciu === true).length), opis: "Sesje, w których niedawno trwała praca. Zakończenie takiej sesji przerwie trwającą w niej pracę, więc okno pokazuje wysokie ryzyko." },
      { etykieta: "Do odzyskania", wartosc: String(wszystkie.filter((r) => STANY_DO_ODZYSKANIA.includes(r.stan)).length), kontekst: "urwane, osierocone, limit, token" },
      { etykieta: "Zapisane na dysku", wartosc: zapisane ? String(zapisane.length) : "—", kontekst: zapisane ? bajty(zapisane.reduce((a, s) => a + liczbaLub(s.rozmiar_b, 0), 0)) : null, opis: "Sesje zapisane w katalogach sesji kont i w katalogach konfiguracji Claude wszystkich kont tego serwera." },
      { etykieta: "Pamięć razem", wartosc: bajty(razem), slowna: true, opis: OPISY.kolumny.sesje.pamiec },
      ...(podsumowaniePorzadku(ctx.st) ? [{
        etykieta: "Pozostałości po sesjach", wartosc: String(podsumowaniePorzadku(ctx.st).grupy), kontekst: "grupy procesów bez sesji", opis: OPISY.stanyGrup.pozostalosc,
        adres: adresObszaru(ctx.nazwa, "procesy"), plakietka: podsumowaniePorzadku(ctx.st).grupy ? plakietka("uwaga", "Do zakończenia") : null,
      }] : []),
      { etykieta: "Podagenci", wartosc: String(procesy.filter((x) => x.rodzaj === "podagent").length), opis: OPISY.stany.rodzajSesji.podagent },
    ],
    tresc: [notatkaNapraw(ctx),
      blok({ klucz: "sesje", tytul: "Sesje Claude", klasaTytulu: "k-tytul-karty", link: { tekst: "Wszystkie sesje", adres: "#/sesje" }, podtytul: "Działające procesy Claude i sesje zapisane na dysku wszystkich kont. Tytuł sesji prowadzi do jej opisu, przebiegu rozmowy i poleceń przejęcia." },
        stanPobieraniaSesji().komunikat,
        filtry({
          klucz, listy, etykieta: "Stan sesji", szukaj: "Szukaj po tytule, celu albo ścieżce", wymiary: wymiaryListySesji(wszystkie),
          grupy: [
            { wartosc: "wszystkie", tekst: "Wszystkie", liczba: wszystkie.length },
            { wartosc: "aktywna", tekst: "Aktywne", liczba: wszystkie.filter((r) => r.stan === "aktywna").length, opis: OPISY.stanySesjiClaude.aktywna },
            { wartosc: "bezczynna", tekst: "Bezczynne", liczba: wszystkie.filter((r) => r.stan === "bezczynna").length, opis: OPISY.stanySesjiClaude.bezczynna },
            { wartosc: "zapisana", tekst: "Zapisane", liczba: wszystkie.filter((r) => r.stan === "zapisana").length, opis: STANY_SESJI_NA_LISCIE.zapisana.opis },
            ...STANY_DO_ODZYSKANIA.map((s) => ({ wartosc: s, tekst: STANY_SESJI_NA_LISCIE[s].tekst, liczba: wszystkie.filter((r) => r.stan === s).length, opis: STANY_SESJI_NA_LISCIE[s].opis }))
              .filter((g) => g.liczba > 0 || f.grupa === g.wartosc),
          ],
        }),
        zs.pasek(),
        h("div", { klucz: "lista|tabela-sesje", "data-lista": "tabela-sesje" }, tabelaStopniowa({
          id: "tabela-sesje", rejestr: "sesje", etykieta: "Sesje Claude Code", start: 15, krok: 30,
          kolumny: [
            zs.kolumna, { id: "nazwa", naglowek: "Sesja", glowna: true, opisRef: "kolumny.sesje.sesja" }, { id: "stan", naglowek: "Stan" }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 },
            { id: "aktywnosc", naglowek: "Ostatnia aktywność", priorytet: 2 }, { id: "konto", naglowek: "Konto", priorytet: 3 }, { id: "serwer", naglowek: "Serwer", priorytet: 4 },
            { id: "rozmiar", naglowek: "Na dysku", liczba: true, priorytet: 3 }, { id: "pamiec", naglowek: "Pamięć", liczba: true, priorytet: 4 }, { id: "akcja", naglowek: "Działanie", akcja: true },
          ],
          wiersze: widoczne.map((r, i) => { const w = wierszTabeliSesji(r); w.komorki.wybor = zs.komorka(elementySesji[i]); return w; }),
          pusty: wszystkie.length ? ["Żadna sesja nie pasuje do filtra. ", wyczysc] : (naSerwerze.length ? "Brak sesji." : "Na tym serwerze nie ma sesji Claude."),
        }))),
      blok({ klucz: "katalogi-sesji", tytul: "Zapisane sesje według kont", klasaTytulu: "k-tytul-karty", opis: "Sesje zapisane na dysku tego serwera, policzone według kont (katalogi sesji i transkrypty w katalogach konfiguracji Claude)." },
        tabelaKontSesji(ctx, zapisane)),
    ],
  };
}

/* ---------- Szczegóły sesji zapisanej: opis, przebieg rozmowy, przejęcie ---------- */
function kluczOdczytuSesji(serwer, odczyt, klucz) { return serwer + "|" + odczyt + "|" + klucz; }

function pobierzOpisSesji(serwer, klucz) {
  pobierzOdczytZarzadzania(serwer, "sesja-opis", { sesja: klucz }, kluczOdczytuSesji(serwer, "sesja-opis", klucz));
}

function pobierzPrzebiegSesji(serwer, klucz, parametry) {
  pobierzOdczytZarzadzania(serwer, "sesja-przebieg", Object.assign({ sesja: klucz }, parametry), kluczOdczytuSesji(serwer, "sesja-przebieg", klucz));
}

function cytujWPowloce(tekst) {
  return /^[A-Za-z0-9._\/@%+=:,-]+$/.test(tekst) ? tekst : "'" + tekst.replace(/'/g, "'\\''") + "'";
}

export function poleceniaPrzejecia(z) {
  const lista = [];
  const id = typeof z.identyfikator === "string" ? z.identyfikator : null;
  const nazwaKatalogu = z.katalog_sesji ? String(z.katalog_sesji).split("/").pop() : null;
  if (z.katalog_sesji && (id || nazwaKatalogu)) {
    const przejecie = "danaco-session-takeover " + (id ? id.slice(0, 8) : nazwaKatalogu) + " --uruchom";
    const katalog = z.katalog_projektu && sciezkaPoprawna(String(z.katalog_projektu)) ? String(z.katalog_projektu) : null;
    lista.push({ klucz: "przejmij", opis: "Przenosi sesję na konto terminala (gdy urwała się na limicie innego konta albo po zerwaniu połączenia) i od razu ją wznawia:", polecenie: przejecie, wstaw: przejecie, katalog });
  }
  if (id) lista.push({ klucz: "wznow", opis: "Wznawia rozmowę w katalogu projektu:", polecenie: (z.katalog_projektu ? "cd " + cytujWPowloce(String(z.katalog_projektu)) + " && " : "") + "claude --resume " + id });
  return lista;
}

function sekcjaPrzejecia(r) {
  const polecenia = poleceniaPrzejecia(r.zapis);
  if (!polecenia.length) return sekcjaSzczegolow("przejecie", "Przejmij sesję", h("p", null, "Tej sesji nie da się wznowić: nie ma zapisanego identyfikatora rozmowy."));
  return sekcjaSzczegolow("przejecie", "Przejmij sesję",
    h("p", { klasa: "k-maly" }, "Polecenia do wpisania w terminalu serwera " + r.serwer + " (strona ich nie uruchamia)."),
    polecenia.map((p) => h("div", { klucz: "przejecie|" + p.klucz },
      h("p", { klasa: "k-maly" }, p.opis),
      h("div", { klasa: "sesje-claude-polecenie" }, h("code", null, p.polecenie), przyciskKopiuj(p.polecenie, "sesje-claude|kopiuj|" + p.klucz, "Kopiuje polecenie do schowka."),
        p.wstaw ? h("a", {
          klasa: "przycisk przycisk-maly przycisk-obrys", href: adresTerminala(r.serwer, { katalog: p.katalog, wstaw: p.wstaw }), klucz: "sesje-claude|terminal|" + p.klucz,
          opis: "Otwiera terminal serwera " + r.serwer + (p.katalog ? " w katalogu projektu" : "") + " i wstawia to polecenie bez wykonania; uruchamiasz je klawiszem Enter.",
        }, ikona("terminal"), "Przejmij w terminalu") : null))));
}

function sekcjaOpisuSesji(r) {
  const z = r.zapis;
  const w = wpisZarzadzania(kluczOdczytuSesji(r.serwer, "sesja-opis", z.klucz));
  let tresc;
  if (!z.katalog_sesji) tresc = h("p", { klasa: "przyciszone" }, "Ta sesja nie ma katalogu sesji, więc nie ma też opisu.");
  else if (w.dane) tresc = w.dane.tekst ? h("pre", { klasa: "sesje-claude-opis", tabindex: "0", rola: "region", "aria-label": "Opis sesji", klucz: "sesje-claude|opis" }, w.dane.tekst) : h("p", { klasa: "przyciszone" }, "Opis sesji jest pusty.");
  else if (w.trwa) tresc = h("p", { klasa: "ladowanie", rola: "status", klucz: "sesje-claude|opis|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram opis sesji…");
  else {
    tresc = [w.blad ? komunikat("uwaga", w.blad) : null, h("button", {
      type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys", klucz: "sesje-claude|pokaz-opis", opis: OPISY.sesjeClaude.przyciski.pokazOpis,
      onclick: () => pobierzOpisSesji(r.serwer, z.klucz),
    }, "Pokaż opis")];
  }
  return sekcjaSzczegolow("opis-sesji", "Opis sesji (README.md)", tresc);
}

function wpisPrzebiegu(w, i) {
  const rola = ROLE_PRZEBIEGU[w.rola] ? w.rola : "zdarzenie";
  return h("li", { klasa: ["sesje-claude-wpis", "sesje-claude-wpis-" + rola, w.blad && "sesje-claude-wpis-blad"], klucz: "sesje-claude|wpis|" + i },
    h("p", { klasa: "sesje-claude-wpis-naglowek" },
      h("span", { klasa: "sesje-claude-rola" }, ROLE_PRZEBIEGU[rola] + (w.nazwa ? ": " + w.nazwa : "")),
      w.podagent ? h("span", { klasa: "plakietka-rola tabela-pigulka-roli", opis: OPISY.stany.rodzajSesji.podagent }, "podagent") : null,
      w.blad ? plakietka("uwaga", "Błąd") : null,
      w.czas ? h("time", { datetime: w.czas, klasa: "przyciszone" }, dataGodzina(w.czas)) : null),
    w.tekst ? h("p", { klasa: "sesje-claude-wpis-tekst" }, w.tekst) : null,
    w.skrocono ? h("p", { klasa: "k-maly przyciszone" }, "Skrócono — pełna treść jest w transkrypcie.") : null);
}

function sekcjaPrzebieguSesji(r) {
  const z = r.zapis;
  const w = wpisZarzadzania(kluczOdczytuSesji(r.serwer, "sesja-przebieg", z.klucz));
  const d = w.dane;
  const nawigacja = (przyciski) => h("div", { klasa: "sesje-claude-nawigacja", rola: "group", "aria-label": "Strony przebiegu rozmowy", klucz: "sesje-claude|nawigacja" }, przyciski);
  const przycisk = (kluczPrzycisku, tekst, parametry, dostepny, opis) => h("button", {
    type: "button", klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", klucz: "sesje-claude|" + kluczPrzycisku, "aria-disabled": dostepny && !w.trwa ? null : "true", opis,
    onclick: () => { if (dostepny && !w.trwa) pobierzPrzebiegSesji(r.serwer, z.klucz, parametry); },
  }, tekst);
  if (!tablica(z.transkrypty).length && !z.katalog_sesji) return sekcjaSzczegolow("przebieg", "Przebieg rozmowy", h("p", { klasa: "przyciszone" }, "Ta sesja nie ma zapisanego przebiegu."));
  if (!d) {
    return sekcjaSzczegolow("przebieg", "Przebieg rozmowy",
      w.blad ? komunikat("uwaga", w.blad) : null,
      w.trwa ? h("p", { klasa: "ladowanie", rola: "status", klucz: "sesje-claude|przebieg|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram przebieg rozmowy…")
        : nawigacja([
          przycisk("pokaz-przebieg", "Pokaż najnowsze", { kierunek: "wstecz" }, true, OPISY.sesjeClaude.przyciski.pokazPrzebieg),
          przycisk("pokaz-poczatek", "Pokaż od początku", {}, true, OPISY.sesjeClaude.przyciski.pokazPrzebieg),
        ]));
  }
  const wpisy = tablica(d.wpisy).filter((x) => x && typeof x === "object");
  return sekcjaSzczegolow("przebieg", "Przebieg rozmowy",
    w.blad ? komunikat("uwaga", w.blad + " Pokazuję poprzednią stronę.") : null,
    nawigacja([
      przycisk("wczesniej", "Wcześniejsze", { kierunek: "wstecz", od: d.poczatek }, d.jest_wczesniej === true, "Pokazuje wpisy sprzed tej strony."),
      przycisk("dalej", "Dalsze", { kierunek: "dalej", od: d.koniec }, d.jest_dalej === true, "Pokazuje wpisy po tej stronie."),
      przycisk("poczatek", "Od początku", {}, d.jest_wczesniej === true, "Wraca do początku rozmowy."),
      przycisk("najnowsze", "Najnowsze", { kierunek: "wstecz" }, d.jest_dalej === true, "Przechodzi do najnowszych wpisów."),
      h("span", { klasa: "k-maly przyciszone", rola: "status", klucz: "sesje-claude|pozycja" }, w.trwa ? "Pobieram…" : "Transkrypt " + (bajty(d.rozmiar_b) || "—") + (Number.isFinite(d.rozmiar_b) && d.rozmiar_b > 0 ? ", pozycja " + Math.round((liczbaLub(d.poczatek, 0) / d.rozmiar_b) * 100) + "%" : "")),
    ]),
    wpisy.length ? h("ol", { klasa: "sesje-claude-przebieg", "aria-label": "Przebieg rozmowy", klucz: "sesje-claude|przebieg" }, wpisy.map(wpisPrzebiegu))
      : h("p", { klasa: "przyciszone" }, "W tym fragmencie nie ma pytań ani odpowiedzi."),
    h("p", { klasa: "k-maly" }, "Wywołania narzędzi są pokazane skrótowo, długie wyniki skrócone, a hasła i klucze zasłonięte znakami •••."));
}

export function widokSesjiZapisanej(t, ctx) {
  const zapisane = listaSesjiZapisanych(t.serwer);
  const kicker = "Sesja Claude";
  if (!zapisane) {
    const w = app.zarzadzanie[kluczListySesjiClaude(t.serwer)];
    const uwaga = app.tryb !== "na-zywo" || !app.sesja ? komunikat("info", "Szczegóły sesji zapisanej są dostępne, gdy strona ma połączenie z usługą diagnostyki i jesteś zalogowany.")
      : (w && w.blad ? komunikat("uwaga", w.blad) : h("p", { klasa: "ladowanie", rola: "status", klucz: "sesje-claude|szczegoly|ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram sesje zapisane…"));
    return szkieletSzczegolow(t, { ctx, kicker, h1: "Sesja", lead: null, uwaga, sekcje: [] });
  }
  const z = zapisane.find((s) => s.klucz === t.id);
  if (!z) return szkieletSzczegolow(t, { ctx, kicker, h1: "Sesja", lead: null, uwaga: komunikat("info", "Tej sesji nie ma już na serwerze — mogła zostać usunięta.", linkStrzalka("Wróć do listy sesji", adresObszaru(t.serwer, "sesje"))), sekcje: [] });
  const proces = sesjeClaude(ctx.st || {}).find((p) => p.rodzaj !== "podagent" && z.identyfikator && p.identyfikator === z.identyfikator) || null;
  const r = wierszSesjiClaude(t.serwer, z, proces);
  const rodzaj = RODZAJE_SESJI_CLAUDE[r.kategoria] || RODZAJE_SESJI_CLAUDE.inne;
  const katalogProjektu = r.katalogProjektu;
  const katalogi = [
    z.katalog_sesji ? ["Katalog sesji", z.katalog_sesji, OPISY.sesjeClaude.przyciski.katalogSesji, "mono"] : null,
    katalogProjektu ? ["Katalog projektu", katalogProjektu, OPISY.sesjeClaude.przyciski.katalogProjektu, "mono"] : null,
    ...tablica(z.transkrypty).map((s, i) => [i ? "Transkrypt " + (i + 1) : "Transkrypt", String(s), "Plik z zapisem rozmowy w katalogu konfiguracji Claude.", "mono"]),
    z.konfiguracja ? ["Konfiguracja Claude", z.konfiguracja, "Katalog konfiguracji Claude Code, w którym zapisał się transkrypt.", "mono"] : null,
  ];
  const linki = [
    z.katalog_sesji ? { tekst: "Otwórz katalog sesji", adres: adresPlikow(t.serwer, z.katalog_sesji) } : null,
    katalogProjektu && katalogProjektu.startsWith("/") ? { tekst: "Otwórz katalog projektu", adres: adresPlikow(t.serwer, katalogProjektu) } : null,
    tablica(z.transkrypty).length ? { tekst: "Otwórz katalog transkryptu", adres: adresPlikow(t.serwer, sciezkaRodzica(String(z.transkrypty[0]))) } : null,
  ];
  return szkieletSzczegolow(t, {
    ctx, kicker, h1: r.tytul || "Sesja bez tytułu", h1Dlugi: true, okruszek: r.tytul || "Sesja bez tytułu", lead: r.cel && r.cel !== r.tytul ? r.cel : rodzaj.opis,
    plakietka: plakietkaWierszaSesji(r),
    skrot: kartaSkrotu([
      ["Konto", tekstLub(r.konto, null)], ["Rodzaj", tekstRodzajuSesji(r), rodzaj.opis], ["Utworzono", z.utworzono ? dataGodzina(z.utworzono) : null],
      ["Ostatnia aktywność", r.ostatnia ? dataGodzina(r.ostatnia) : "brak śladów"], ["Na dysku", bajty(z.rozmiar_b)], ["Proces", proces ? "PID " + proces.pid : "nie działa"],
      ["Identyfikator", tekstLub(z.identyfikator, null)], ["Wersja", tekstLub(z.wersja, null)],
    ]),
    akcja: panelAkcji({
      zdanie: proces ? "Sesja działa. Możesz zakończyć jej proces; rozmowa zostanie zapisana i da się ją wznowić." : "Proces sesji nie działa. Możesz przejrzeć jej przebieg, wznowić ją albo usunąć do kosza.",
      ryzyko: proces ? (proces.w_uzyciu === true ? { poziom: "wysokie", powod: "W sesji niedawno trwała praca; zakończenie ją przerwie." } : { poziom: "srednie", powod: "Sesja czeka na użytkownika." }) : { poziom: "niskie", powod: "Usunięcie przenosi pliki sesji do kosza." },
      cofniecie: proces ? "Częściowo: rozmowę można wznowić poleceniem claude --resume." : "Tak, przed najbliższym czyszczeniem kosza.",
      przyciski: [przyciskiSesjiClaude(r, { duze: true, bezKatalogu: true })], blokadaNapraw: ctx.blokada,
    }),
    sekcje: [
      r.cel || tekstSesjiClaude(z.stan_opis) ? sekcjaSzczegolow("cel-sesji", "Cel i stan pracy", faktySzczegolow([["Cel", r.cel], ["Stan", tekstSesjiClaude(z.stan_opis)]]))
        : sekcjaSzczegolow("cel-sesji", "Cel i stan pracy", h("p", { klasa: "przyciszone" }, "Bez opisu: sesja nie uzupełniła celu ani stanu w swoim README.md.")),
      sekcjaSzczegolow("miejsca", "Gdzie leży sesja", faktySzczegolow(katalogi.filter(Boolean)), linki.filter(Boolean).length ? h("div", { klasa: "sesje-claude-nawigacja", klucz: "sesje-claude|linki" }, linki.filter(Boolean).map((l) => h("a", { klasa: "przycisk tabela-przycisk przycisk-obrys przycisk-maly", href: l.adres, klucz: "sesje-claude|link|" + l.tekst }, ikona("katalog"), l.tekst))) : null),
      sekcjaPrzejecia(r),
      sekcjaOpisuSesji(r),
      sekcjaPrzebieguSesji(r),
    ],
    powiazane: [proces ? { tekst: "Proces sesji", adres: adresSesji(t.serwer, proces) } : null, { tekst: "Wszystkie sesje", adres: adresObszaru(t.serwer, "sesje") }],
  });
}
