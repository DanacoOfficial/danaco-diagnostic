// Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
// Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
// https://github.com/DanacoOfficial | support@danaco-group.pl
export const ODCZYTY_OBSZAROW = {};

export const ODCZYTY_PIERWSZE = {};

export const KONTEKSTY_ZARZADZANIA = {
  "usun-konto": {
    tytul: "Usunąć konto?", przycisk: "Usuń konto", ryzyko: { poziom: "wysokie", powod: "Konto i jego uprawnienia przestaną istnieć." },
    cofniecie: "Katalog domowy wraca z kosza w eksploratorze plików, ale samo konto trzeba założyć od nowa.", coSieStanie: ["Konto zniknie z systemu, a jego katalog domowy trafi do kosza."],
  },
  "ustaw-haslo-konta": {
    tytul: "Ustawić hasło konta?", przycisk: "Ustaw hasło", ryzyko: { poziom: "wysokie", powod: "Każdy, kto zna nowe hasło, może zalogować się na to konto." },
    cofniecie: "Hasła nie da się odczytać ani przywrócić. Kolejne hasło ustawia się tym samym przyciskiem.", coSieStanie: ["Dotychczasowe hasło konta przestanie działać."],
  },
  "utworz-konto": {
    tytul: "Założyć konto?", przycisk: "Załóż konto", ryzyko: { poziom: "niskie", powod: "Nowe konto bez hasła i kluczy niczego nie otwiera." },
    cofniecie: "Konto można zablokować na tej stronie; usunięcie konta i jego plików robi się ręcznie na serwerze.",
    coSieStanie: ["Powstanie konto z własną grupą i katalogiem domowym, bez hasła i bez kluczy SSH."],
  },
  "zablokuj-konto": {
    tytul: "Zablokować konto?", przycisk: "Zablokuj konto", ryzyko: { poziom: "srednie", powod: "Każdy, kto korzysta z tego konta, straci dostęp do serwera." },
    cofniecie: "Przycisk „Odblokuj” przywraca logowanie.", coSieStanie: ["Konto nie zaloguje się już ani hasłem, ani kluczem SSH."],
  },
  "odblokuj-konto": {
    tytul: "Odblokować konto?", przycisk: "Odblokuj konto", ryzyko: { poziom: "niskie", powod: "Przywraca wcześniejszy dostęp do konta." },
    cofniecie: "Konto można zablokować ponownie.", coSieStanie: ["Konto znów zaloguje się tymi samymi hasłami i kluczami co przed blokadą."],
  },
  "dodaj-konto-do-grupy": {
    tytul: "Dodać konto do grupy?", przycisk: "Dodaj do grupy", ryzyko: { poziom: "niskie", powod: "Grupa daje dostęp do plików i programów jej przypisanych." },
    cofniecie: "Przycisk „Usuń z grupy” cofa dodanie.", coSieStanie: ["Konto zyska uprawnienia wybranej grupy."],
  },
  "usun-konto-z-grupy": {
    tytul: "Usunąć konto z grupy?", przycisk: "Usuń z grupy", ryzyko: { poziom: "srednie", powod: "Programy konta mogą stracić dostęp do plików i urządzeń grupy." },
    cofniecie: "Przycisk „Dodaj do grupy” przywraca członkostwo.", coSieStanie: ["Konto straci uprawnienia wybranej grupy."],
  },
};
