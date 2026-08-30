# Wyniki strojenia algorytmu genetycznego

Strojenie rozpoczęto 29 sierpnia 2026 r. (UTC) na commicie źródłowym
`f5d811a5fc9cc4e32e192a7847c44d26db9f9d13`. Użyty manifest ma SHA-256
`f93b7afc4a05e2bbc0b76f83c05ad144cfb9451b8363a2424e894214d0e1aa6f`.
Schemat eksperymentu wynosił dokładnie 24 scenariusze × 2 cele × 6 kandydatów ×
5 powtórzeń = 1440 uruchomień. Wszystkie 1440 uruchomień były wykonalne.
Suma `runtime_sec` wyniosła 84 121,291 s, czyli około 23,367 godziny.

## Zestawienie kandydatów

Mediana względnego nadmiaru celu jest liczona z median scenariuszowych. Wartość
0% oznacza wynik równy najlepszemu kandydatowi w każdym scenariuszu.

| cel | kandydat | populacja | pokolenia | mutacja | budżet | wykonalność | mediana nadmiaru [%] | mediana runtime [s] | wybór |
|---|---|---:|---:|---:|---:|---:|---:|---:|:---:|
| makespan | candidate_01 | 60 | 200 | 0,15 | 12 000 | 100% | 1,3203 | 24,807 |  |
| makespan | candidate_02 | 60 | 200 | 0,30 | 12 000 | 100% | 0,4167 | 25,259 |  |
| makespan | candidate_03 | 80 | 150 | 0,15 | 12 000 | 100% | 0,7580 | 31,449 |  |
| makespan | candidate_04 | 80 | 150 | 0,30 | 12 000 | 100% | 0,0840 | 36,419 |  |
| makespan | candidate_05 | 100 | 120 | 0,15 | 12 000 | 100% | 0,0762 | 41,405 | **tak** |
| makespan | candidate_06 | 100 | 120 | 0,30 | 12 000 | 100% | 0,0839 | 43,131 |  |
| total_distance | candidate_01 | 60 | 200 | 0,15 | 12 000 | 100% | 1,2336 | 27,740 |  |
| total_distance | candidate_02 | 60 | 200 | 0,30 | 12 000 | 100% | 0,3967 | 32,751 |  |
| total_distance | candidate_03 | 80 | 150 | 0,15 | 12 000 | 100% | 0,0970 | 41,482 | **tak** |
| total_distance | candidate_04 | 80 | 150 | 0,30 | 12 000 | 100% | 1,4901 | 41,808 |  |
| total_distance | candidate_05 | 100 | 120 | 0,15 | 12 000 | 100% | 0,3651 | 42,146 |  |
| total_distance | candidate_06 | 100 | 120 | 0,30 | 12 000 | 100% | 1,3279 | 46,878 |  |

Dla `makespan` kandydaci 04, 05 i 06 uzyskali bardzo zbliżone wyniki.
`candidate_05` został wybrany ściśle według reguły zadeklarowanej przed
eksperymentem; wyboru nie zmieniano post hoc.

## Zamrożone konfiguracje

| parametr | total_distance: candidate_03 | makespan: candidate_05 |
|---|---:|---:|
| `population_size` | 80 | 100 |
| `generations` | 150 | 120 |
| `crossover_rate` | 0,9 | 0,9 |
| `mutation_rate` | 0,15 | 0,15 |
| `tournament_size` | 3 | 3 |
| `elite_size` | 4 | 4 |
| `stagnation_generations` | 45 | 45 |
| `initialization` | random | random |
| `seed` w szablonie | 42 | 42 |

Reguła wyboru miała kolejność: najwyższa wykonalność, najniższa mediana
względnego nadmiaru celu liczona z median scenariuszowych, niższa mediana
runtime, a następnie stabilny `candidate_id`.

Wartość `seed=42` w `selected_ga_config.json` jest wyłącznie wartością
szablonową. Benchmark zastępuje ją deterministycznym seedem każdego
uruchomienia. Odpowiadające sobie powtórzenia obu celów korzystają z tego
samego seeda jako common random numbers. Seedy są unikalne wśród 30 powtórzeń
danego scenariusza i celu, a oba cele są analizowane osobno.

Split `test` nie został odczytany ani wykorzystany do wyboru parametrów.
Strojenie nie jest końcowym porównaniem NN–GA; takie porównanie powstanie
dopiero po pełnym benchmarku testowym i jego walidacji 3720/3720.
