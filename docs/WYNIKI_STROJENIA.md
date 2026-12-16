# Wyniki strojenia GA

Strojenie wykonano wyłącznie na 24 scenariuszach ze zbioru `tuning`.
Zapisano komplet 1440 wyników i wszystkie rozwiązania były wykonalne. Łączny
czas uruchomień wyniósł około 23 godziny i 22 minuty.

## Porównanie kandydatów

Niższy względny nadmiar oznacza wynik bliższy najlepszemu kandydatowi w danym
scenariuszu.

| Cel | Kandydat | Populacja | Pokolenia | Mutacja | Mediana nadmiaru | Mediana czasu |
|---|---|---:|---:|---:|---:|---:|
| makespan | 01 | 60 | 200 | 0,15 | 1,3203% | 24,807 s |
| makespan | 02 | 60 | 200 | 0,30 | 0,4167% | 25,259 s |
| makespan | 03 | 80 | 150 | 0,15 | 0,7580% | 31,449 s |
| makespan | 04 | 80 | 150 | 0,30 | 0,0840% | 36,419 s |
| **makespan** | **05** | **100** | **120** | **0,15** | **0,0762%** | **41,405 s** |
| makespan | 06 | 100 | 120 | 0,30 | 0,0839% | 43,131 s |
| dystans | 01 | 60 | 200 | 0,15 | 1,2336% | 27,740 s |
| dystans | 02 | 60 | 200 | 0,30 | 0,3967% | 32,751 s |
| **dystans** | **03** | **80** | **150** | **0,15** | **0,0970%** | **41,482 s** |
| dystans | 04 | 80 | 150 | 0,30 | 1,4901% | 41,808 s |
| dystans | 05 | 100 | 120 | 0,15 | 0,3651% | 42,146 s |
| dystans | 06 | 100 | 120 | 0,30 | 1,3279% | 46,878 s |

## Zamrożone konfiguracje

| Parametr | Dystans: candidate_03 | Makespan: candidate_05 |
|---|---:|---:|
| `population_size` | 80 | 100 |
| `generations` | 150 | 120 |
| `crossover_rate` | 0,90 | 0,90 |
| `mutation_rate` | 0,15 | 0,15 |
| `tournament_size` | 3 | 3 |
| `elite_size` | 4 | 4 |
| `stagnation_generations` | 45 | 45 |

Wynik strojenia nie jest porównaniem NN z GA. Służy jedynie do wyboru
parametrów przed otwarciem zbioru testowego. Właściwe porównanie znajduje się
w `docs/WYNIKI_BENCHMARKU.md`.

Manifest użyty w strojeniu ma SHA-256
`f93b7afc4a05e2bbc0b76f83c05ad144cfb9451b8363a2424e894214d0e1aa6f`.
Zbiór `test` nie uczestniczył w wyborze konfiguracji.
