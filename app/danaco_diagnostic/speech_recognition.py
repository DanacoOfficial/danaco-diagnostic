# Copyright (c) 2026 Danaco Official | Danaco Holding Group Sp. z o.o. All rights reserved.
# Use is subject to license terms: see the LICENSE file or https://www.danaco-group.pl
# https://github.com/DanacoOfficial | support@danaco-group.pl
"""Rozpoznawanie mowy w środowisku Pythona programu „python-mowa” (faster-whisper); nie importuje reszty programu diagnostyki.

Pierwszy wiersz standardowego wejścia to parametry (JSON: model, jezyk, watki), reszta wejścia to nagranie (WebM/Opus, MP4,
WAV). Wynik to jeden wiersz JSON `{"tekst": ..., "czas_nagrania_s": ...}` na standardowym wyjściu.
"""

import io
import json
import sys

MAKS_PARAMETROW_B = 4096
MAKS_NAGRANIA_B = 8 * 1024 * 1024  # zapas ponad limit usługi (asystent.MAKS_NAGRANIA_B): ten skrypt nie zna ustawień usługi


# Whisper na ciszy i szumie „słyszy” zdania z napisów do filmów, których nikt nie wypowiedział (np. „Dzięki za oglądanie!”);
# takie wyniki trafiały do asystenta jako pytania.
WYMYSLONE_NAPISY = (
    "dzięki za oglądanie", "dziękuję za oglądanie", "dzięki za uwagę", "napisy wykonane przez", "napisy stworzone przez",
    "subskrybuj", "zasubskrybuj", "do zobaczenia w następnym", "tłumaczenie i napisy", "amara.org",
)
PROG_BRAKU_MOWY = 0.6
PROG_PEWNOSCI = -1.0


def segment_z_mowa(segment) -> bool:
    """Segment, który model sam ocenia jako ciszę o niskiej pewności, nie jest mową."""
    return not (segment.no_speech_prob > PROG_BRAKU_MOWY and segment.avg_logprob < PROG_PEWNOSCI)


def wymyslony_napis(tekst: str) -> bool:
    maly = tekst.lower().strip(" .!?…")
    return bool(maly) and any(fraza in maly for fraza in WYMYSLONE_NAPISY) and len(maly) <= 60


def main() -> int:
    parametry = json.loads(sys.stdin.buffer.readline(MAKS_PARAMETROW_B))
    nagranie = sys.stdin.buffer.read(MAKS_NAGRANIA_B + 1)
    if not nagranie or len(nagranie) > MAKS_NAGRANIA_B:
        print(json.dumps({"tekst": "", "czas_nagrania_s": 0.0}))
        return 0
    from faster_whisper import WhisperModel

    model = WhisperModel(str(parametry["model"]), device="cpu", compute_type="int8", cpu_threads=int(parametry.get("watki", 8)))
    # Nagranie uszkodzone albo bez mowy daje pusty tekst, a nie błąd: strona pokazuje wtedy „Nie usłyszałem nic wyraźnego”.
    try:
        segmenty, informacje = model.transcribe(
            io.BytesIO(nagranie), language=str(parametry.get("jezyk", "pl")), beam_size=1, vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 400}, condition_on_previous_text=False, without_timestamps=True,
        )
        tekst = " ".join(segment.text.strip() for segment in segmenty if segment_z_mowa(segment)).strip()
        if wymyslony_napis(tekst):
            tekst = ""
        czas = round(float(informacje.duration), 2)
    except Exception:  # noqa: BLE001 — zob. komentarz wyżej
        tekst, czas = "", 0.0
    print(json.dumps({"tekst": tekst, "czas_nagrania_s": czas}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
