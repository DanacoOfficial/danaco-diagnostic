import { app } from "./stale.js";
import { h } from "./drzewo-dom.js";
import { OPISY } from "./opisy.js";
import { kolejnoscSerwerow } from "./serwery.js";
import { cyklTeraz } from "./komunikacja.js";
import { blok } from "../komponenty/blok/blok.js";
import { widokBrak } from "../komponenty/kosz/kosz.js";
import { widokZadanie } from "../komponenty/zadania/zadania.js";
import { widokCelStrony, widokStrony } from "../komponenty/strony/strony.js";
import { widokPulpit } from "../komponenty/pulpit/pulpit.js";
import { widokZPakietuNaZadanie } from "./pakiet-na-zadanie.js";
import { widokKonfiguracji } from "../komponenty/repozytorium-konfiguracji/repozytorium-konfiguracji.js";
import { widokSerwer } from "../komponenty/strona-serwera/strona-serwera.js";
import { widokObszar } from "../komponenty/strona-obszaru/strona-obszaru.js";
import { widokAlarm, widokGrupa, widokKontener, widokMaszyna, widokProces, widokSesja, widokUsluga } from "../komponenty/szczegoly/szczegoly.js";
import { widokPomoc } from "../komponenty/pomoc/pomoc.js";
import { widokProfil } from "../komponenty/profil/profil.js";
import { widokDodajSerwer } from "../komponenty/serwery-dodawanie/serwery-dodawanie.js";
import { widokDomenyPoczty, widokKontaPoczty, widokPoczta, widokSkrzynki } from "../komponenty/poczta/poczta.js";
import { widokPliki } from "../komponenty/eksplorator/eksplorator.js";
import { widokEdycji } from "../komponenty/edytor/edytor.js";
import { widokTerminal } from "../komponenty/samouczek/samouczek.js";

const OPIS_PAKIETU_ODWIEDZIN = { h1: "Odwiedziny", kicker: "Statystyki", lead: "Ilu gości i skąd przychodzą na witryny i usługi firmy.",
  bezPolaczenia: "Statystyki odwiedzin są dostępne, gdy strona ma połączenie z usługą diagnostyki." };
const OPIS_PAKIETU_DRUKARKI = { h1: "Drukarka", kicker: "Urządzenia · Biuro", lead: "Stan, kopie konfiguracji, drukowanie i ustawienia drukarki biurowej.",
  bezPolaczenia: "Drukarka jest dostępna, gdy strona ma połączenie z usługą diagnostyki." };
const OPIS_PAKIETU_CONFIG = { h1: "Danaco Config", kicker: "Narzędzia · Code CLI", lead: "Konfiguracja Code CLI na obu serwerach: miejsca, uruchomienia, zasoby, hooki i historia zmian." };

/* ---------- Router widoków: adres w części # na widok strony ---------- */
function widokLadowania() {
  const trwa = app.tryb === "ladowanie";
  return {
    tytul: null, kicker: "Danaco Group · Infrastruktura", h1: "Stan serwerów", znakWodny: true,
    lead: trwa ? "Łączę się z usługą diagnostyki…" : "Brak danych do pokazania.",
    tresc: trwa
      ? [h("div", { klasa: "kafelek-lista-serwerow", klucz: "szkielety" }, h("div", { klasa: "kafelek-szkielet" }), h("div", { klasa: "kafelek-szkielet" })),
        h("p", { klasa: "ladowanie", rola: "status", klucz: "status" }, h("span", { klasa: "ladowanie-kolko" }), "Łączę się z usługą diagnostyki…")]
      : [blok({ klucz: "brak-danych", tytul: "Brak danych do pokazania", klasaTytulu: "k-tytul-karty" },
        h("p", null, "Ta strona nie ma zapisanego stanu serwerów i nie może połączyć się z usługą diagnostyki. Sprawdź, czy komputer jest połączony z tunelem danaco-vrack."),
        h("button", { type: "button", klasa: "przycisk okno-przycisk", onclick: () => cyklTeraz(), opis: OPISY.przyciski.ponow }, "Spróbuj ponownie"))],
  };
}

export function zbudujWidok(t) {
  if (!app.stan) return widokLadowania();
  if (t.serwer && t.widok !== "brak" && !kolejnoscSerwerow().includes(t.serwer)) return widokBrak(t, "Serwera " + t.serwer + " nie ma w danych.");
  // Listy starzeją się nawzajem: kosz po zmianach w eksploratorze, a lista katalogu po przywróceniu z kosza. Wejście do drugiego widoku wczytuje ją od nowa.
  if (t.widok === "obszar" && t.obszar === "kosz") app.pliki.klucz = null;
  else Object.assign(app.kosz, { klucz: null, komunikat: null, oproznianie: null });
  switch (t.widok) {
    case "pulpit": return widokPulpit();
    case "serwer": return widokSerwer(t);
    case "obszar": return widokObszar(t);
    case "proces": return widokProces(t);
    case "usluga": return widokUsluga(t);
    case "zadanie": return widokZadanie(t);
    case "kontener": return widokKontener(t);
    case "maszyna": return widokMaszyna(t);
    case "sesja": return widokSesja(t);
    case "alarm": return widokAlarm(t);
    case "grupa": return widokGrupa(t);
    // Widoki „Wydania” i „Koszty” są w pakiecie na żądanie (poza stroną główną): pobiera go pierwsze wejście na ich trasę.
    case "wydania": return widokZPakietuNaZadanie(t, "widokWydania", { h1: "Wydania", lead: "Przedsionek i produkcja: kontrola, podgląd, wydanie z kontrolą pamięci i cofnięcie jednym przyciskiem." });
    case "zlecenia": return widokZPakietuNaZadanie(t, "widokZlecen", { h1: "Centrum zleceń", lead: "Agenci w tle i zespoły: stan, koszt, wiadomości i sprawy do rozstrzygnięcia." });
    case "koszty": return widokZPakietuNaZadanie(t, "widokKoszty", { h1: "Koszty i limity", lead: "Zużycie kont modelu i sesji, limity pracy agentów i alarmy 80 % / 100 %." });
    case "konta-modelu": return widokZPakietuNaZadanie(t, "widokKontModelu", { h1: "Konta modelu", lead: "Stan, organizacje i tokeny kont modelu oraz reguły ich przełączania." });
    case "dostepy": return widokZPakietuNaZadanie(t, "widokDostepow", { h1: "Dostępy", lead: "Terminal i asystent panelu oraz konta techniczne automatów — polami wyboru, ze skutkami w danaco-config." });
    // Danaco Config jest pakietem na żądanie „config”: kod zakładek, miejsca i edycji nie jest częścią strony głównej.
    case "danaco-config": return widokZPakietuNaZadanie(t, "widokZakladkiConfig", OPIS_PAKIETU_CONFIG, "config");
    case "danaco-config-miejsce": return widokZPakietuNaZadanie(t, "widokMiejscaConfig", OPIS_PAKIETU_CONFIG, "config");
    case "danaco-config-edycja": return widokZPakietuNaZadanie(t, "widokEdycjiConfig", OPIS_PAKIETU_CONFIG, "config");
    case "pomoc": return widokPomoc(t);
    case "profil": return widokProfil();
    case "strony": return widokStrony();
    case "cel-strony": return widokCelStrony(t);
    case "dodaj-serwer": return widokDodajSerwer();
    case "poczta": return widokPoczta();
    case "poczta-konto": return widokKontaPoczty(t);
    case "poczta-domena": return widokDomenyPoczty(t);
    case "poczta-skrzynka": return widokSkrzynki(t);
    // Karta „Drukarka” jest pakietem na żądanie „printer”: kod widoków drukarki nie jest częścią strony głównej.
    case "printer": return widokZPakietuNaZadanie(t, "printerView", OPIS_PAKIETU_DRUKARKI, "printer");
    case "odwiedziny": return widokZPakietuNaZadanie(t, "widokOdwiedziny", OPIS_PAKIETU_ODWIEDZIN);
    case "odwiedziny-wizyta": return widokZPakietuNaZadanie(t, "widokWizytyOdwiedzin", OPIS_PAKIETU_ODWIEDZIN);
    case "pliki": return widokPliki(t);
    case "edycja": return widokEdycji(t);
    case "konfiguracja": return widokKonfiguracji(t);
    case "terminal": return widokTerminal(t);
    default: return widokBrak(t, t.serwer && !kolejnoscSerwerow().includes(t.serwer) ? "Serwera " + t.serwer + " nie ma w danych." : null);
  }
}
