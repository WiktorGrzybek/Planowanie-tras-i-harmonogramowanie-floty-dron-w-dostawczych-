# Planowanie tras i harmonogramowanie floty dronów

[Praca inżynierska (PDF)](thesis/main.pdf) · [Prezentacja (PPTX)](presentation/seminarium_drony.pptx) · [Wyniki badań](docs/WYNIKI_BENCHMARKU.md) · [Źródła LaTeX](thesis/README.md)

Projekt pracy inżynierskiej Wiktora Grzybowskiego. Program porównuje dwie
metody planowania dostaw wykonywanych przez niewielką, heterogeniczną flotę
dronów:

- **NN** — szybka i deterministyczna heurystyka najbliższego sąsiada,
- **GA** — algorytm genetyczny, który przeszukuje wiele kolejności dostaw.

Obie metody korzystają z tego samego modelu misji, sprawdzania ograniczeń
i sposobu obliczania metryk. Badanie rozpatruje osobno:

- `total_distance` — łączną długość wszystkich misji w kilometrach,
- `makespan` — czas zakończenia ostatniej misji w minutach.

Repozytorium zawiera kod, testy, scenariusze, zamrożone wyniki eksperymentu,
pracę w LaTeX-u i prezentację seminaryjną. Lokalny planer Lotnia jest częścią
wersji `0.8.0`. Wyniki badawcze pochodzą z wersji `0.6.1`.

## Uruchomienie w pięć minut

Wymagany jest Python 3.11 lub nowszy. Poniższe kroki uruchamiają krótką
demonstrację. Nie wykonują ponownie wielogodzinnego strojenia ani benchmarku.

### 1. Pobierz projekt

Na GitHubie wybierz **Code → Download ZIP** i rozpakuj pobrany plik.
Otwórz terminal w folderze zawierającym `run_demo.py` i `pyproject.toml`.

Jeśli masz zainstalowany Git, możesz od razu pobrać projekt z historią
eksperymentu i wejść do jego katalogu.

```text
git clone https://github.com/WiktorGrzybek/Planowanie-tras-i-harmonogramowanie-floty-dron-w-dostawczych-.git inzynierka
cd inzynierka
```

### 2. Utwórz środowisko

PowerShell:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
```

CMD:

```bat
py -3.11 -m venv .venv
call .venv\Scripts\activate.bat
```

Linux lub macOS:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

### 3. Zainstaluj zależności i sprawdź projekt

```text
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
python -m pytest -q
```

### 4. Otwórz planer i wyznacz pierwsze trasy

```text
python run_demo.py gui
```

W Windows po wykonaniu kroków 1–3 możesz też dwukrotnie kliknąć plik
[`planer.cmd`](planer.cmd) w folderze projektu.

1. W przeglądarce otworzy się **Lotnia**. Pozostaw scenariusz **Mały**,
   **Porównanie NN i GA**, cel **Czas zakończenia floty** i ziarno **42**.
2. Kliknij **Wyznacz trasy**. Przełączaj **NN** i **GA** nad mapą. Romb to
   magazyn, kółka to odbiorcy, a kolor trasy wskazuje drona. Każda misja kończy
   się powrotem do magazynu.
3. Przejdź do **Harmonogramu** i przełączaj NN oraz GA. Oś czasu ma tę samą
   skalę dla obu planów. Koniec ostatniego paska oznacza powrót całej floty.
   W tym przykładzie dla NN ostatni wraca D2 po **27,29 min**, a dla GA
   ostatni wraca D1 po **22,86 min**. Kolumna **Obliczenia** podaje osobno
   czas pracy programu w sekundach.
4. Wróć do mapy. Kliknij **P01**, zmień masę z 0,8 na **4 kg**, zastosuj
   zmianę i ponownie wyznacz trasy. Obie metody wskażą P01 jako dostawę bez
   przydziału. Czerwony punkt na mapie wskazuje paczkę, a pod tabelą zobaczysz
   przyczynę. Największy udźwig w tym przykładzie to 3,2 kg.
5. W zakładce **Flota** wybierz **D1**, zwiększ udźwig do **5 kg** i przelicz
   plan. Możesz również dodawać własne dostawy opcją **Dodaj na mapie**,
   zmieniać zasięg, prędkość i dostępność dronów albo przełączyć cel na
   **Łączny dystans floty**.
6. Kliknij **Zapisz JSON**, aby zachować własny przykład.
   **Wczytaj JSON** przywraca jego dane i pozwala ponownie wyznaczyć trasy.
   Zakończ pracę, naciskając **Ctrl+C** w terminalu.

Planer działa na tym komputerze. Jeśli karta nie otworzy się automatycznie,
skopiuj do przeglądarki adres wypisany w terminalu. Polecenie
`python run_demo.py gui --no-browser --port 8080` ustala adres
`http://127.0.0.1:8080/`. Planer obsługuje maksymalnie 30 dostaw i 8 dronów.
W demonstracji GA używa 24 osobników i prawdopodobieństwa mutacji 0,25.
Kończy obliczenia po 35 pokoleniach lub po 12 pokoleniach bez poprawy. Trasy zależą od danych,
celu i ziarna. Czas obliczeń może się różnić między uruchomieniami.

![Plan dostaw w aplikacji Lotnia](thesis/figures/gui_plan.png)

### 5. Zapisz wyniki demonstracji z terminala

```text
python run_demo.py run data/scenarios/medium.json --algorithm both --objective total_distance --output results/my_first_run
```

W katalogu `results/my_first_run` powstaną rozwiązania JSON, mapy tras,
harmonogramy, wykres zbieżności oraz krótkie porównanie CSV.

## Jak rozumieć działanie programu

Scenariusz zawiera jeden magazyn, dostawy i drony. Dostawa ma położenie, masę
i czas obsługi. Dron ma prędkość, zasięg, udźwig, limit dostaw na misję, czas
dostępności i czas przygotowania do kolejnej misji.

Rozwiązanie ma prostą hierarchię:

```text
Solution
└── DroneSchedule      harmonogram jednego drona
    └── TripPlan       misja: magazyn, dostawy, magazyn
        └── Delivery   obsługiwana przesyłka
```

W kompletnym planie każda dostawa występuje dokładnie raz. Jedna misja może obsłużyć kilka dostaw,
a jeden dron może wykonać kilka kolejnych misji.

NN wybiera w każdym kroku najlepszy wykonalny ruch i nie cofa wcześniejszych
decyzji. GA zapisuje kolejność dostaw jako permutację. Dekoder GA zamienia
tę kolejność w misje, pilnując zasięgu, udźwigu i limitu dostaw.

## Najczęstsze polecenia

```text
python run_demo.py --help
python run_demo.py run --help
```

| Polecenie | Zastosowanie |
|---|---|
| `gui` | interaktywny planer z mapą, harmonogramem i edycją scenariusza |
| `run` | krótka demonstracja NN, GA albo obu metod |
| `init-db` | zapis scenariuszy JSON do lokalnej bazy SQLite |
| `validate-benchmark` | kontrola scenariuszy i manifestu |
| `validate-tuning` | kontrola kompletu 1440 wyników strojenia |
| `validate-results` | kontrola kompletu 3720 wyników benchmarku |
| `analyze` | ponowne utworzenie tabel i wykresów bez uruchamiania algorytmów |
| `preflight` | krótka diagnostyka całego przepływu |

Polecenia `generate-benchmark`, `tune` i `benchmark` służą do odtwarzania
pełnego eksperymentu. Nie są potrzebne do zwykłego zapoznania się z projektem.

## Weryfikacja zamrożonego badania

Pełne strojenie i benchmark zostały już wykonane. Ich spójność można sprawdzić
bez ponownego uruchamiania algorytmów:

```text
python run_demo.py validate-benchmark data/generated --protocol config/experiment.json

python run_demo.py validate-tuning results/tuning --scenarios data/generated --protocol config/experiment.json

python run_demo.py validate-results results/benchmark_test --scenarios data/generated --protocol config/experiment.json --tuned-config results/tuning/selected_ga_config.json
```

Oczekiwane wyniki to odpowiednio 24 scenariusze strojenia i 60 testowych,
`1440/1440` rekordów strojenia oraz `3720/3720` rekordów benchmarku.
W kopii pobranej jako ZIP nie ma historii Git. W takim przypadku walidator
informuje, że nie może sprawdzić istnienia źródłowego commita.

Analizę można odtworzyć w nowym katalogu:

```text
python run_demo.py analyze results/benchmark_test/raw_results.csv --output results/analysis_recreated
```

To polecenie nie uruchamia NN ani GA.

Zgodność 120 par NN i GA z surowymi wynikami, liczbę zwycięstw i remisów
oraz zmienność wyników GA z rozdziału 7 można sprawdzić poleceniem
`python thesis/sprawdz_wyniki.py`.

## Najważniejsze wyniki

- oba algorytmy uzyskały 100% wykonalnych rozwiązań,
- w 58 z 60 scenariuszy GA skrócił czas do ostatniego powrotu. Mediana poprawy
  wyniosła 14,19% i różnica była statystycznie istotna,
- dla dystansu mediana poprawy GA wyniosła 6,58%, ale wynik ogólny nie był
  statystycznie istotny,
- przy 50 dostawach NN tworzył krótsze trasy we wszystkich 20 scenariuszach,
- stosunek median czasu obliczeń GA do NN wyniósł około 834 dla czasu
  zakończenia i 933 dla dystansu.

Wniosek jest więc warunkowy: GA wyraźnie poprawia harmonogram, lecz nie ma
potwierdzonej ogólnej przewagi dla długości tras.

## Struktura repozytorium

```text
config/                 konfiguracja programu i protokół badania
data/scenarios/          trzy proste przykłady
data/generated/          zamrożone scenariusze tuning i test
docs/                    model, protokół i opis wyników
results/tuning/          kompletne strojenie GA
results/benchmark_test/  benchmark i analiza końcowa
src/drone_fleet_sim/     kod programu
tests/                   testy automatyczne
thesis/                  źródła LaTeX i końcowy PDF
presentation/            krótka prezentacja seminaryjna
run_demo.py              główne wejście programu
```

Katalogi `results/baseline`, `results/demo_*` i `results/preflight` dokumentują
etapy kontroli projektu. Nie są końcowymi wynikami badania.

## Dokumentacja

- [`docs/MODEL_BADAWCZY.md`](docs/MODEL_BADAWCZY.md) — model w krótkiej formie,
- [`docs/PROTOKOL_EKSPERYMENTU.md`](docs/PROTOKOL_EKSPERYMENTU.md) — sposób przeprowadzenia badania,
- [`docs/WYNIKI_STROJENIA.md`](docs/WYNIKI_STROJENIA.md) — wybór parametrów GA,
- [`docs/WYNIKI_BENCHMARKU.md`](docs/WYNIKI_BENCHMARKU.md) — wyniki i ich interpretacja,
- [`thesis/README.md`](thesis/README.md) — edycja i kompilacja pracy.

## Praca i prezentacja

Głównym plikiem pracy jest [`thesis/main.tex`](thesis/main.tex).
W Windows, po zainstalowaniu narzędzi opisanych w [instrukcji składu](thesis/README.md),
uruchom w katalogu projektu poniższe polecenie.

```bat
thesis\build.cmd
```

Prezentacja w `presentation/seminarium_drony.pptx` ma 17 slajdów. Pierwszych
15 tworzy właściwą prezentację: problem, dane, przepływ programu, działanie NN
i GA, dekoder, demonstrację, metodykę, wyniki oraz ograniczenia. Ostatnie dwa
slajdy są pomocą do pytań komisji i zawierają odpowiedzi dotyczące algorytmów,
eksperymentu oraz statystyki. Nie trzeba ich omawiać w głównym toku. Każdy
slajd zawiera notatki z propozycją wypowiedzi, przewidywanymi pytaniami
i krótkimi odpowiedziami. Slajd 8 prowadzi przez pokaz planera dla ośmiu dostaw.
Slajdy 9–10 przedstawiają osobny, zapisany przykład dla 18 dostaw. Slajdy 12–15
dotyczą wyników badania na 60 mapach testowych.

## Granice projektu

Projekt jest symulacją na mapie euklidesowej 2D. Nie obejmuje pogody, kolizji,
stref zakazu lotów, rzeczywistych map GPS, okien czasowych, zamówień
dynamicznych, szczegółowego modelu baterii ani lotów rzeczywistych.

Pełnego strojenia i benchmarku nie należy uruchamiać ponownie bez konkretnego
powodu badawczego. Odtwarzanie wymaga nowych katalogów wynikowych oraz czystego
stanu Git, ponieważ snapshoty chronią wyniki przed mieszaniem różnych wersji
kodu i danych.
