import { h } from "../../wspolne/drzewo-dom.js";
import { liczba, tablica } from "../../wspolne/formatowanie.js";
import { adresDanacoConfig } from "../../wspolne/trasy.js";
import { liczbyNaruszen, naruszeniaPosortowane, serweryRaportu } from "../../wspolne/config-model.js";
import { blok } from "../blok/blok.js";
import { kartaAlarmu } from "../alarm/alarm.js";
import { komunikat, pustyKomunikat } from "../komunikat/komunikat.js";
import { plakietka } from "../plakietka/plakietka.js";
import { rozwijanyBlok } from "../rozwijany-blok/rozwijany-blok.js";
import { drugaLinia, tabela } from "../tabela/tabela.js";

function alarmZNaruszenia(n) {
  return { id: "config:" + n.klucz + ":" + n.poziom, obszar: "config", cel: n.klucz, poziom: n.poziom, tekst: n.tekst, rada: n.rada, od: n.od };
}

function blokNaruszen(raport) {
  const lista = naruszeniaPosortowane(raport.naruszenia);
  const l = liczbyNaruszen(lista);
  return blok({
    klucz: "config-naruszenia", tytul: "Naruszenia zasady Code CLI", klasaTytulu: "k-tytul-karty",
    podtytul: "Ten sam zestaw trafia na pulpit jako alarmy obszaru Danaco Config. Poziom zgodności ustawia właściciel w ustawieniach usługi; alarmy wersji są zawsze krytyczne.",
  },
  lista.length ? h("ul", { klasa: "config-alarmy-lista", klucz: "config-alarmy-lista" }, lista.map((n) => kartaAlarmu(alarmZNaruszenia(n), n.serwer, null, { zSerwerem: true, bezDzialan: true })))
    : pustyKomunikat("Brak naruszeń: uruchomienia zgadzają się z konfiguracją, a wersje Code CLI są w porządku.", "ok"),
  lista.length ? h("p", { klasa: "k-maly", klucz: "config-alarmy-podsumowanie" }, "Krytyczne: " + l.krytyczny + ", ostrzeżenia: " + l.ostrzezenie + ", informacje: " + l.informacja + ".") : null);
}

function przyklady(lista) {
  const wiersze = tablica(lista);
  if (!wiersze.length) return null;
  return h("ul", { klasa: "config-alarmy-przyklady" }, wiersze.map((p, i) => h("li", { klucz: "przyklad|" + i }, h("span", { klasa: "mono" }, p.plik + ":" + p.wiersz), " ", h("span", { klasa: "przyciszone" }, p.tekst))));
}

function tabelaTresci(serwer, kod) {
  return tabela({
    id: "tabela-config-kod-tresc-" + serwer, rejestr: "configKodTresc", etykieta: "Treść zapisana w kodzie projektów, serwer " + serwer,
    kolumny: [{ id: "projekt", naglowek: "Projekt", glowna: true }, { id: "liczba", naglowek: "Trafienia", liczba: true }, { id: "prompt", naglowek: "Instrukcje", liczba: true, priorytet: 2 }, { id: "model", naglowek: "Modele", liczba: true, priorytet: 2 }, { id: "przyklady", naglowek: "Przykłady", priorytet: 3 }],
    wiersze: kod.tresc.map((p) => ({ klucz: p.projekt, komorki: { projekt: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, p.projekt) }, liczba: liczba(p.liczba, 0), prompt: liczba(p.prompt, 0), model: liczba(p.model, 0), przyklady: { tresc: przyklady(p.przyklady) } } })),
    pusty: "W kodzie projektów nie znaleziono instrukcji ani modelu zapisanych na stałe.",
  });
}

function tabelaWywolan(serwer, kod) {
  return tabela({
    id: "tabela-config-kod-wywolania-" + serwer, rejestr: "configKodWywolania", etykieta: "Wywołania Claude w kodzie projektów, serwer " + serwer,
    kolumny: [
      { id: "projekt", naglowek: "Projekt", glowna: true }, { id: "rejestr", naglowek: "W rejestrze" }, { id: "cli", naglowek: "Program", liczba: true, priorytet: 2 }, { id: "sdk", naglowek: "Z kodu aplikacji", liczba: true, priorytet: 2 },
      { id: "api", naglowek: "Bezpośrednio z usługi", liczba: true, priorytet: 2 }, { id: "przyklady", naglowek: "Przykłady", priorytet: 3 },
    ],
    wiersze: kod.wywolania.map((p) => ({
      klucz: p.projekt,
      komorki: {
        projekt: { tresc: h("span", { klasa: "tabela-nazwa-wiersza" }, p.projekt) },
        rejestr: { tresc: p.w_rejestrze ? plakietka("ok", "Tak", "Projekt ma miejsce w rejestrze, ale jego wywołania nadal obchodzą danaco-code-cli.") : plakietka("uwaga", "Nie", "Projekt nie ma żadnego miejsca w rejestrze Code CLI.") },
        cli: liczba(p.cli, 0), sdk: liczba(p.sdk, 0), api: liczba(p.api, 0), przyklady: { tresc: przyklady(p.przyklady) },
      },
    })),
    pusty: "Kod projektów nie wywołuje Claude poza danaco-code-cli.",
  });
}

function blokKodu(raport) {
  const serwery = serweryRaportu(raport).filter((s) => raport.kod && raport.kod[s]);
  const elementy = serwery.map((s) => {
    const kod = raport.kod[s];
    const klucz = "config-kod|" + s;
    if (!kod.dostepne) return rozwijanyBlok(klucz, [s, h("span", { klasa: "przyciszone" }, "przeszukanie jeszcze nie zakończone")], h("p", null, "Wynik przeszukania kodu pojawi się po pierwszym przebiegu (co 6 godzin)."), false);
    const razem = kod.tresc.length + kod.wywolania.length;
    return rozwijanyBlok(klucz, [s, h("span", { klasa: "przyciszone" }, razem ? razem + " projektów do przejrzenia" : "bez uwag")], [
      kod.ograniczony ? komunikat("info", "Przeszukanie przerwano po przekroczeniu limitu, więc wynik może być niepełny.", null) : null,
      h("h3", { klasa: "k-etykieta" }, "Instrukcja albo model zapisane w kodzie"), tabelaTresci(s, kod),
      h("h3", { klasa: "k-etykieta" }, "Wywołania Claude poza danaco-code-cli"), tabelaWywolan(s, kod),
    ], razem > 0);
  });
  return blok({ klucz: "config-kod", tytul: "Kod w projektach", klasaTytulu: "k-tytul-karty", podtytul: "Co 6 godzin przeszukanie katalogów projektów szuka wywołań Claude (program, kod aplikacji, bezpośrednie wywołania usługi) oraz instrukcji i modeli wpisanych na stałe." },
    elementy.length ? h("div", { klasa: "config-alarmy-serwery" }, elementy) : pustyKomunikat("Raport nie zawiera wyniku przeszukania kodu.", "info"));
}

function blokWyjatkow(raport) {
  const lista = tablica(raport.wyjatki);
  return blok({ klucz: "config-wyjatki", tytul: "Wyjątki zatwierdzone przez właściciela", klasaTytulu: "k-tytul-karty", podtytul: "Uruchomienia i kod objęte wyjątkiem nie dają alarmów. Wyjątki zapisuje się w plikach konfiguracji, nie na tej stronie." },
    tabela({
      id: "tabela-config-wyjatki", rejestr: "configWyjatki", etykieta: "Wyjątki od zasady Code CLI",
      kolumny: [{ id: "nazwa", naglowek: "Wyjątek", glowna: true }, { id: "rodzaj", naglowek: "Rodzaj", priorytet: 2 }, { id: "powod", naglowek: "Powód" }, { id: "zatwierdzono", naglowek: "Zatwierdzono", priorytet: 2 }],
      wiersze: lista.map((w) => ({ klucz: w.nazwa, komorki: { nazwa: { tresc: [h("span", { klasa: "tabela-nazwa-wiersza" }, w.nazwa), drugaLinia(w.miejsce || tablica(w.sciezki).join(", "), true)] }, rodzaj: w.rodzaj, powod: w.powod, zatwierdzono: w.zatwierdzono } })),
      pusty: "Brak zatwierdzonych wyjątków.",
    }));
}

export function trescAlarmow(raport) {
  return [blokNaruszen(raport), blokKodu(raport), blokWyjatkow(raport), h("p", { klasa: "k-maly", klucz: "config-alarmy-historia" }, "Szczegóły alarmu i wyciszenie są na jego stronie. ", h("a", { href: adresDanacoConfig("raport") }, "Raport miejsc"), " pokazuje, który element uruchomienia się różni.")];
}
