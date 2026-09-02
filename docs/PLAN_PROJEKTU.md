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

## ETAP 5 — UKOŃCZONY: PRZYGOTOWANIE I STROJENIE

- widoczny postęp, ETA, checkpoint i bezpieczne resume,
- blokada długich poleceń przy zmienionych śledzonych plikach Git,
- ścisła walidacja częściowych rekordów przed wznowieniem,
- pełne strojenie 1440/1440 uruchomień wyłącznie na splicie `tuning`,
- walidacja kompletności poleceniem `validate-tuning`,
- wybór i zamrożenie `candidate_03` dla `total_distance` oraz `candidate_05`
  dla `makespan`,
- historyczny audyt wyników i hashe wszystkich zamrożonych artefaktów.

Split `test` nie został użyty do żadnej decyzji strojenia. Wyniki opisuje
`docs/WYNIKI_STROJENIA.md`.

## ETAP 6 — UKOŃCZONY: BENCHMARK I ANALIZA KOŃCOWA

- właściwy benchmark na 60 scenariuszach splitu `test`,
- jeden wynik NN i 30 niezależnych uruchomień GA na scenariusz i cel,
- 120 rekordów NN, 3600 rekordów GA i 3720/3720 rekordów łącznie,
- kompletna analiza 120 par scenariusz–cel,
- pięć tabel CSV, podsumowanie JSON, raport Markdown i sześć wykresów,
- interpretacja naukowa w `docs/WYNIKI_BENCHMARKU.md`,
- 100% wykonalności i 0 nieprzydzielonych dostaw,
- brak zmian modelu lub algorytmów po poznaniu wyników testowych.

## ETAP 7 — UKOŃCZONY: CODE FREEZE

- pełna kontrola testów, składni, zależności i walidatorów,
- zamrożenie surowego CSV, snapshotu i raportu benchmarku wraz z SHA-256,
- historyczna walidacja kompletnego benchmarku po zmianie bieżącego `HEAD`,
- zachowanie ścisłych zabezpieczeń generowania i resume,
- wersja `0.6.1` wskazana jako źródło benchmarku, a `0.7.0` jako wersja
  raportująca i walidująca,
- archiwum końcowego commita bez plików tymczasowych.

## ETAP 8 — NASTĘPNY: PRACA INŻYNIERSKA W LATEX-U

- katalog `thesis/` powstanie dopiero po zakończeniu kodu, benchmarku i
  końcowej analizy,
- dokument źródłowy będzie składał się z plików `.tex`,
- bibliografia będzie przechowywana w pliku `.bib`,
- wykresy i diagramy będą dołączane jako pliki graficzne,
- rezultatem będzie skompilowany PDF,
- struktura zostanie dopasowana do oficjalnego szablonu lub wymagań uczelni,
- zakres obejmie literaturę, model, architekturę, algorytmy, metodologię,
  wyniki, ograniczenia i wnioski.

W tym etapie nie utworzono jeszcze plików LaTeX ani katalogu `thesis/`.
Istniejący DOCX jest
wyłącznie metryczką tematu i materiałem źródłowym, a nie szablonem pracy.
2-opt, insertion i repair nie należą do głównego algorytmu; można je rozważyć
wyłącznie jako przyszłe warianty po zakończeniu badania głównego.
