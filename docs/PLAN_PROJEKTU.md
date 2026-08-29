# Techniczny plan całego projektu

Plan obejmuje pełny zakres metryczki projektu. README i status tego pliku
należy aktualizować równolegle przy każdym etapie.

## ETAP 1 — UKOŃCZONY

- baseline w Git,
- podstawowy model i oba algorytmy,
- JSON, SQLite, CLI, raporty i wizualizacje.

## ETAP 2 — UKOŃCZONY

- `TripPlan -> DroneSchedule -> Solution`,
- wiele misji jednego drona,
- `turnaround_time_min`,
- osobne `total_distance` i `makespan`,
- poprawki obliczania makespanu i średniej populacji,
- walidacja chromosomów i danych,
- wykres harmonogramu.

## ETAP 3 — UKOŃCZONY

- generator deterministycznych instancji,
- 24 scenariusze tuningowe,
- 60 scenariuszy testowych,
- rozłączne seedy i manifest SHA-256,
- runner ze wznowieniem i snapshotem,
- infrastruktura strojenia i analizy.

## ETAP 4 — UKOŃCZONY

- kontrola integralności benchmarku,
- protokół 6 kandydatów o równym nominalnym budżecie,
- kompletność analizy statystycznej i SciPy,
- automatyczne tabele i wykresy,
- testy przedeksperymentalne i diagnostyczny preflight.

## ETAP 5 — AKTUALNIE REALIZOWANY: PRZYGOTOWANIE I STROJENIE

- widoczny postęp, ETA, checkpoint i bezpieczne resume,
- blokada długich poleceń przy zmienionych śledzonych plikach Git,
- ścisła walidacja częściowych rekordów przed wznowieniem,
- pełne strojenie 1440 uruchomień wyłącznie na splicie `tuning`,
- walidacja kompletności poleceniem `validate-tuning`,
- wybór i zamrożenie konfiguracji osobno dla `total_distance` i `makespan`.

Kod przygotowujący długie uruchomienie jest gotowy, ale właściwe 1440
uruchomień użytkownik wykona ręcznie w CMD. Split `test` nie może wpływać na
żadną decyzję strojenia.

## ETAP 6 — BENCHMARK I ANALIZA KOŃCOWA

- benchmark na 60 scenariuszach splitu `test`,
- 30 niezależnych uruchomień GA na scenariusz i cel,
- 3720 wierszy wyników,
- analiza statystyczna i finalne wykresy.

Etap pozostaje zablokowany do czasu ukończenia i zamrożenia strojenia.

## ETAP 7 — CODE FREEZE

- wszystkie testy,
- odtworzenie eksperymentu z README,
- brak krytycznych błędów,
- zamrożenie kodu i danych.

## ETAP 8 — PRACA INŻYNIERSKA W LATEX-U

- katalog `thesis/` powstanie dopiero po zakończeniu kodu, benchmarku i
  końcowej analizy,
- dokument źródłowy będzie składał się z plików `.tex`,
- bibliografia będzie przechowywana w pliku `.bib`,
- wykresy i diagramy będą dołączane jako pliki graficzne,
- rezultatem będzie skompilowany PDF,
- struktura zostanie dopasowana do oficjalnego szablonu lub wymagań uczelni,
- zakres obejmie literaturę, model, architekturę, algorytmy, metodologię,
  wyniki, ograniczenia i wnioski.

Nie tworzymy teraz plików LaTeX ani katalogu `thesis/`. Istniejący DOCX jest
wyłącznie metryczką tematu i materiałem źródłowym, a nie szablonem pracy.
2-opt, insertion i repair nie należą do głównego algorytmu; można je rozważyć
wyłącznie jako przyszłe warianty po zakończeniu badania głównego.
