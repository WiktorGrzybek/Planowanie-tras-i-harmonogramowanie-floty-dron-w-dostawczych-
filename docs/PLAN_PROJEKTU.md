# Techniczny plan całego projektu

Plan obejmuje pełny zakres metryczki projektu, a nie harmonogram sezonowy.
README i status tego pliku należy aktualizować równolegle przy każdym etapie.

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

## ETAP 4 — AKTUALNIE REALIZOWANY

- kontrola integralności benchmarku,
- dopracowanie strojenia parametrów,
- kompletność analizy statystycznej,
- tabele i wykresy wyników,
- testy przedeksperymentalne.

## ETAP 5 — DO WYKONANIA PO PONOWNYM AUDYCIE

- pełne strojenie wyłącznie na splicie `tuning`,
- wybór konfiguracji osobno dla `total_distance` i `makespan`,
- zamrożenie konfiguracji.

## ETAP 6 — DO WYKONANIA

- końcowy benchmark na 60 scenariuszach testowych,
- 30 niezależnych uruchomień GA na scenariusz i cel,
- 3720 wierszy wyników,
- analiza statystyczna i finalne wykresy.

## ETAP 7 — CODE FREEZE

- wszystkie testy,
- odtworzenie eksperymentu z README,
- brak krytycznych błędów,
- zamrożenie kodu i danych.

## ETAP 8 — PRACA INŻYNIERSKA

- Word powstanie dopiero po końcowych wynikach,
- literatura, model, architektura, algorytmy, metodologia, wyniki,
  ograniczenia i wnioski.

Nie tworzymy jeszcze dokumentu DOCX pracy inżynierskiej. 2-opt, insertion i
repair nie należą do głównego algorytmu; można je rozważyć wyłącznie jako
przyszłe warianty po zakończeniu badania głównego.
