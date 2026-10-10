import { CZAS, app } from "../../wspolne/stale.js";
import { dataGodzina, tablica } from "../../wspolne/formatowanie.js";
import { h, ikona } from "../../wspolne/drzewo-dom.js";
import { OPISY } from "../../wspolne/opisy.js";
import { ROZDZIALY_POMOCY, adresPomocy, adresPulpitu } from "../../wspolne/trasy.js";
import { plakietka } from "../plakietka/plakietka.js";
import { blok } from "../blok/blok.js";
import { komunikat } from "../komunikat/komunikat.js";
import { ryzykoPlakietka } from "../../wspolne/dla-obszarow.js";
import { blokTelefon, pobierzTelefon } from "../telefon/telefon.js";
import { odswiezWidok } from "../../wspolne/rysowanie-widoku.js";
import { KOMUNIKATY_BLEDOW, bladZOdpowiedzi } from "../okno-naprawy/okno-naprawy.js";
import { kluczeDostepuWPrzegladarce, pochodzenieKlucza, wylogujLokalnie, zarejestrujUrzadzenie } from "../logowanie/logowanie.js";
import { zadanieJson } from "../../wspolne/komunikacja.js";

/* ---------- Pomoc i brak strony ---------- */
function trescPomocy(rozdzial) {
  const naprawa = (nazwa, opis, ryzyko, cofniecie) => [h("dt", null, nazwa), h("dd", null, opis + " " + cofniecie + " ", ryzykoPlakietka(ryzyko))];
  const czesci = {
    czytanie: [
      h("p", null, "Strona pokazuje stan serwerów Danaco. Zaczynasz od pulpitu ze wszystkimi serwerami i listą tego, co wymaga uwagi. Kafelek serwera prowadzi do jego strony, a stamtąd wchodzisz w obszary: alarmy, procesor, pamięć, dyski, usługi i pozostałe. Nazwa procesu, usługi, kontenera czy sesji na liście prowadzi do jej szczegółów."),
      h("p", null, "Ścieżka nad tytułem pokazuje, gdzie jesteś, i pozwala wrócić wyżej. Działa też przycisk „wstecz” przeglądarki: przywraca przewinięcie, filtry i rozwinięte listy."),
      h("p", null, "Gdy strona łączy się z usługą diagnostyki, u góry widać „Na żywo”, a dane odświeżają się co 5 sekund. Bez połączenia strona pokazuje ostatnie pobrane dane, a naprawy są wyłączone."),
      h("p", null, "Najedź kursorem na przycisk, kolumnę, kolor albo liczbę, żeby zobaczyć opis: co to jest, co zrobi i jakie ma skutki. Na telefonie dotknij elementu, żeby zobaczyć opis; dotknij ponownie, żeby go schować."),
    ],
    kolory: [
      h("div", { klasa: "probki" }, plakietka("ok", "W normie", OPISY.stany.ocena.ok), plakietka("uwaga", "Uwaga", OPISY.stany.ocena.uwaga), plakietka("krytyczne", "Krytyczne", OPISY.stany.ocena.krytyczne), plakietka("info", "Informacja", "Informacja bez pilności."), plakietka("neutralna", "Neutralne", "Stan neutralny, bez oceny, np. wyłączona maszyna.")),
      h("p", null, "Zielony oznacza stan prawidłowy, bursztynowy wymaga uwagi, czerwony wymaga reakcji, niebieski to zwykła informacja, a szary stan neutralny. Kolor nigdy nie jest jedyną informacją — zawsze towarzyszy mu słowo i kształt znaczka (kółko z haczykiem, trójkąt, ośmiokąt)."),
      h("p", null, "Żółty z logo Danaco Group jest tylko akcentem wyglądu i nigdy nie oznacza stanu."),
    ],
    naprawy: [
      h("p", null, "Logowanie ma dwa kroki: hasło właściciela, a potem twarz lub odcisk palca (Windows Hello) albo kod z e-maila. Po zalogowaniu działa wszystko, także naprawy, bez kolejnych haseł. Po godzinie bez żadnego kliknięcia albo po zamknięciu karty trzeba zalogować się ponownie; kłódka u góry strony wylogowuje od razu. Ponowne uruchomienie całego serwera wymaga dodatkowo wpisania jego nazwy. Każdą naprawę potwierdzasz w oknie, w którym zobaczysz, co się stanie, jakie jest ryzyko i czy da się to cofnąć. Hasło jest sprawdzane na serwerze danaco-nexus, nie jest zapisywane i nie trafia do dziennika. Po pięciu błędnych hasłach z rzędu logowanie hasłem blokuje się do czasu ustawienia nowego hasła linkiem z e-maila albo przez „Nie pamiętam hasła”. Każda naprawa trafia do dziennika."),
      h("dl", { klasa: "slownik" },
        naprawa("Zakończ proces", "Kończy jeden proces: najpierw prosi go o zamknięcie, po 10 sekundach wymusza.", "niskie", "Nie da się cofnąć. Ryzyko zależy od procesu: niskie dla zbędnych, średnie dla zwykłych, wysokie dla głównych procesów usług, kontenerów i maszyn."),
        naprawa("Uruchom ponownie (usługa)", "Zatrzymuje usługę i uruchamia ją od nowa; na kilka sekund przestaje odpowiadać.", "srednie", "Usługa wraca do pracy sama."),
        naprawa("Zwolnij pamięć podręczną", "Opróżnia pamięć podręczną plików; programy nie są przerywane.", "niskie", "Nie ma czego cofać."),
        naprawa("Uruchom zadanie teraz", "Uruchamia zadanie zaplanowane od razu, poza harmonogramem; działa pod nadzorem systemu i kończy się, nawet gdy zamkniesz stronę.", "niskie", "Nie da się go zatrzymać z tej strony. Ryzyko jest średnie dla kopii zapasowych i czyszczenia kosza."),
        naprawa("Włącz albo wyłącz zadanie", "Włącza albo wyłącza timer zadania zaplanowanego: wyłączone zadanie nie uruchamia się samo.", "srednie", "Można je włączyć z powrotem. Zadań chronionych (kosz, kopie, certyfikaty, system, kontrole) nie da się wyłączyć ze strony."),
        naprawa("Zatrzymaj maszynę", "Wymusza zatrzymanie maszyny wirtualnej; jej sesja i zawartość znikają.", "srednie", "Nie da się cofnąć. Ryzyko jest niskie, gdy maszyna się zawiesiła."),
        naprawa("Przywróć dostęp", "W obszarze Dostęp: naprawia tylko różnice z zapamiętanym wzorcem (brakujące klucze logowania, pliki ustawień SSH, tunel). Obcych kluczy nie usuwa.", "srednie", "Przy błędzie wracają poprzednie pliki; wymaga wpisania słowa „klucze”."),
        naprawa("Zainstaluj poprawki bezpieczeństwa", "W obszarze Aktualizacje instaluje w tle poprawki bezpieczeństwa; usługi nie są przy tym uruchamiane ponownie.", "niskie", "Nie da się cofnąć."),
        naprawa("Zainstaluj wszystkie", "W obszarze Aktualizacje instaluje w tle wszystkie czekające aktualizacje; niczego nie usuwa.", "srednie", "Nie da się cofnąć."),
        naprawa("Wycisz alarm", "Wyłącza na wybrany czas (1 godzinę, 4 godziny, 24 godziny albo do jutra rana) e-maile i powiadomienia na telefon o jednym alarmie krytycznym. Alarm zostaje na liście z dopiskiem „wyciszony” i czasem końca; w jego karcie można zdjąć wyciszenie.", "srednie", "Dopóki wyciszenie trwa, o krytycznym problemie nie przyjdzie wiadomość. Wygasa samo albo można je zdjąć w każdej chwili."),
        naprawa("Uruchom serwer ponownie", "Uruchamia cały serwer ponownie; wszystko, co działa, zostaje przerwane na kilka minut.", "wysokie", "Wymaga wpisania nazwy serwera. Nie da się cofnąć.")),
      h("div", { klasa: "probki" }, ryzykoPlakietka("niskie"), ryzykoPlakietka("srednie"), ryzykoPlakietka("wysokie")),
      h("p", null, OPISY.ryzyko.niskie), h("p", null, OPISY.ryzyko.srednie), h("p", null, OPISY.ryzyko.wysokie),
    ],
    slowniczek: [h("dl", { klasa: "slownik" },
      h("dt", null, "Proces"), h("dd", null, "Uruchomiony program. Jeden program może składać się z wielu procesów."),
      h("dt", null, "Proces zakończony, nieodebrany (zombie)"), h("dd", null, OPISY.procesy.zombie),
      h("dt", null, "Proces pozostawiony po sesji"), h("dd", null, OPISY.procesy.sieroty),
      h("dt", null, "Proces czekający na dysk"), h("dd", null, OPISY.procesy.wiszace),
      h("dt", null, "Proces bezczynny po próbach"), h("dd", null, OPISY.procesy.zapomniane),
      h("dt", null, "Proces wstrzymany"), h("dd", null, OPISY.procesy.zatrzymane),
      h("dt", null, "Pozostałość po sesji"), h("dd", null, OPISY.stanyGrup.pozostalosc),
      h("dt", null, "Ważność usługi"), h("dd", null, OPISY.kolumny.uslugi.waznosc),
      h("dt", null, "Program nadrzędny"), h("dd", null, OPISY.procesy.nadrzedny),
      h("dt", null, "Pamięć podręczna"), h("dd", null, OPISY.zasoby.ramPodreczna),
      h("dt", null, "Pamięć zapasowa (swap)"), h("dd", null, OPISY.zasoby.swapZajety),
      h("dt", null, "Obciążenie"), h("dd", null, OPISY.zasoby.obciazenie),
      h("dt", null, "Oczekiwanie programów"), h("dd", null, OPISY.zasoby.oczekiwanie),
      h("dt", null, "Usługa"), h("dd", null, OPISY.sekcje.uslugi),
      h("dt", null, "Zadanie zaplanowane (timer)"), h("dd", null, OPISY.zadania.sekcja),
      h("dt", null, "Kontener"), h("dd", null, OPISY.sekcje.kontenery),
      h("dt", null, "Kontrola działania kontenera"), h("dd", null, OPISY.kolumny.kontenery.zdrowie),
      h("dt", null, "Limit liczby plików (i-węzły)"), h("dd", null, OPISY.kolumny.dyski.pliki),
      h("dt", null, "Maszyna wirtualna"), h("dd", null, OPISY.sekcje.maszyny),
      h("dt", null, "vRack OVH i tunel danaco-vrack"), h("dd", null, OPISY.sekcje.siec),
      h("dt", null, "GiB, MiB"), h("dd", null, "Jednostki pamięci i dysków: 1 GiB to 1024 MiB, czyli około 1,07 GB."))],
    klawiatura: [h("ul", { klasa: "proste" },
      h("li", null, "Tab przechodzi między linkami, przyciskami i tabelami; Shift+Tab wraca."),
      h("li", null, "Strzałki, Home i End poruszają się po tabelach, wykresach, wstędze ostatniej godziny i liczbach na górze strony; PageUp i PageDown przewijają tabelę o 10 wierszy."),
      h("li", null, "Enter na nazwie w tabeli otwiera szczegóły."),
      h("li", null, "Alt+strzałka w lewo (wstecz przeglądarki) wraca do poprzedniej strony z tym samym przewinięciem i filtrami."),
      h("li", null, "W górnym pasku strzałka w dół na temacie otwiera panel ze wszystkimi stronami, a Enter przechodzi do głównej strony tematu. Przycisk z trzema kreskami też otwiera panel, a Tab przechodzi po jego pozycjach."),
      h("li", null, "Znak zapytania (?) otwiera tę pomoc, a Esc zamyka okno, panel stron albo podpowiedź."),
      h("li", null, "Ctrl+Shift+Spacja włącza i kończy rozmowę głosową z asystentem (zwinięty asystent otwiera okno głosowe), a Ctrl+Alt+Spacja w trakcie rozmowy wycisza mikrofon i włącza go z powrotem. Esc w czasie czytania odpowiedzi przerywa czytanie, a rozmowa trwa dalej. Skróty działają też w polu pytania, ale nie w terminalu, bo te klawisze trafiają tam do powłoki; w edytorze plików Esc nie przerywa czytania."),
      h("li", null, "Ctrl+Alt+P otwiera i zamyka pasek na wierzchu: małe okno rozmowy głosowej, które zostaje nad innymi programami (Edge i Chrome na komputerze). W pasku działają te same skróty rozmowy, a przycisk ze strzałką wraca do karty programu."))],
  };
  const lista = rozdzial ? ROZDZIALY_POMOCY.filter((r) => r.id === rozdzial) : ROZDZIALY_POMOCY;
  return lista.map((r) => blok({ klucz: "pomoc-" + r.id, tytul: r.tytul, klasaTytulu: "k-h2" }, h("div", { klasa: "pomoc-tresc" }, czesci[r.id])));
}

export function widokPomoc(t) {
  const rozdzial = ROZDZIALY_POMOCY.find((r) => r.id === t.rozdzial);
  return {
    tytul: "Pomoc", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }].concat(rozdzial ? [{ tekst: "Pomoc", adres: adresPomocy() }, { tekst: rozdzial.tytul }] : [{ tekst: "Pomoc" }]),
    kicker: "Pomoc", h1: rozdzial ? rozdzial.tytul : "Jak czytać tę stronę", lead: "Objaśnienie kolorów, poziomów ryzyka, napraw, pojęć i obsługi z klawiatury.",
    uklad: "pomoc",
    panel: h("nav", { klasa: "obszary", "aria-label": "Rozdziały pomocy", klucz: "rozdzialy" },
      h("ul", { klasa: "obszary-lista obszary-lista-pomocy" }, [{ id: null, tytul: "Wszystkie rozdziały" }].concat(ROZDZIALY_POMOCY).map((r) => h("li", { klucz: "rozdzial|" + r.id },
        h("a", { klasa: "obszar-link", href: adresPomocy(r.id), "aria-current": (t.rozdzial || null) === r.id ? "page" : null }, r.tytul))))),
    tresc: trescPomocy(t.rozdzial),
  };
}

function poleProfilu(etykieta, pole, typ, autouzupelnianie) {
  const f = app.profil.formularz;
  return h("div", { klasa: "pole", klucz: "profil|pole|" + pole },
    h("label", { for: "profil-" + pole }, etykieta),
    h("input", {
      id: "profil-" + pole, type: typ, klucz: "profil|wejscie|" + pole, autocomplete: autouzupelnianie, wartosc: f[pole] || "",
      inputmode: pole === "kod" ? "numeric" : null, oninput: (e) => { f[pole] = e.target.value; },
    }));
}

export function komunikatProfilu(sekcja) {
  const k = app.profil.komunikaty[sekcja];
  return k ? h("p", { klasa: k.ok ? "sukces-okna" : "blad-pola", rola: k.ok ? "status" : "alert", klucz: "profil|komunikat|" + sekcja }, ikona(k.ok ? "ok" : "krytyczne"), h("span", null, k.tekst)) : null;
}

export function przyciskProfilu(sekcja, tekst, dzialanie, o) {
  const zajete = app.profil.zajete === sekcja || app.telefon.zajete === sekcja;
  return h("button", {
    type: o && o.submit ? "submit" : "button", klasa: ["przycisk", o && o.obrys ? "przycisk-obrys" : null, o && o.maly ? "przycisk-maly" : null],
    klucz: "profil|przycisk|" + sekcja + "|" + tekst, disabled: zajete ? true : null, opis: (o && o.opis) || null,
    onclick: o && o.submit ? null : () => { dzialanie(); },
  }, zajete ? "Chwileczkę…" : tekst);
}

async function pobierzProfil(sila) {
  const pr = app.profil;
  if (!app.sesja || !app.adres || pr.trwa || (!sila && pr.dane && Date.now() - pr.pobrano < 30000)) return;
  pr.trwa = true;
  const r = await zadanieJson(app.adres, "/api/profil", { limit: CZAS.limitStan });
  pr.trwa = false;
  if (r.siec && r.dane && r.dane.ok === true) { pr.dane = r.dane; pr.blad = null; pr.pobrano = Date.now(); }
  else pr.blad = bladZOdpowiedzi(r).komunikat;
  if (app.trasa && app.trasa.widok === "profil") odswiezWidok();
}

export async function dzialanieProfilu(sekcja, sciezka, cialo, poSukcesie) {
  const pr = app.profil;
  if (pr.zajete) return null;
  pr.zajete = sekcja;
  pr.komunikaty[sekcja] = null;
  odswiezWidok();
  const r = await zadanieJson(app.adres, sciezka, { metoda: "POST", cialo, limit: CZAS.limitAkcja });
  pr.zajete = null;
  if (r.siec && r.dane && r.dane.ok === true) {
    const tekst = poSukcesie ? poSukcesie(r.dane) : null;
    if (tekst) pr.komunikaty[sekcja] = { ok: true, tekst };
    await pobierzProfil(true);
    odswiezWidok();
    return r.dane;
  }
  if (r.siec && r.dane && r.dane.kod === "sesja-wygasla") { wylogujLokalnie(KOMUNIKATY_BLEDOW["sesja-wygasla"]); return null; }
  pr.komunikaty[sekcja] = { ok: false, tekst: bladZOdpowiedzi(r).komunikat };
  odswiezWidok();
  return null;
}

function zmienHasloWProfilu() {
  const f = app.profil.formularz;
  if (!f.obecne || !f.nowe) { app.profil.komunikaty.haslo = { ok: false, tekst: "Wpisz obecne i nowe hasło." }; odswiezWidok(); return; }
  if (f.nowe !== f.powtorz) { app.profil.komunikaty.haslo = { ok: false, tekst: "Nowe hasło i jego powtórzenie się różnią." }; odswiezWidok(); return; }
  dzialanieProfilu("haslo", "/api/profil/haslo", { obecne: f.obecne, nowe: f.nowe }, () => {
    f.obecne = ""; f.nowe = ""; f.powtorz = "";
    return "Hasło zmienione. Obowiązuje też w sesjach Claude; inne urządzenia zostały wylogowane.";
  });
}

export function widokProfil() {
  const pr = app.profil;
  pobierzProfil(false);
  pobierzTelefon(false);
  const d = pr.dane;
  const f = pr.formularz;
  const naglowek = { tytul: "Profil", okruszki: [{ tekst: "Pulpit", adres: adresPulpitu() }, { tekst: "Profil" }], kicker: "Właściciel", h1: "Profil", lead: null };
  if (!d) {
    return Object.assign(naglowek, { tresc: [pr.blad ? komunikat("krytyczne", pr.blad) : h("p", { klasa: "ladowanie", rola: "status", klucz: "profil|ladowanie" }, h("span", { klasa: "kreci" }), "Wczytuję profil…")] });
  }
  const formularzHasla = h("form", { klasa: "formularz-profilu", klucz: "profil|form|haslo", novalidate: true, onsubmit: (e) => { e.preventDefault(); zmienHasloWProfilu(); } },
    poleProfilu("Obecne hasło", "obecne", "password", "current-password"),
    poleProfilu("Nowe hasło", "nowe", "password", "new-password"),
    poleProfilu("Powtórz nowe hasło", "powtorz", "password", "new-password"),
    komunikatProfilu("haslo"),
    h("p", null, przyciskProfilu("haslo", "Zmień hasło", null, { submit: true, opis: OPISY.przyciski.zmienHaslo })));
  const formularzEmail = h("div", { klasa: "formularz-profilu", klucz: "profil|form|email" },
    h("p", { klucz: "profil|email-obecny" }, "Obecny adres: ", h("strong", null, d.email || "brak")),
    poleProfilu("Nowy adres e-mail", "email", "email", "email"),
    f.emailWyslany ? poleProfilu("Kod z nowego adresu", "kod", "text", "one-time-code") : null,
    komunikatProfilu("email"),
    h("p", null, f.emailWyslany
      ? przyciskProfilu("email", "Zapisz adres", () => dzialanieProfilu("email", "/api/profil/email", { kod: (f.kod || "").trim() }, () => { f.emailWyslany = false; f.kod = ""; f.email = ""; return "Adres zmieniony."; }), { opis: OPISY.przyciski.zapiszEmail })
      : przyciskProfilu("email", "Wyślij kod", () => dzialanieProfilu("email", "/api/profil/email/kod", { email: (f.email || "").trim() }, (w) => { f.emailWyslany = true; return "Kod wysłany na " + (w.email || "nowy adres") + "."; }), { opis: OPISY.przyciski.kodNowegoEmaila })));
  const urzadzenia = tablica(d.urzadzenia);
  const listaUrzadzen = urzadzenia.length
    ? h("ul", { klasa: "lista-profilu", klucz: "profil|urzadzenia" }, urzadzenia.map((u) => h("li", { klucz: "profil|urzadzenie|" + u.id },
      h("div", null, h("strong", null, u.nazwa), h("span", { klasa: "przyciszone" }, " · " + pochodzenieKlucza(u) + " · dodane " + (dataGodzina(u.dodano) || "—") + (u.ostatnio ? " · ostatnio " + dataGodzina(u.ostatnio) : ""))),
      przyciskProfilu("urzadzenie-" + u.id, "Usuń", () => dzialanieProfilu("urzadzenia", "/api/profil/urzadzenie/usun", { id: u.id }, () => "Urządzenie usunięte."), { obrys: true, maly: true, opis: OPISY.przyciski.usunUrzadzenie }))))
    : h("p", { klucz: "profil|bez-urzadzen" }, "Brak urządzeń. Logowanie wymaga kodu z e-maila.");
  const sesje = tablica(d.sesje);
  const listaSesji = h("ul", { klasa: "lista-profilu", klucz: "profil|sesje" }, sesje.map((s) => h("li", { klucz: "profil|sesja|" + s.id },
    h("div", null, h("strong", null, s.biezaca ? "To urządzenie" : (s.opis || "Urządzenie")), h("span", { klasa: "przyciszone" }, " · " + s.zrodlo + " · od " + (dataGodzina(s.utworzono) || "—"))),
    s.biezaca ? null : przyciskProfilu("sesja-" + s.id, "Wyloguj", () => dzialanieProfilu("sesje", "/api/profil/sesja/wyloguj", { id: s.id }, () => "Urządzenie wylogowane."), { obrys: true, maly: true, opis: OPISY.przyciski.wylogujSesje }))));
  return Object.assign(naglowek, {
    tresc: [
      blok({ klucz: "profil-haslo", tytul: "Hasło" }, formularzHasla),
      blok({ klucz: "profil-email", tytul: "Adres e-mail" }, formularzEmail),
      blok({ klucz: "profil-urzadzenia", tytul: "Urządzenia do logowania" }, listaUrzadzen, komunikatProfilu("urzadzenia"),
        d.dodawanie_urzadzen && kluczeDostepuWPrzegladarce() ? h("p", { klucz: "profil|dodaj" }, przyciskProfilu("dodaj", "Dodaj to urządzenie", () => dodajUrzadzenieProfil(), { opis: OPISY.przyciski.dodajUrzadzenie })) : null),
      blokTelefon(),
      blok({ klucz: "profil-sesje", tytul: "Zalogowane urządzenia" }, listaSesji, komunikatProfilu("sesje")),
    ],
  });
}

async function dodajUrzadzenieProfil() {
  const pr = app.profil;
  if (pr.zajete) return;
  pr.zajete = "dodaj";
  pr.komunikaty.urzadzenia = null;
  odswiezWidok();
  const wynik = await zarejestrujUrzadzenie(app.sesja);
  pr.zajete = null;
  pr.komunikaty.urzadzenia = wynik.ok ? { ok: true, tekst: wynik.juzDodane ? "To urządzenie jest już na liście." : "Urządzenie dodane." } : { ok: false, tekst: wynik.blad };
  await pobierzProfil(true);
  odswiezWidok();
}
