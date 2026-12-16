# Protokół eksperymentu

## Zasada podziału danych

Scenariusze podzielono przed badaniem na dwa rozłączne zbiory:

- `tuning` — 24 scenariusze użyte wyłącznie do wyboru parametrów GA,
- `test` — 60 scenariuszy użytych dopiero do końcowego porównania NN z GA.

Zbiór testowy nie uczestniczył w wyborze konfiguracji. Dzięki temu końcowy
wynik nie jest dopasowany do danych, na których go oceniono.

## Scenariusze

Pełny układ łączy:

- 10, 25 lub 50 dostaw,
- rozkład równomierny albo skupiony,
- standardowy albo zaostrzony profil ograniczeń.

Dwie repliki każdej kombinacji dają 24 scenariusze strojenia, a pięć replik
daje 60 scenariuszy testowych. Manifest zapisuje czynniki, seed generatora,
wersję i SHA-256 każdego pliku.

Walidator sprawdza liczności, metadane, unikalność seedów, skróty SHA-256,
wartości numeryczne i to, czy każdą dostawę może obsłużyć przynajmniej jeden
dron.

## Strojenie GA

Porównano sześć konfiguracji o tym samym nominalnym budżecie 12 000 ocen:

| Kandydat | Populacja | Pokolenia | Mutacja |
|---|---:|---:|---:|
| 01 | 60 | 200 | 0,15 |
| 02 | 60 | 200 | 0,30 |
| 03 | 80 | 150 | 0,15 |
| 04 | 80 | 150 | 0,30 |
| 05 | 100 | 120 | 0,15 |
| 06 | 100 | 120 | 0,30 |

Każdy kandydat został uruchomiony pięć razy dla każdego scenariusza strojenia
i obu celów. Łącznie zapisano:

```text
24 scenariusze × 2 cele × 6 kandydatów × 5 powtórzeń = 1440 wyników
```

Reguła wyboru preferowała kolejno najwyższą wykonalność, najmniejszy względny
nadmiar celu, krótszy czas obliczeń i stabilny identyfikator. Wybrano:

- `candidate_03` dla łącznego dystansu,
- `candidate_05` dla makespanu.

## Benchmark końcowy

Dla każdego z 60 scenariuszy testowych i każdego celu wykonano:

- jedno deterministyczne uruchomienie NN,
- 30 uruchomień GA z zapisanymi seedami.

Powstało 120 wyników NN i 3600 wyników GA, czyli 3720 rekordów.

Po każdym uruchomieniu rekord był zapisywany na dysku. Wznowienie porównuje
snapshot eksperymentu, konfigurację, protokół, scenariusze i stan kodu. Nie
pozwala mieszać wyników z różnych wersji.

## Analiza statystyczna

Trzydziestu uruchomień GA na tym samym scenariuszu nie traktowano jak
trzydziestu niezależnych przypadków. Najpierw obliczano medianę GA, a następnie
porównywano ją z pojedynczym wynikiem NN. Jednostką analizy pozostał scenariusz.

Dla każdego celu raport obejmuje mediany, różnicę NN−GA, poprawę procentową,
bootstrapowy przedział ufności, dwustronny test Wilcoxona, korektę Holma oraz
korelację rangowo-biseryjną. Analizy według rozmiaru, rozkładu i ograniczeń są
oznaczone jako eksploracyjne.

## Pliki potwierdzające integralność

- `data/generated/manifest.json` — scenariusze i ich skróty,
- `results/tuning/tuning_validation.json` — kompletność strojenia,
- `results/benchmark_test/benchmark_validation.json` — kompletność benchmarku,
- `results/benchmark_test/run_snapshot.json` — środowisko i commit źródłowy,
- `results/benchmark_test/analysis/` — tabele, statystyki i wykresy.

Walidacja historyczna może działać bez katalogu `.git`. W takim archiwum nie
potwierdzi jedynie istnienia commita, ale nadal sprawdzi wszystkie dane,
konfiguracje, seedy i sumy SHA-256.

## Planer demonstracyjny po zakończeniu badania

Benchmark wykonała wersja 0.6.1. W wersji 0.8.0 lokalny planer uruchamia
te same funkcje NN i GA dla scenariusza wybranego przez użytkownika. Ma osobne
ustawienia pokazowe GA (24 osobniki, do 35 pokoleń, próg stagnacji 12).
Wykres harmonogramu i tabela w przeglądarce opisują pojedyncze uruchomienie.
Podstawą porównania statystycznego pozostają zamrożone rekordy benchmarku.
