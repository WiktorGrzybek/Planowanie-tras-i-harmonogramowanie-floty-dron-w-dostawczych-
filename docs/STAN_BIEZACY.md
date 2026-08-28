# Stan bieżący projektu

## Wersja 0.4.0 — przygotowanie finalnego protokołu

Ukończono model wielomisyjny `TripPlan -> DroneSchedule -> Solution`, obsługę
wielu kolejnych misji jednego drona, `turnaround_time_min`, osobne cele
`total_distance` i `makespan`, JSON, SQLite, CLI oraz wizualizacje tras i
harmonogramów. Nearest neighbor i GA respektują ograniczenia każdej misji, a
priorytet dostawy nie wpływa na główne porównanie.

Gotowa infrastruktura badawcza obejmuje:

- deterministyczny generator 24 instancji tuningowych i 60 testowych,
- manifest z SHA-256, rozłączne seedy i pełny walidator integralności,
- runner z checkpointem po każdym wierszu i ścisłym snapshotem danych,
  konfiguracji, protokołu, środowiska oraz commita Git,
- wznowienie odrzucające zmieniony manifest, scenariusz lub konfigurację,
- sześciu kandydatów GA o nominalnym budżecie 12 000 ocen każdy,
- wybór konfiguracji osobno dla obu celów, tylko na splicie `tuning`,
- rejestrację pokoleń, wszystkich żądań fitness, unikalnych chromosomów i early
  stopping,
- analizę agregującą 30 powtórzeń GA medianą przed parowaniem z NN,
- test Wilcoxona z SciPy, korelację rangowo-biseryjną, bootstrapowy CI i
  korektę Holma,
- ścisłą kontrolę kompletności i jawny tryb diagnostyczny
  `--allow-incomplete`,
- automatyczne raporty, tabele, wykresy strojenia i wyników,
- polecenie preflight sprawdzające krótki przepływ wraz z resume.

`results/baseline`, `results/demo_distance`, `results/demo_makespan` i
`results/preflight` nie są wynikami końcowego eksperymentu. Preflight jest
wyraźnie diagnostyczny.

## Następne kroki

1. Ponownie zaudytować kod, protokół i założenia generatora.
2. Uruchomić pełne strojenie wyłącznie na 24 instancjach `tuning`.
3. Zamrozić osobne konfiguracje dla dystansu i makespanu.
4. Uruchomić benchmark testowy dający 3720 wierszy.
5. Wykonać końcową analizę i dopiero potem rozpocząć dokument pracy w Wordzie.

Na obecnym etapie nie uruchomiono pełnego strojenia, właściwego benchmarku ani
końcowej analizy. Nie utworzono też dokumentu DOCX pracy inżynierskiej.
