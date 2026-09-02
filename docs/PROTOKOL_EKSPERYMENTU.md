# Protokół eksperymentu 1.0.0

## Zasada nadrzędna

Split `tuning` służy wyłącznie do wyboru parametrów GA. Strojenie 1440/1440
zostało ukończone i zamrożone: `candidate_03` dla `total_distance` oraz
`candidate_05` dla `makespan`. Split `test` nie został wykorzystany w tym
wyborze. Kod strojenia waliduje ścieżki i nie odczytuje scenariuszy testowych.

## Benchmark i integralność

Pełny układ czynnikowy obejmuje rozmiary 10, 25 i 50 dostaw, rozkłady
`uniform` i `clustered` oraz profile ograniczeń `normal` i `tight`. Dwie
repliki każdej kombinacji tworzą 24 instancje tuningowe, a pięć replik — 60
instancji testowych. Splity mają rozłączne seedy.

`manifest.json` przechowuje nazwę pliku, split, czynniki, replikę, seed, wersje
i SHA-256. Przed tuningiem, benchmarkiem i preflightem walidator sprawdza:

- dokładne liczebności i zgodność z protokołem,
- istnienie i SHA-256 każdego pliku,
- unikalne nazwy i seedy oraz rozłączność splitów,
- zgodność wszystkich metadanych pliku z manifestem,
- dokładną liczbę dostaw i dronów,
- poprawność wartości numerycznych,
- indywidualną wykonalność każdej dostawy dla przynajmniej jednego drona,
- izolację ścieżek tuningu od splitu testowego.

Zmiana zakresów generatora wymaga nowej wersji generatora i ponownego
utworzenia obu splitów.

## Strojenie GA

Siatka ma sześciu kandydatów:

| `population_size` | `generations` | `mutation_rate` | nominalny budżet |
|---:|---:|---:|---:|
| 60 | 200 | 0,15 | 12 000 |
| 60 | 200 | 0,30 | 12 000 |
| 80 | 150 | 0,15 | 12 000 |
| 80 | 150 | 0,30 | 12 000 |
| 100 | 120 | 0,15 | 12 000 |
| 100 | 120 | 0,30 | 12 000 |

Pozostałe parametry są jawnie zamrożone. Układ bada wpływ `mutation_rate` oraz
kompromis `population_size–generations` przy podobnym maksymalnym budżecie. Nie
pozwala osobno przypisać czystego efektu liczebności populacji i liczby pokoleń.

Każdy kandydat ma pięć powtórzeń na każdej instancji tuningowej i dla obu
celów. Konfigurację wybiera się według kolejności:

1. najwyższa wykonalność,
2. najniższa mediana względnego nadmiaru celu z median scenariuszowych,
3. niższa mediana runtime,
4. stabilny `candidate_id`.

Pełne strojenie obejmuje 1440 zapisanych wierszy. CLI pokazuje postęp i ETA po
każdym uruchomieniu, a przerwanie zachowuje ukończone wiersze. Resume najpierw
waliduje każdy istniejący rekord i odrzuca duplikaty, obce konfiguracje, seedy
oraz odwołania do splitu `test`. Konfiguracje i wykresy strojenia są tworzone
dopiero po ścisłym potwierdzeniu kompletności przez `validate-tuning`.
Historyczny audyt sprawdza source commit, manifest, 24 hashe scenariuszy,
surowe wyniki, ponownie wyliczony ranking i wszystkie artefakty, lecz nie
wymaga identycznego bieżącego HEAD, systemu ani ścieżki bezwzględnej.

## Benchmark testowy i odtwarzalność

Dla każdego z 60 scenariuszy i obu celów NN jest wykonywany raz, a GA 30 razy z
niezależnymi, zapisanymi seedami. Powstaje 120 wierszy NN i 3600 wierszy GA,
łącznie 3720. Benchmark ukończono i zamrożono na commicie źródłowym
`f4fe56c5ac2c167046207978ef0664f43eb1f8e7` z wersją projektu `0.6.1`.
Wszystkie rekordy są wykonalne, a liczba nieprzydzielonych dostaw wynosi 0.

CLI finalnego benchmarku wymaga obu celów, 30 powtórzeń, repozytorium Git z
prawidłowym i czystym `HEAD` oraz zwalidowanego `selected_ga_config.json`.
Brak Git lub HEAD zatrzymuje polecenie przed utworzeniem wyników. Benchmark
może zapisywać wynik
sekwencyjnie w partiach przez `--max-new-rows`; parametr ten nie należy do
konfiguracji naukowej i nie zmienia kolejności ani seedów. Każdy resume
waliduje wszystkie istniejące rekordy. Dopiero pełne 3720/3720 tworzy
`benchmark_validation.json` z hashami CSV, snapshotu i konfiguracji.

Generowanie i resume pozostają ścisłe: wymagają identycznego czystego commita,
konfiguracji, danych, protokołu i środowiska. Po zamrożeniu wyników publiczne
`validate-results` działa historycznie i tylko do odczytu. Nie porównuje
bieżącego `HEAD`, platformy ani wersji Pythona ze snapshotem, ale nadal
sprawdza wszystkie rekordy, unikalność, seedy, konfiguracje, protokół, hashe
scenariuszy, wybraną konfigurację, CSV i snapshot, zapisany source Git SHA oraz
`source_git_tracked_dirty=false`. Jeżeli `.git` jest dostępny, potwierdza
istnienie commita źródłowego. W archiwum bez `.git` zgłasza brak tej jednej
możliwości, nie pomijając żadnej kontroli integralności danych.

Po nagłówku i każdym kompletnym rekordzie runner wykonuje zapis, `flush()` i
`os.fsync()`, a dopiero potem aktualizuje checkpoint i postęp. Trwały zapis
nie jest wliczany do `runtime_sec`. Uszkodzony rekord lub snapshot nie jest
automatycznie obcinany ani naprawiany — resume odmawia kontynuowania.

Snapshot zapisuje SHA-256 manifestu i wszystkich użytych scenariuszy, commit
Git, wersję Pythona, platformę, wersję projektu, NumPy i SciPy, pełny protokół,
konfiguracje celu i GA, stan `git_tracked_dirty` oraz czas rozpoczęcia UTC.
Resume porównuje wszystkie te dane poza czasem rozpoczęcia i odmawia połączenia
wyników po zmianie manifestu, scenariusza, konfiguracji, protokołu, generatora,
commita, stanu śledzonych plików lub środowiska. Nieśledzone pliki wynikowe nie
są traktowane jako zmiana kodu.

## Analiza statystyczna

CLI analizy końcowej wymaga najpierw kompletnego `benchmark_validation.json`
zgodnego z SHA-256 surowego CSV. Analiza wymaga dla każdego scenariusza i celu dokładnie jednego wyniku
NN, 30 wyników GA, pełnego zestawu seedów i jednej zgodnej konfiguracji GA.
Niepełne dane są odrzucane. `--allow-incomplete` dopuszcza wyłącznie jawnie
diagnostyczny raport i nie ukrywa uruchomień niewykonalnych.

Dla scenariusza 30 wyników GA jest najpierw agregowanych medianą, a dopiero ta
wartość jest parowana z NN. Dla każdego celu raport obejmuje liczbę par, mediany
NN i GA, medianę oraz kwartyle różnic `NN - GA`, IQR, medianę poprawy
procentowej, deterministyczny bootstrapowy 95% CI mediany różnic, dwustronny
`scipy.stats.wilcoxon`, surowe i skorygowane metodą Holma p-value, korelację
rangowo-biseryjną, runtime i jego stosunek, wykonalność, pusty dystans oraz
liczbę misji. Dodatnia różnica i dodatnia wielkość efektu oznaczają przewagę GA.

Przekroje według rozmiaru, rozkładu przestrzennego i profilu ograniczeń są
eksploracyjne. Ich p-value otrzymują korektę Holma w jawnych rodzinach
porównań.

Końcową analizę wykonano na komplecie 3720/3720 rekordów. Utworzyła 120 par
scenariusz–cel, pięć tabel CSV, podsumowanie JSON, raport Markdown i sześć
wykresów. Wyniki i ich interpretację zawiera `docs/WYNIKI_BENCHMARKU.md`.

## Artefakty

Strojenie zapisuje surowe wyniki, zestawienie kandydatów, wybrane konfiguracje i
dwa wykresy. Analiza zapisuje raport techniczny Markdown, JSON, pięć tabel CSV
oraz sześć wykresów. Wykresy mają polskie podpisy, jednostki km/min/s, osobne
panele celów i 240 DPI; wszystkie zostały sprawdzone wizualnie przed
zamrożeniem.

Przed długim uruchomieniem preflight wykonuje krótki przepływ na jednej
instancji `n=10`, sprawdza oba cele, NN, dwa uruchomienia GA, zapis, resume,
diagnostyczną analizę oraz komplet przykładowych tabel i wykresów.
