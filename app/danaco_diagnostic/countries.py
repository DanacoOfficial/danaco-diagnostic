# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Polskie nazwy krajów dla kodów ISO 3166-1 (alfa-2) zwracanych przez bazę lokalizacji, oraz kilku polskich miast.

Baza DB-IP nie zawiera nazw polskich; strona pokazuje nazwę z tej tabeli, a nieznany kod pokazuje jako kod.
"""

NAZWY_KRAJOW: dict[str, str] = {
    "AD": "Andora", "AE": "Zjednoczone Emiraty Arabskie", "AF": "Afganistan", "AG": "Antigua i Barbuda", "AI": "Anguilla",
    "AL": "Albania", "AM": "Armenia", "AO": "Angola", "AQ": "Antarktyda", "AR": "Argentyna", "AS": "Samoa Amerykańskie",
    "AT": "Austria", "AU": "Australia", "AW": "Aruba", "AX": "Wyspy Alandzkie", "AZ": "Azerbejdżan",
    "BA": "Bośnia i Hercegowina", "BB": "Barbados", "BD": "Bangladesz", "BE": "Belgia", "BF": "Burkina Faso", "BG": "Bułgaria",
    "BH": "Bahrajn", "BI": "Burundi", "BJ": "Benin", "BL": "Saint-Barthélemy", "BM": "Bermudy", "BN": "Brunei", "BO": "Boliwia",
    "BQ": "Bonaire", "BR": "Brazylia", "BS": "Bahamy", "BT": "Bhutan", "BW": "Botswana", "BY": "Białoruś", "BZ": "Belize",
    "CA": "Kanada", "CC": "Wyspy Kokosowe", "CD": "Demokratyczna Republika Konga", "CF": "Republika Środkowoafrykańska",
    "CG": "Kongo", "CH": "Szwajcaria", "CI": "Wybrzeże Kości Słoniowej", "CK": "Wyspy Cooka", "CL": "Chile", "CM": "Kamerun",
    "CN": "Chiny", "CO": "Kolumbia", "CR": "Kostaryka", "CU": "Kuba", "CV": "Republika Zielonego Przylądka", "CW": "Curaçao",
    "CX": "Wyspa Bożego Narodzenia", "CY": "Cypr", "CZ": "Czechy", "DE": "Niemcy", "DJ": "Dżibuti", "DK": "Dania",
    "DM": "Dominika", "DO": "Dominikana", "DZ": "Algieria", "EC": "Ekwador", "EE": "Estonia", "EG": "Egipt", "EH": "Sahara Zachodnia",
    "ER": "Erytrea", "ES": "Hiszpania", "ET": "Etiopia", "FI": "Finlandia", "FJ": "Fidżi", "FK": "Falklandy", "FM": "Mikronezja",
    "FO": "Wyspy Owcze", "FR": "Francja", "GA": "Gabon", "GB": "Wielka Brytania", "GD": "Grenada", "GE": "Gruzja",
    "GF": "Gujana Francuska", "GG": "Guernsey", "GH": "Ghana", "GI": "Gibraltar", "GL": "Grenlandia", "GM": "Gambia",
    "GN": "Gwinea", "GP": "Gwadelupa", "GQ": "Gwinea Równikowa", "GR": "Grecja", "GT": "Gwatemala", "GU": "Guam",
    "GW": "Gwinea Bissau", "GY": "Gujana", "HK": "Hongkong", "HN": "Honduras", "HR": "Chorwacja", "HT": "Haiti", "HU": "Węgry",
    "ID": "Indonezja", "IE": "Irlandia", "IL": "Izrael", "IM": "Wyspa Man", "IN": "Indie", "IO": "Brytyjskie Terytorium Oceanu Indyjskiego",
    "IQ": "Irak", "IR": "Iran", "IS": "Islandia", "IT": "Włochy", "JE": "Jersey", "JM": "Jamajka", "JO": "Jordania", "JP": "Japonia",
    "KE": "Kenia", "KG": "Kirgistan", "KH": "Kambodża", "KI": "Kiribati", "KM": "Komory", "KN": "Saint Kitts i Nevis",
    "KP": "Korea Północna", "KR": "Korea Południowa", "KW": "Kuwejt", "KY": "Kajmany", "KZ": "Kazachstan", "LA": "Laos",
    "LB": "Liban", "LC": "Saint Lucia", "LI": "Liechtenstein", "LK": "Sri Lanka", "LR": "Liberia", "LS": "Lesotho", "LT": "Litwa",
    "LU": "Luksemburg", "LV": "Łotwa", "LY": "Libia", "MA": "Maroko", "MC": "Monako", "MD": "Mołdawia", "ME": "Czarnogóra",
    "MF": "Saint-Martin", "MG": "Madagaskar", "MH": "Wyspy Marshalla", "MK": "Macedonia Północna", "ML": "Mali", "MM": "Mjanma",
    "MN": "Mongolia", "MO": "Makau", "MP": "Mariany Północne", "MQ": "Martynika", "MR": "Mauretania", "MS": "Montserrat",
    "MT": "Malta", "MU": "Mauritius", "MV": "Malediwy", "MW": "Malawi", "MX": "Meksyk", "MY": "Malezja", "MZ": "Mozambik",
    "NA": "Namibia", "NC": "Nowa Kaledonia", "NE": "Niger", "NF": "Norfolk", "NG": "Nigeria", "NI": "Nikaragua", "NL": "Holandia",
    "NO": "Norwegia", "NP": "Nepal", "NR": "Nauru", "NU": "Niue", "NZ": "Nowa Zelandia", "OM": "Oman", "PA": "Panama", "PE": "Peru",
    "PF": "Polinezja Francuska", "PG": "Papua-Nowa Gwinea", "PH": "Filipiny", "PK": "Pakistan", "PL": "Polska",
    "PM": "Saint-Pierre i Miquelon", "PN": "Pitcairn", "PR": "Portoryko", "PS": "Palestyna", "PT": "Portugalia", "PW": "Palau",
    "PY": "Paragwaj", "QA": "Katar", "RE": "Reunion", "RO": "Rumunia", "RS": "Serbia", "RU": "Rosja", "RW": "Rwanda",
    "SA": "Arabia Saudyjska", "SB": "Wyspy Salomona", "SC": "Seszele", "SD": "Sudan", "SE": "Szwecja", "SG": "Singapur",
    "SH": "Święta Helena", "SI": "Słowenia", "SJ": "Svalbard i Jan Mayen", "SK": "Słowacja", "SL": "Sierra Leone", "SM": "San Marino",
    "SN": "Senegal", "SO": "Somalia", "SR": "Surinam", "SS": "Sudan Południowy", "ST": "Wyspy Świętego Tomasza i Książęca",
    "SV": "Salwador", "SX": "Sint Maarten", "SY": "Syria", "SZ": "Eswatini", "TC": "Turks i Caicos", "TD": "Czad",
    "TG": "Togo", "TH": "Tajlandia", "TJ": "Tadżykistan", "TK": "Tokelau", "TL": "Timor Wschodni", "TM": "Turkmenistan",
    "TN": "Tunezja", "TO": "Tonga", "TR": "Turcja", "TT": "Trynidad i Tobago", "TV": "Tuvalu", "TW": "Tajwan", "TZ": "Tanzania",
    "UA": "Ukraina", "UG": "Uganda", "US": "Stany Zjednoczone", "UY": "Urugwaj", "UZ": "Uzbekistan", "VA": "Watykan",
    "VC": "Saint Vincent i Grenadyny", "VE": "Wenezuela", "VG": "Brytyjskie Wyspy Dziewicze", "VI": "Wyspy Dziewicze Stanów Zjednoczonych",
    "VN": "Wietnam", "VU": "Vanuatu", "WF": "Wallis i Futuna", "WS": "Samoa", "XK": "Kosowo", "YE": "Jemen", "YT": "Majotta",
    "ZA": "Republika Południowej Afryki", "ZM": "Zambia", "ZW": "Zimbabwe",
}

# Kody krajów w Search Console to trzyliterowe kody ISO 3166-1 (alfa-3).
KODY_ALFA3: dict[str, str] = {
    "AFG": "AF", "ALB": "AL", "DZA": "DZ", "ASM": "AS", "AND": "AD", "AGO": "AO", "AIA": "AI", "ATA": "AQ", "ATG": "AG",
    "ARG": "AR", "ARM": "AM", "ABW": "AW", "AUS": "AU", "AUT": "AT", "AZE": "AZ", "BHS": "BS", "BHR": "BH", "BGD": "BD",
    "BRB": "BB", "BLR": "BY", "BEL": "BE", "BLZ": "BZ", "BEN": "BJ", "BMU": "BM", "BTN": "BT", "BOL": "BO", "BES": "BQ",
    "BIH": "BA", "BWA": "BW", "BRA": "BR", "IOT": "IO", "VGB": "VG", "BRN": "BN", "BGR": "BG", "BFA": "BF", "BDI": "BI",
    "KHM": "KH", "CMR": "CM", "CAN": "CA", "CPV": "CV", "CYM": "KY", "CAF": "CF", "TCD": "TD", "CHL": "CL", "CHN": "CN",
    "CXR": "CX", "CCK": "CC", "COL": "CO", "COM": "KM", "COK": "CK", "CRI": "CR", "HRV": "HR", "CUB": "CU", "CUW": "CW",
    "CYP": "CY", "CZE": "CZ", "COD": "CD", "DNK": "DK", "DJI": "DJ", "DMA": "DM", "DOM": "DO", "ECU": "EC", "EGY": "EG",
    "SLV": "SV", "GNQ": "GQ", "ERI": "ER", "EST": "EE", "ETH": "ET", "FLK": "FK", "FRO": "FO", "FJI": "FJ", "FIN": "FI",
    "FRA": "FR", "GUF": "GF", "PYF": "PF", "GAB": "GA", "GMB": "GM", "GEO": "GE", "DEU": "DE", "GHA": "GH", "GIB": "GI",
    "GRC": "GR", "GRL": "GL", "GRD": "GD", "GLP": "GP", "GUM": "GU", "GTM": "GT", "GGY": "GG", "GIN": "GN", "GNB": "GW",
    "GUY": "GY", "HTI": "HT", "HND": "HN", "HKG": "HK", "HUN": "HU", "ISL": "IS", "IND": "IN", "IDN": "ID", "IRN": "IR",
    "IRQ": "IQ", "IRL": "IE", "IMN": "IM", "ISR": "IL", "ITA": "IT", "CIV": "CI", "JAM": "JM", "JPN": "JP", "JEY": "JE",
    "JOR": "JO", "KAZ": "KZ", "KEN": "KE", "KIR": "KI", "XKK": "XK", "KWT": "KW", "KGZ": "KG", "LAO": "LA", "LVA": "LV",
    "LBN": "LB", "LSO": "LS", "LBR": "LR", "LBY": "LY", "LIE": "LI", "LTU": "LT", "LUX": "LU", "MAC": "MO", "MKD": "MK",
    "MDG": "MG", "MWI": "MW", "MYS": "MY", "MDV": "MV", "MLI": "ML", "MLT": "MT", "MHL": "MH", "MTQ": "MQ", "MRT": "MR",
    "MUS": "MU", "MYT": "YT", "MEX": "MX", "FSM": "FM", "MDA": "MD", "MCO": "MC", "MNG": "MN", "MNE": "ME", "MSR": "MS",
    "MAR": "MA", "MOZ": "MZ", "MMR": "MM", "NAM": "NA", "NRU": "NR", "NPL": "NP", "NLD": "NL", "NCL": "NC", "NZL": "NZ",
    "NIC": "NI", "NER": "NE", "NGA": "NG", "NIU": "NU", "NFK": "NF", "PRK": "KP", "MNP": "MP", "NOR": "NO", "OMN": "OM",
    "PAK": "PK", "PLW": "PW", "PSE": "PS", "PAN": "PA", "PNG": "PG", "PRY": "PY", "PER": "PE", "PHL": "PH", "PCN": "PN",
    "POL": "PL", "PRT": "PT", "PRI": "PR", "QAT": "QA", "COG": "CG", "REU": "RE", "ROU": "RO", "RUS": "RU", "RWA": "RW",
    "BLM": "BL", "SHN": "SH", "KNA": "KN", "LCA": "LC", "MAF": "MF", "SPM": "PM", "VCT": "VC", "WSM": "WS", "SMR": "SM",
    "STP": "ST", "SAU": "SA", "SEN": "SN", "SRB": "RS", "SYC": "SC", "SLE": "SL", "SGP": "SG", "SXM": "SX", "SVK": "SK",
    "SVN": "SI", "SLB": "SB", "SOM": "SO", "ZAF": "ZA", "KOR": "KR", "SSD": "SS", "ESP": "ES", "LKA": "LK", "SDN": "SD",
    "SUR": "SR", "SJM": "SJ", "SWZ": "SZ", "SWE": "SE", "CHE": "CH", "SYR": "SY", "TWN": "TW", "TJK": "TJ", "TZA": "TZ",
    "THA": "TH", "TLS": "TL", "TGO": "TG", "TKL": "TK", "TON": "TO", "TTO": "TT", "TUN": "TN", "TUR": "TR", "TKM": "TM",
    "TCA": "TC", "TUV": "TV", "VIR": "VI", "UGA": "UG", "UKR": "UA", "ARE": "AE", "GBR": "GB", "USA": "US", "URY": "UY",
    "UZB": "UZ", "VUT": "VU", "VAT": "VA", "VEN": "VE", "VNM": "VN", "WLF": "WF", "ESH": "EH", "YEM": "YE", "ZMB": "ZM",
    "ZWE": "ZW", "ALA": "AX",
}

NAZWY_MIAST_POLSKICH: dict[str, str] = {
    "Warsaw": "Warszawa", "Krakow": "Kraków", "Lodz": "Łódź", "Wroclaw": "Wrocław", "Poznan": "Poznań", "Gdansk": "Gdańsk",
    "Szczecin": "Szczecin", "Bydgoszcz": "Bydgoszcz", "Lublin": "Lublin", "Bialystok": "Białystok", "Katowice": "Katowice",
    "Gdynia": "Gdynia", "Czestochowa": "Częstochowa", "Radom": "Radom", "Torun": "Toruń", "Sosnowiec": "Sosnowiec",
    "Rzeszow": "Rzeszów", "Kielce": "Kielce", "Gliwice": "Gliwice", "Zabrze": "Zabrze", "Olsztyn": "Olsztyn", "Bielsko-Biala": "Bielsko-Biała",
    "Bytom": "Bytom", "Zielona Gora": "Zielona Góra", "Rybnik": "Rybnik", "Ruda Slaska": "Ruda Śląska", "Opole": "Opole",
    "Tychy": "Tychy", "Gorzow Wielkopolski": "Gorzów Wielkopolski", "Elblag": "Elbląg", "Plock": "Płock", "Walbrzych": "Wałbrzych",
    "Wloclawek": "Włocławek", "Tarnow": "Tarnów", "Chorzow": "Chorzów", "Koszalin": "Koszalin", "Kalisz": "Kalisz",
    "Legnica": "Legnica", "Grudziadz": "Grudziądz", "Slupsk": "Słupsk", "Nowy Sacz": "Nowy Sącz", "Jaworzno": "Jaworzno",
    "Jelenia Gora": "Jelenia Góra", "Konin": "Konin", "Piotrkow Trybunalski": "Piotrków Trybunalski", "Siedlce": "Siedlce",
    "Pila": "Piła", "Lubin": "Lubin", "Inowroclaw": "Inowrocław", "Ostrow Wielkopolski": "Ostrów Wielkopolski", "Suwalki": "Suwałki",
    "Stargard": "Stargard", "Gniezno": "Gniezno", "Ostrowiec Swietokrzyski": "Ostrowiec Świętokrzyski", "Siemianowice Slaskie": "Siemianowice Śląskie",
    "Glogow": "Głogów", "Pabianice": "Pabianice", "Leszno": "Leszno", "Zory": "Żory", "Zamosc": "Zamość", "Pruszkow": "Pruszków",
}


NAZWY_JEZYKOW: dict[str, str] = {
    "pl": "polski", "en": "angielski", "de": "niemiecki", "fr": "francuski", "es": "hiszpański", "it": "włoski", "ru": "rosyjski", "uk": "ukraiński",
    "cs": "czeski", "sk": "słowacki", "nl": "niderlandzki", "pt": "portugalski", "sv": "szwedzki", "no": "norweski", "nb": "norweski", "da": "duński",
    "fi": "fiński", "tr": "turecki", "zh": "chiński", "ja": "japoński", "ko": "koreański", "ar": "arabski", "he": "hebrajski", "hu": "węgierski",
    "ro": "rumuński", "bg": "bułgarski", "hr": "chorwacki", "sr": "serbski", "sl": "słoweński", "lt": "litewski", "lv": "łotewski", "et": "estoński",
    "el": "grecki", "hi": "hindi", "id": "indonezyjski", "vi": "wietnamski", "th": "tajski", "be": "białoruski",
}


def nazwa_kraju(kod: str | None) -> str:
    if not kod:
        return "Nieznany kraj"
    return NAZWY_KRAJOW.get(kod.upper(), kod.upper())


def nazwa_kraju_alfa3(kod: str | None) -> str:
    if not kod:
        return "Nieznany kraj"
    alfa2 = KODY_ALFA3.get(kod.upper())
    return nazwa_kraju(alfa2) if alfa2 else kod.upper()


def nazwa_miasta(miasto: str | None) -> str:
    if not miasto:
        return "Nieznane miasto"
    # DB-IP podaje dzielnice jako „Warsaw (Praga-Północ)”: tłumaczy się sama nazwa miasta przed nawiasem.
    nazwa, nawias, reszta = miasto.partition(" (")
    return NAZWY_MIAST_POLSKICH.get(nazwa, nazwa) + nawias + reszta
