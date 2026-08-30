# Planowanie tras i harmonogramowanie floty dronów dostawczych

Projekt pracy inżynierskiej Wiktora Grzybowskiego: symulacyjne porównanie
algorytmu nearest neighbor i prostego algorytmu genetycznego w statycznym,
deterministycznym problemie dostaw. Aktualna wersja pakietu to `0.6.1`.

## Zakres projektu

Model wykorzystuje euklidesową mapę 2D, jeden wspólny magazyn i niewielką,
heterogeniczną flotę. Dostawa ma identyfikator, współrzędne, masę oraz czas
obsługi. Dron ma prędkość, zasięg, udźwig, limit dostaw, czas dostępności i
`turnaround_time_min`. Jedna misja może zawierać wiele dostaw, jeden dron może
wykonać wiele kolejnych misji, a każda misja wraca do magazynu. Każda dostawa
ma zostać przydzielona dokładnie raz.

Rozwiązanie ma strukturę `TripPlan -> DroneSchedule -> Solution`. Nearest
neighbor stanowi szybki baseline, a algorytm genetyczny jest metodą
ulepszającą. Oba algorytmy są badane osobno dla:

- `total_distance` — łącznego dystansu wszystkich misji w km,
- `makespan` — czasu zakończenia całego harmonogramu w min.

Kilometry i minuty nie są łączone w arbitralną sumę. `empty_distance_km` jest
metryką dodatkową i nie jest ponownie dodawany do pełnego dystansu. Raportowane
są też wykonalność, liczba misji i czas obliczeń. Pole `priority` pozostaje w
danych, lecz nie wpływa na główne porównanie NN–GA.

Projekt obsługuje scenariusze JSON, bazę SQLite, wizualizacje tras i
harmonogramów, deterministyczny generator benchmarku, strojenie GA, wznawialny
runner oraz analizę statystyczną.

Poza zakresem głównej wersji pozostają: szczegółowy model energii, pogoda i
wiatr, przeszkody i kolizje, strefy zakazu lotów, rzeczywiste mapy i GPS, okna
czasowe, dynamiczne zamówienia, uczenie maszynowe, GUI i loty rzeczywistych
dronów. Są to wyłącznie możliwe przyszłe rozszerzenia.

## Instalacja

Wymagany jest Python 3.11 lub nowszy.

PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

CMD:

```bat
py -3.11 -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Testy i kontrola składni:

```powershell
python -m pytest -q
python -m compileall -q src tests
```

## Demonstracje

```powershell
python run_demo.py run data/scenarios/medium.json --algorithm both `
  --objective total_distance --output results/demo_distance

python run_demo.py run data/scenarios/medium.json --algorithm both `
  --objective makespan --output results/demo_makespan
```

Katalog demonstracji zawiera pliki JSON rozwiązań, mapy tras, wykresy
harmonogramów, zbieżność GA i `comparison.csv`. Demonstracje są
deterministyczne dla seeda 42, ale nie stanowią wyników końcowego badania.

## Pełny przepływ badawczy

Benchmark zawiera 24 scenariusze strojenia i 60 scenariuszy testowych. Jego
integralność należy sprawdzać przed każdym długim etapem:

```powershell
python run_demo.py validate-benchmark data/generated `
  --protocol config/experiment.json
```

Walidator kontroluje manifest, SHA-256, liczebności, seedy, metadane, wartości
numeryczne, liczbę dostaw i dronów oraz indywidualną wykonalność dostaw. Kod
wyjścia 0 oznacza pełną zgodność.

Przed długim eksperymentem należy uruchomić diagnostyczny preflight:

```powershell
python run_demo.py preflight --protocol config/experiment.json `
  --scenarios data/generated --output results/preflight
```

Preflight używa jednej instancji `n=10`, obu celów, NN i dwóch krótkich
uruchomień GA; sprawdza zapis, resume oraz diagnostyczną analizę z tabelami i
wykresami. Nie modyfikuje `data/generated` ani `results/baseline`.

Pełne strojenie zostało ukończone i zamrożone: 1440/1440 uruchomień GA
wyłącznie na splicie `tuning`, bez użycia splitu `test`. Dla `makespan`
wybrano `candidate_05`, a dla `total_distance` — `candidate_03`. Szczegółowe
wyniki i regułę wyboru opisuje dokument
[WYNIKI_STROJENIA](docs/WYNIKI_STROJENIA.md).

Poniższa komenda służy do odtworzenia strojenia w nowym katalogu; nie należy
uruchamiać jej ponownie w zamrożonym `results/tuning`. Długi proces może trwać
wiele godzin. Przed startem repozytorium musi być czyste — polecenie odmówi
pracy, gdy śledzone lub staged pliki różnią się od `HEAD`. Nie należy edytować
śledzonych plików podczas eksperymentu.

PowerShell:

```powershell
python run_demo.py tune data/generated --protocol config/experiment.json `
  --output results/tuning
```

CMD:

```bat
python run_demo.py tune data/generated ^
  --protocol config/experiment.json ^
  --output results/tuning
```

Siatka obejmuje sześciu kandydatów: trzy pary
`population_size–generations` (`60–200`, `80–150`, `100–120`) oraz
`mutation_rate` 0,15 i 0,30. Każdy kandydat ma nominalny budżet około 12 000
żądań oceny. Jest to analiza wpływu `mutation_rate` i kompromisu
`population_size–generations` przy podobnym budżecie, a nie niezależna
identyfikacja czystego wpływu obu parametrów.

Na początku polecenie wypisuje liczbę istniejących i oczekiwanych wierszy oraz
tryb nowego uruchomienia albo resume. Po każdym zakończonym uruchomieniu
pojawia się jeden wiersz postępu z procentem, scenariuszem, celem, kandydatem,
powtórzeniem, czasem i ETA. Nie jest drukowany postęp pojedynczych pokoleń.
Początkowe ETA może być niestabilne, dopóki nie zakończy się kilka uruchomień
GA i nie powstanie reprezentatywna średnia czasu.

Po `Ctrl+C` wszystkie ukończone wiersze pozostają zapisane. Niedokończone
uruchomienie zostanie wykonane od początku po ponownym wywołaniu identycznej
komendy. Częściowy CSV nie tworzy konfiguracji zamrożonej ani końcowych
wykresów strojenia.

Kompletność strojenia należy potwierdzić poleceniem:

```bat
python run_demo.py validate-tuning results/tuning ^
  --scenarios data/generated ^
  --protocol config/experiment.json
```

Audyt jest historyczny: sprawdza source commit i hashe, ale nie wymaga tego
samego aktualnego `HEAD`, systemu operacyjnego ani bezwzględnej ścieżki
manifestu. Resume niedokończonego strojenia pozostaje ścisłe i wymaga
identycznego środowiska oraz commita. Poprawny wynik kończy się komunikatem
`Strojenie kompletne: 1440/1440` i tworzy deterministyczny
`tuning_validation.json`. Walidator sprawdza schemat, wszystkie kombinacje,
seedy, konfiguracje, budżety, duplikaty, wartości liczbowe, snapshot, manifest,
commit i brak ścieżek splitu `test`. Ponownie wylicza także ranking kandydatów
i porównuje wszystkie zamrożone artefakty oraz ich SHA-256.

Końcowy benchmark jest przygotowany, ale nie został jeszcze uruchomiony.
Przewidywany czas na tym komputerze to około 64 godziny. CLI wymaga czystego
repozytorium z prawidłowym `HEAD`, obu celów, dokładnie 30 powtórzeń i zwalidowanego
`selected_ga_config.json`; domyślnej konfiguracji GA nie można przypadkowo użyć.

### Checklista przed każdą sesją benchmarku

- aktywuj właściwe `.venv`,
- sprawdź czyste repozytorium Git i prawidłowy `HEAD`,
- podłącz zasilacz,
- wyłącz usypianie i hibernację na czas sesji,
- nie edytuj śledzonych plików podczas uruchomienia,
- pozostaw benchmark sekwencyjny — bez równoległości,
- używaj zalecanych partii po 200 nowych rekordów,
- wznawiaj zawsze tę samą komendą i tym samym katalogiem wyników,
- nie zmieniaj wersji Pythona ani zależności pomiędzy sesjami,
- po każdej partii skopiuj `raw_results.csv` i `run_snapshot.json` w bezpieczne
  miejsce bez modyfikowania plików oryginalnych.

Uruchomienie ciągłe w CMD:

```bat
python run_demo.py benchmark data/generated --split test ^
  --protocol config/experiment.json ^
  --tuned-config results/tuning/selected_ga_config.json ^
  --output results/benchmark_test
```

Benchmark można bezpiecznie dzielić na sesje, ograniczając wyłącznie liczbę
nowych, w pełni zapisanych wierszy. W kolejnej sesji można podać inną wartość:

```bat
python run_demo.py benchmark data/generated --split test ^
  --protocol config/experiment.json ^
  --tuned-config results/tuning/selected_ga_config.json ^
  --output results/benchmark_test ^
  --max-new-rows 200
```

`--max-new-rows` nie zmienia kolejności, seedów, snapshotu ani wyników.
Po `Ctrl+C` lub końcu partii identyczna komenda wznawia pracę od pierwszego
brakującego pełnego wiersza. Częściowy katalog zawiera tylko
`raw_results.csv` i `run_snapshot.json`; raport końcowy nie powstaje.
Nagłówek i każdy kompletny rekord CSV są utrwalane przez `flush()` i
`os.fsync()` przed oznaczeniem rekordu jako ukończonego. Operacje zapisu nie
wchodzą do `runtime_sec`, który nadal mierzy wyłącznie wykonanie algorytmu.
Początkowe ETA benchmarku może się wyraźnie zmieniać do czasu zakończenia kilku
uruchomień GA.

Domyślny protokół daje 60 scenariuszy × 2 cele × (1 NN + 30 GA), czyli 3720
wierszy. Po zakończeniu kompletność należy potwierdzić:

```bat
python run_demo.py validate-results results/benchmark_test ^
  --scenarios data/generated ^
  --protocol config/experiment.json ^
  --tuned-config results/tuning/selected_ga_config.json
```

Walidator kontroluje wszystkie klucze, seedy, konfiguracje, metadane,
metryki, liczniki GA, snapshot i hashe. Dopiero kompletne 3720/3720 tworzy
deterministyczny `benchmark_validation.json`. Końcowa analiza:

```powershell
python run_demo.py analyze results/benchmark_test/raw_results.csv `
  --output results/benchmark_test/analysis
```

CLI analizy domyślnie wymaga zgodnego `benchmark_validation.json`, jego statusu
`complete`, liczności 3720/3720 oraz zgodnego SHA-256 `raw_results.csv`.
Niezależnie analiza kontroluje dokładnie jeden NN i 30 zgodnych uruchomień GA
na każdy scenariusz i cel. Flaga
`--allow-incomplete` służy wyłącznie diagnostyce; raporty i wykresy są wtedy
jednoznacznie oznaczone jako niekońcowe. Mediana 30 wyników GA jest liczona
przed sparowaniem z pojedynczym wynikiem NN.

## Wznawianie i odtwarzalność

Polecenia `tune` i `benchmark` domyślnie wznawiają zgodny katalog wynikowy.
Oba długie polecenia odmawiają startu także wtedy, gdy Git lub prawidłowy
`HEAD` są niedostępne; błąd następuje przed utworzeniem plików wynikowych.
Snapshot wiąże wyniki z pełnym protokołem i konfiguracją, hashem manifestu,
hashami scenariuszy, wersją generatora, commitem Git, Pythonem, platformą oraz
wersjami projektu, NumPy i SciPy. Zapisuje też `git_tracked_dirty`, obejmujące
zmiany śledzone i staged względem `HEAD`, lecz ignorujące nieśledzone wyniki.
Zmiana któregokolwiek z tych elementów powoduje odmowę wznowienia.
`--no-resume` wymaga pustego katalogu wynikowego. Po zmianie kodu lub danych
trzeba najpierw zatwierdzić kod i wskazać nowy katalog wyników.

## Pliki wynikowe

Najważniejsze katalogi mają odrębne znaczenie:

- `results/baseline` — historyczny punkt kontrolny, nie wynik końcowy,
- `results/demo_distance` i `results/demo_makespan` — demonstracje,
- `results/preflight` — wyłącznie diagnostyka przed eksperymentem,
- `results/tuning` — zamrożone 1440/1440 wyników, snapshot, sześciu kandydatów,
  wykresy wrażliwości, wybrane konfiguracje i raport integralności,
- `results/benchmark_test` — przyszły właściwy benchmark na splicie `test`.

Podczas pracy strojenie zapisuje `tuning_raw_results.csv` i
`tuning_snapshot.json`. Dopiero po kompletnych 1440 wierszach tworzy
`tuning_candidates.csv`, `tuning_summary.json`, `selected_ga_config.json`,
`tuning_sensitivity.png`, `tuning_runtime.png` i
`tuning_validation.json`. Analiza tworzy raport Markdown,
JSON statystyk, tabele ogólne/czynnikowe/runtime/wykonalności oraz sześć wykresów
porównawczych. Wszystkie wykresy mają polskie opisy, jawne jednostki i co
najmniej 220 DPI.

## Plan dokumentacji pracy

Właściwa praca inżynierska powstanie po zamknięciu kodu, benchmarku i końcowej
analizy. Źródłem będą pliki `.tex`, bibliografia będzie przechowywana w pliku
`.bib`, a wykresy i diagramy zostaną dołączone jako pliki graficzne.
Rezultatem będzie również skompilowany PDF. Katalog `thesis/` zostanie
utworzony dopiero na tym etapie, a struktura LaTeX-a będzie dopasowana do
oficjalnego szablonu lub wymagań uczelni. Obecny plik DOCX jest wyłącznie
metryczką tematu i materiałem źródłowym, nie szablonem właściwej pracy.

Szczegóły znajdują się w [wynikach strojenia](docs/WYNIKI_STROJENIA.md),
[modelu badawczym](docs/MODEL_BADAWCZY.md),
[protokole eksperymentu](docs/PROTOKOL_EKSPERYMENTU.md),
[stanie bieżącym](docs/STAN_BIEZACY.md) i
[planie projektu](docs/PLAN_PROJEKTU.md).
