import { CZAS, app } from "../../wspolne/stale.js";
import { trescObszaruZPakietu } from "../../wspolne/pakiet-na-zadanie.js";
import { dataGodzina, godzina, ilosc, pierwszaWielka, pobierz, tablica, tekstLub, wiek, wiekOd, zKropka } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { tabela } from "../tabela/tabela.js";
import { OPISY } from "../../wspolne/opisy.js";
import { adresObszaru, sciezkaPoprawna, segment } from "../../wspolne/trasy.js";
import { elementSciezki } from "../element-sciezki/element-sciezki.js";
import { plakietka } from "../plakietka/plakietka.js";
import { kartaSkrotu } from "../page-header/page-header.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { przyciskAkcji } from "../przycisk/przycisk.js";
import { powiazaniaZadania, uslugaZadania } from "../uslugi/uslugi.js";
import { widokBrak } from "../kosz/kosz.js";
import { kontekstSerwera } from "../../wspolne/serwery.js";
import { alarmyElementu, faktySzczegolow, sekcjaSzczegolow, szkieletSzczegolow, zapamietajWidziany, zniknal } from "../szczegoly/szczegoly.js";
import { panelAkcji } from "../panel-akcji/panel-akcji.js";
import { zapytaniePlikow } from "../eksplorator/eksplorator.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { otworzOknoAkcji } from "../okno-naprawy/okno-naprawy.js";

/* ---------- Zadania zaplanowane (timery systemd) ---------- */
export const STANY_WYNIKU_ZADANIA = {
  sukces: ["ok", "Udane"], blad: ["krytyczne", "Błąd"], trwa: ["info", "Trwa teraz"], brak: ["neutralna", "Brak danych"],
};

const ODSWIEZANIE_SZCZEGOLOW_ZADANIA_MS = 10000;

export function zadaniaZStanu(st) {
  return tablica(pobierz(st, "zadania", "lista")).filter((z) => z && typeof z === "object" && typeof z.zadanie === "string");
}

export function nazwaZadania(z) {
  return z.zadanie.replace(/\.timer$/, "");
}

export function adresZadania(n, timer) {
  return adresObszaru(n, "zadania") + "/" + segment(timer);
}

export function bladZadania(z) {
  return z.wynik === "blad" && z.wlaczone === true;
}

export function problemZadania(z) {
  return bladZadania(z) || z.zalegle === true || z.timer_awaria === true;
}

export function czasTrwaniaZadania(s) {
  if (!Number.isFinite(s)) return null;
  return s < 1 ? "poniżej 1 s" : wiek(s);
}

export function opisWyniku(z) {
  if (z.wynik === "blad") return z.komunikat ? "Błąd: " + z.komunikat : "Zadanie zakończyło się błędem.";
  return OPISY.zadania.stany[z.wynik] || null;
}

export function ocenaObszaruZadania(ctx) {
  const z = ctx.st.zadania;
  if (!z || typeof z !== "object") return { poziom: "neutralna", fakt: "Brak danych o zadaniach" };
  if (z.dostepne === false) return { poziom: "uwaga", fakt: "Brak danych o zadaniach" };
  const w = zadaniaZStanu(ctx.st);
  const bledy = w.filter(bladZadania).length;
  const spoznione = w.filter((x) => x.zalegle === true).length;
  const problemy = w.filter(problemZadania).length;
  const poziom = w.some((x) => bladZadania(x) && x.kopia === true) ? "krytyczne" : (problemy ? "uwaga" : "ok");
  return {
    poziom,
    fakt: ilosc(w.length, "zadanie", "zadania", "zadań") + (bledy ? ", " + bledy + " z błędem" : "") + (spoznione ? ", " + ilosc(spoznione, "spóźnione", "spóźnione", "spóźnionych") : ""),
    znacznik: problemy ? { tekst: String(problemy), poziom, etykieta: ilosc(problemy, "zadanie wymaga uwagi", "zadania wymagają uwagi", "zadań wymaga uwagi") } : null,
  };
}

export function sekcjaZadanDostepna(st) {
  const sekcja = st && st.zadania;
  return !!sekcja && typeof sekcja === "object" && sekcja.dostepne !== false && Array.isArray(sekcja.lista);
}

export function liczbaZadanZBledem(st) {
  return zadaniaZStanu(st).filter(bladZadania).length;
}

export const OPIS_ZADANIA_BEZ_URUCHOMIENIA = "Tego zadania nie można uruchomić z tej strony: nie ma usługi, którą można uruchomić.";

function przyciskUruchomZadania(z, ctx, opcje) {
  const o = opcje || {};
  if (z.dziala_teraz) return h("span", { klasa: "k-maly", klucz: "zadania|" + z.zadanie + "|trwa", opis: OPISY.zadania.trwa }, "Trwa teraz…");
  if (!z.uruchom_mozliwe) {
    return h("span", { klasa: "przycisk-blokada", klucz: "zadania|" + z.zadanie + "|blokada", opis: OPIS_ZADANIA_BEZ_URUCHOMIENIA }, ikona("blokada"), h("span", null, "Niedostępne"), h("span", { klasa: "tylko-czytnik" }, ": " + OPIS_ZADANIA_BEZ_URUCHOMIENIA));
  }
  return przyciskAkcji({
    klucz: "zadania|" + z.zadanie + "|uruchom" + (o.duzy ? "|duzy" : ""), tekst: "Uruchom teraz", maly: !o.duzy, wSiatce: !o.duzy, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Uruchom teraz zadanie " + nazwaZadania(z), opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zadania.uruchom,
    dziala: () => otworzOknoAkcji(kontekstUruchomZadanie(z, ctx.nazwa)),
  });
}

function przyciskZmianyZadania(z, ctx) {
  if (!z.zmiana_mozliwa) {
    const powod = z.przejsciowe ? "To zadanie tymczasowe, utworzone jednorazowo — nie da się go włączyć ani wyłączyć." : "To zadanie jest wbudowane w system i nie ma ustawienia, które można zmienić.";
    return h("span", { klasa: "przycisk-blokada", klucz: "zadania|" + z.zadanie + "|zmiana-blokada", opis: powod }, ikona("blokada"), h("span", null, "Bez zmiany"), h("span", { klasa: "tylko-czytnik" }, ": " + powod));
  }
  if (z.wlaczone) {
    return przyciskAkcji({
      klucz: "zadania|" + z.zadanie + "|wylacz", tekst: "Wyłącz zadanie", maly: false, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
      etykietaDostepna: "Wyłącz zadanie " + nazwaZadania(z), opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zadania.wylacz,
      dziala: () => otworzOknoAkcji(kontekstZmianyZadania(z, ctx.nazwa, "wylacz-zadanie")),
    });
  }
  return przyciskAkcji({
    klucz: "zadania|" + z.zadanie + "|wlacz", tekst: "Włącz zadanie", maly: false, dostepna: !ctx.blokada, powodBlokady: ctx.blokada,
    etykietaDostepna: "Włącz zadanie " + nazwaZadania(z), opis: ctx.blokada ? "Niedostępne: " + ctx.blokada : OPISY.zadania.wlacz,
    dziala: () => otworzOknoAkcji(kontekstZmianyZadania(z, ctx.nazwa, "wlacz-zadanie")),
  });
}

/* Treść obszaru jest w pakiecie „obszary” (`tasks-view.js`, etap C3a); do czasu jego załadowania — komunikat, po błędzie — ponowienie. */
export function trescZadania(ctx) { return trescObszaruZPakietu(ctx, "trescZadanWidok", "Zadania", "zadania"); }

export function kontekstUruchomZadanie(z, serwer) {
  const ostrzezenia = [];
  if (z.kopia) ostrzezenia.push("To kopia zapasowa: obciąży dysk i może potrwać dłużej niż zwykle.");
  return {
    serwer, akcja: "uruchom-zadanie-teraz", cel: { jednostka: z.zadanie }, tytul: "Uruchomić zadanie teraz?", przycisk: "Uruchom teraz",
    fakty: [["Serwer", serwer], ["Zadanie", nazwaZadania(z), "mono"], ["Opis", z.opis], ["Harmonogram", z.harmonogram], ["Ostatnie uruchomienie", z.ostatnie ? dataGodzina(z.ostatnie) : null]],
    coSieStanie: ["Zadanie " + nazwaZadania(z) + " ruszy od razu, poza harmonogramem, i będzie działać pod nadzorem systemu.", "Strona poczeka kilka sekund na wynik; dłuższe zadanie zostanie w tle, a jego wynik pojawi się na stronie zadania."],
    ryzyko: { poziom: z.kopia ? "srednie" : "niskie", powod: z.kopia ? "Kopia obciąża dysk." : "Zadanie robi to samo, co i tak robi według harmonogramu." },
    cofniecie: "Uruchomionego zadania nie da się zatrzymać z tej strony. Harmonogram się nie zmienia.",
    ostrzezenia,
  };
}

export function kontekstZmianyZadania(z, serwer, akcja) {
  const wylaczenie = akcja === "wylacz-zadanie";
  return {
    serwer, akcja, cel: { jednostka: z.zadanie }, tytul: wylaczenie ? "Wyłączyć zadanie?" : "Włączyć zadanie?", przycisk: wylaczenie ? "Wyłącz zadanie" : "Włącz zadanie",
    fakty: [["Serwer", serwer], ["Zadanie", nazwaZadania(z), "mono"], ["Opis", z.opis], ["Harmonogram", z.harmonogram]],
    coSieStanie: wylaczenie
      ? ["Zadanie przestanie uruchamiać się samo, także po ponownym starcie serwera, dopóki go nie włączysz.", "Przebieg, który właśnie trwa, dokończy się normalnie."]
      : ["Zadanie zacznie uruchamiać się według harmonogramu i będzie włączane razem z serwerem."],
    ryzyko: { poziom: wylaczenie ? "srednie" : "niskie", powod: wylaczenie ? "To, co zadanie robiło automatycznie, przestanie się wykonywać." : "Zadanie wróci do swojego zwykłego rytmu." },
    cofniecie: wylaczenie ? "Zadanie można włączyć z powrotem na jego stronie." : "Zadanie można w każdej chwili wyłączyć.",
    ostrzezenia: [],
  };
}

export function pobierzSzczegolyZadania(t) {
  if (t.widok !== "zadanie" || app.tryb !== "na-zywo" || !app.adres || !app.sesja) return;
  const zd = app.zadania;
  const klucz = t.serwer + "|" + t.id;
  if (zd.klucz !== klucz) Object.assign(zd, { klucz, dane: null, blad: null, pobrano: 0, trwa: false });
  if (zd.trwa || Date.now() - zd.pobrano < ODSWIEZANIE_SZCZEGOLOW_ZADANIA_MS) return;
  zd.trwa = true;
  zapytaniePlikow("/api/zadania/szczegoly", { serwer: t.serwer, zadanie: t.id }, CZAS.limitStan * 5).then((w) => {
    zd.trwa = false;
    if (zd.klucz !== klucz) return;
    zd.pobrano = Date.now();
    if (w.ok) { zd.dane = w.dane; zd.blad = null; } else zd.blad = w.blad || "Nie udało się pobrać historii zadania.";
    const biezaca = app.trasa;
    if (biezaca && biezaca.widok === "zadanie" && biezaca.serwer === t.serwer && biezaca.id === t.id) odswiezWidok();
  });
}

function przebiegiZadania(zd) {
  if (app.tryb !== "na-zywo") return pustyKomunikat("Historia i dziennik są dostępne, gdy strona ma połączenie z usługą diagnostyki.", "info");
  if (!zd.dane) {
    return zd.blad
      ? komunikat("uwaga", zd.blad, h("button", { type: "button", klasa: "przycisk przycisk-obrys przycisk-maly", onclick: () => { zd.pobrano = 0; odswiezWidok(); } }, "Spróbuj ponownie"))
      : h("p", { klasa: "ladowanie", rola: "status", klucz: "zadanie-ladowanie" }, h("span", { klasa: "ladowanie-kolko" }), "Pobieram historię przebiegów…");
  }
  const przebiegi = tablica(zd.dane.przebiegi);
  const wiersze = przebiegi.map((p) => {
    const m = STANY_WYNIKU_PRZEBIEGU[p.wynik] || ["neutralna", "Nieznany"];
    return {
      klucz: p.id,
      komorki: {
        poczatek: { tresc: dataGodzina(p.poczatek) || "—", opis: p.poczatek ? "Początek przebiegu: " + dataGodzina(p.poczatek) + "." : null },
        koniec: p.koniec ? dataGodzina(p.koniec) : (p.wynik === "trwa" ? "trwa" : "—"),
        czas: Number.isFinite(p.czas_trwania_s) ? czasTrwaniaZadania(p.czas_trwania_s) : "—",
        wynik: { tresc: plakietka(m[0], m[1], OPISY.zadania.przebiegi[p.wynik] || null) },
        przyczyna: p.opis ? { tresc: p.opis } : "—",
      },
    };
  });
  return [
    zd.blad ? komunikat("uwaga", zd.blad + " Pokazuję dane sprzed chwili.") : null,
    tabela({
      id: "tabela-przebiegi-zadania", rejestr: "zadania", etykieta: "Ostatnie przebiegi zadania",
      kolumny: [
        { id: "poczatek", naglowek: "Początek", glowna: true, opisRef: "zadania.przebiegiKolumny.poczatek" }, { id: "koniec", naglowek: "Koniec", priorytet: 2, opisRef: "zadania.przebiegiKolumny.koniec" },
        { id: "czas", naglowek: "Czas trwania", priorytet: 2, opisRef: "zadania.przebiegiKolumny.czas" }, { id: "wynik", naglowek: "Wynik", opisRef: "zadania.przebiegiKolumny.wynik" },
        { id: "przyczyna", naglowek: "Przyczyna błędu", priorytet: 3, opisRef: "zadania.przebiegiKolumny.przyczyna" },
      ],
      wiersze, pusty: "W dzienniku systemu nie ma jeszcze żadnych przebiegów tego zadania.",
    }),
  ];
}

const STANY_WYNIKU_PRZEBIEGU = { sukces: ["ok", "Udany"], blad: ["krytyczne", "Błąd"], trwa: ["info", "Trwa"], nieznany: ["neutralna", "Bez wpisu o końcu"] };

function dziennikZadania(zd) {
  if (app.tryb !== "na-zywo" || !zd.dane) return null;
  const wiersze = tablica(zd.dane.dziennik);
  if (!wiersze.length) return h("p", { klasa: "przyciszone", klucz: "dziennik-zadania-pusty" }, "Dziennik ostatniego przebiegu jest pusty.");
  return h("pre", { klasa: "blok-polecenia dziennik-zadania", tabindex: "0", rola: "region", etykieta: "Wiersze dziennika ostatniego przebiegu", klucz: "dziennik-zadania" }, wiersze.map((w, i) => h("span", {
    klasa: ["dziennik-zadania-wiersz", w.poziom === "blad" && "tekst-krytyczne", w.poziom === "uwaga" && "tekst-uwaga"], klucz: "wiersz-dziennika|" + i,
  }, (godzina(w.czas, true) || "—") + "  " + tekstLub(w.tekst, ""))));
}

export function widokZadanie(t) {
  const ctx = kontekstSerwera(t.serwer);
  if (!ctx.st) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  let z = zadaniaZStanu(ctx.st).find((x) => x.zadanie === t.id);
  const zn = z ? null : zniknal(t, "Wróć do listy zadań");
  if (z) zapamietajWidziany(t, z); else if (zn.ostatni) z = zn.ostatni.obiekt;
  if (!z) return szkieletSzczegolow(t, { ctx, kicker: "Zadanie zaplanowane", h1: t.id.replace(/\.timer$/, ""), lead: null, uwaga: zn.uwaga, sekcje: [] });
  const zd = app.zadania.klucz === t.serwer + "|" + t.id ? app.zadania : { dane: null, blad: null };
  const zywe = !zn;
  const lead = [tekstLub(z.opis, null), z.harmonogram ? zKropka(pierwszaWielka(z.harmonogram)) : null].filter(Boolean).join(". ").replace(/\.\./g, ".");
  const m = STANY_WYNIKU_ZADANIA[z.wynik] || ["neutralna", String(z.wynik)];
  return szkieletSzczegolow(t, {
    ctx, kicker: "Zadanie zaplanowane", h1: nazwaZadania(z), okruszek: nazwaZadania(z), lead, uwaga: zn ? zn.uwaga : null, plakietka: plakietka(m[0], m[1], opisWyniku(z)),
    skrot: kartaSkrotu([
      ["Timer", z.wlaczone ? "włączony" : "wyłączony", OPISY.zadania.stany[z.wlaczone ? "wlaczone" : "wylaczone"]],
      ["Ostatnie uruchomienie", z.ostatnie ? dataGodzina(z.ostatnie) : null], ["Wynik", m[1]], ["Czas trwania", Number.isFinite(z.czas_trwania_s) ? czasTrwaniaZadania(z.czas_trwania_s) : null],
      ["Następne uruchomienie", z.nastepne ? dataGodzina(z.nastepne) : null], ["Ważność dla serwera", z.krytyczne ? "krytyczne: przed wyłączeniem zobaczysz skutek" : null, OPISY.zadania.krytyczne],
    ]),
    akcja: zywe ? panelAkcji({
      zdanie: z.dziala_teraz ? "Zadanie właśnie trwa. Jego wynik pojawi się tu po zakończeniu." : "Możesz uruchomić zadanie od razu, poza harmonogramem, albo włączyć lub wyłączyć jego timer.",
      ryzyko: { poziom: z.kopia ? "srednie" : "niskie", powod: z.kopia ? "Kopia obciąża dysk." : "Zadanie robi to samo, co i tak robi według harmonogramu." },
      cofniecie: "Uruchomionego zadania nie da się zatrzymać z tej strony. Wyłączone zadanie można włączyć z powrotem.",
      przycisk: h("div", { klasa: "plakietka-probki", klucz: "zadanie|przyciski" }, przyciskUruchomZadania(z, ctx, { duzy: true }), przyciskZmianyZadania(z, ctx)), blokadaNapraw: ctx.blokada,
    }) : null,
    sekcje: [
      z.wynik === "blad" ? sekcjaSzczegolow("blad", "Co poszło nie tak", h("p", null, zKropka(pierwszaWielka(tekstLub(z.komunikat, "Zadanie zakończyło się błędem")))),
        z.kopia ? h("p", null, "To kopia zapasowa, więc kopia nie została wykonana. Uruchom zadanie ponownie po sprawdzeniu dziennika.") : null) : null,
      z.zalegle ? sekcjaSzczegolow("spoznienie", "Zadanie się spóźnia", h("p", null, "Timer jest włączony, ale zadanie nie uruchomiło się od " + (wiekOd(z.zalegle_od) || "dłuższego czasu") + ", choć powinno działać " + tekstLub(z.harmonogram, "według harmonogramu") + ".")) : null,
      sekcjaSzczegolow("przebiegi", "Ostatnie przebiegi", przebiegiZadania(zd)),
      sekcjaSzczegolow("dziennik", "Dziennik ostatniego przebiegu", dziennikZadania(zd) || (app.tryb === "na-zywo" ? h("p", { klasa: "przyciszone" }, "Pobieram dziennik…") : pustyKomunikat("Dziennik jest dostępny, gdy strona ma połączenie z usługą diagnostyki.", "info")),
        h("p", { klasa: "k-maly" }, "Hasła i klucze w wierszach dziennika są zasłonięte znakami •••.")),
      sekcjaSzczegolow("dane", "Dane zadania", faktySzczegolow([
        ["Harmonogram", tekstLub(z.harmonogram, null)], ["Usługa uruchamiana przez timer", uslugaZadania(t.serwer, ctx.st, z)], ["Timer", z.zadanie, null, "mono"],
        ["Grupa", z.grupa === "danaco" ? "zadania Danaco" : "zadania systemowe"], ["Rodzaj", z.przejsciowe ? "tymczasowe, utworzone jednorazowo" : null],
        ["Uruchamiane przy starcie serwera", z.autostart === true ? "tak" : (z.autostart === false ? "nie" : null)],
        ["Plik timera", sciezkaPoprawna(z.sciezka_timera) ? elementSciezki(t.serwer, z.sciezka_timera, { rodzaj: "plik", etykieta: "plik timera", klucz: "zadanie-timer" }) : null],
        ["Plik usługi", sciezkaPoprawna(z.sciezka_uslugi) ? elementSciezki(t.serwer, z.sciezka_uslugi, { rodzaj: "plik", etykieta: "plik usługi zadania", klucz: "zadanie-usluga" }) : null],
      ])),
    ],
    powiazane: [...powiazaniaZadania(t.serwer, ctx.st, z), { tekst: "Wszystkie zadania", adres: adresObszaru(t.serwer, "zadania") }, ...alarmyElementu(t.serwer, ctx.st, (a) => a.obszar === "zadanie" && a.cel === z.zadanie)],
  });
}
