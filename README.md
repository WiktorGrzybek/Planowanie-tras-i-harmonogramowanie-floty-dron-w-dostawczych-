# Wielomisyjne planowanie tras floty dronów

Projekt pracy inżynierskiej dotyczący statycznego i deterministycznego
planowania tras heterogenicznej floty dronów. Każdy dron może wykonać wiele
misji magazyn–klienci–magazyn, rozdzielonych czasem przygotowania.

## Model i porównywane algorytmy

Rozwiązanie ma strukturę `TripPlan -> DroneSchedule -> Solution`. Ograniczenia
zasięgu, udźwigu i liczby klientów są sprawdzane osobno dla każdej misji.
Nearest neighbor i algorytm genetyczny są porównywane osobno dla:

- `total_distance` — łącznego dystansu wszystkich misji,
- `makespan` — czasu zakończenia całego harmonogramu.

Kilometry i minuty nie są łączone w ważoną sumę. Priorytet dostawy jest zachowany
w modelu danych, ale nie wpływa na algorytmy w badaniu głównym. Domyślna
inicjalizacja GA jest losowa i niezależna od NN.

## Instalacja i testy

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pytest -q
```

## Demonstracje

```powershell
python run_demo.py run data/scenarios/medium.json --algorithm both `
  --objective total_distance --output results/demo_distance

python run_demo.py run data/scenarios/medium.json --algorithm both `
  --objective makespan --output results/demo_makespan
```

Parametry domyślne są w `config/default.json`; flagi CLI mogą je jawnie
nadpisać. Każdy katalog demonstracji zawiera:

- `nearest_neighbor.json`, `nearest_neighbor.png` i
  `nearest_neighbor_schedule.png`,
- `genetic_algorithm.json`, `genetic_algorithm.png` i
  `genetic_algorithm_schedule.png`,
- `convergence.png` oraz `comparison.csv`.

Wykresy `*_schedule.png` pokazują misje i kreskowane przerwy techniczne. Oba
zestawy są deterministyczne dla seeda 42, ale nie są wynikami końcowymi pracy.

## Pełny proces badawczy

Wygenerowanie deterministycznych zbiorów (24 tuningowe + 60 testowych):

```powershell
python run_demo.py generate-benchmark --protocol config/experiment.json `
  --output data/generated
```

Strojenie wyłącznie na zbiorze tuningowym:

```powershell
python run_demo.py tune data/generated --output results/tuning
```

Badanie testowe z konfiguracjami wybranymi osobno dla obu celów:

```powershell
python run_demo.py benchmark data/generated --split test `
  --tuned-config results/tuning/selected_ga_config.json `
  --output results/benchmark_test
```

Domyślny protokół daje 60 scenariuszy × 2 cele × (1 NN + 30 GA), czyli 3720
wierszy. Runner zapisuje każdy ukończony przebieg i bezpiecznie wznawia pracę.

Analiza wyników:

```powershell
python run_demo.py analyze results/benchmark_test/raw_results.csv `
  --output results/benchmark_test/analysis
```

Najpierw liczona jest mediana 30 uruchomień GA dla każdego scenariusza. Dopiero
te 60 wartości jest parowanych z 60 wynikami NN, co zapobiega pseudoreplikacji.

Szczegóły znajdują się w
[modelu badawczym](docs/MODEL_BADAWCZY.md) i
[protokole eksperymentu](docs/PROTOKOL_EKSPERYMENTU.md).

`results/baseline` i katalogi demonstracyjne nie zawierają wyników końcowego
eksperymentu pracy.
