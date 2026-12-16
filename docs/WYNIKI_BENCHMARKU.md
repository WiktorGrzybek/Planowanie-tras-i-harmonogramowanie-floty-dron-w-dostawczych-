# Wyniki końcowego benchmarku

## Zakres badania

Benchmark objął 60 scenariuszy testowych i dwa cele. Dla każdej pary
scenariusz–cel NN uruchomiono raz, a GA trzydzieści razy. Zapisano 3720
rekordów: 120 dla NN i 3600 dla GA.

Wszystkie rozwiązania były wykonalne. Żaden wynik nie zawierał
nieprzydzielonej dostawy.

W analizie trzydzieści wyników GA najpierw sprowadzono do jednej mediany dla
scenariusza. Dopiero tę wartość porównano z wynikiem NN. Powstało 120 par,
po 60 dla każdego celu.

## Wyniki ogólne

| Cel | Mediana NN | Mediana GA | Różnica NN−GA | Poprawa GA | p po Holmie | Efekt rangowo-biseryjny |
|---|---:|---:|---:|---:|---:|---:|
| Makespan | 72,99 min | 60,35 min | 9,87 min | 14,19% | 3,79e-11 | 0,997 |
| Łączny dystans | 133,77 km | 129,14 km | 4,71 km | 6,58% | 0,373 | 0,133 |

### Makespan

GA skrócił czas zakończenia pracy floty o medianę 9,87 min. Wynik jest
statystycznie istotny, a wielkość efektu bardzo duża. Przedział ufności mediany
różnicy wynosi od 8,61 do 11,92 min. GA skrócił czas do ostatniego powrotu
w 58 z 60 scenariuszy. W dwóch pozostałych szybszy był plan NN.

### Łączny dystans

Dodatnia mediana 6,58% nie oznacza potwierdzonej ogólnej przewagi GA. Po
korekcie Holma wartość `p=0,373`, więc badanie nie daje podstaw do odrzucenia
hipotezy zerowej testu Wilcoxona. W 39 przypadkach lepszy wynik uzyskał GA,
w 20 NN, a raz wystąpił remis. Przedział bootstrapowy mediany różnicy
od 2,01 do 7,97 km opisuje niepewność mediany. W teście Wilcoxona duże straty
GA przy 50 dostawach uzyskały wysokie rangi i osłabiły łączny efekt.

## Wpływ liczby dostaw

| Dostawy | Poprawa makespanu | Poprawa dystansu | Krótszy dystans |
|---:|---:|---:|---|
| 10 | 24,08% | 12,14% | GA |
| 25 | 16,87% | 10,08% | GA |
| 50 | 7,64% | -8,74% | NN |

Przy 50 dostawach GA skrócił czas zakończenia na 18 z 20 map. Przy osobnej
optymalizacji dystansu na wszystkich 20 mapach krótsze trasy uzyskał NN.
Na żadnej z nich liczba pojedynczych prób GA z krótszym dystansem niż NN
nie przekroczyła 11 na 30. Rozmiarom 10, 25 i 50 dostaw odpowiadały floty
2, 4 i 6 dronów. Nie da się więc oddzielić wpływu liczby dostaw od zmiany floty.

## Rozkład i ograniczenia

| Grupa | Poprawa makespanu | Poprawa dystansu |
|---|---:|---:|
| Rozkład skupiony | 12,90% | 5,11% |
| Rozkład równomierny | 16,36% | 10,08% |
| Ograniczenia standardowe | 17,46% | 9,32% |
| Ograniczenia zaostrzone | 11,05% | 5,70% |

Przekroje potwierdzają stabilny wynik dla makespanu. Wyniki dystansu w tych
grupach nie były istotne po korekcie i mają charakter eksploracyjny.

## Koszt obliczeń

Mediana czasu NN wynosiła 0,053 s dla makespanu i 0,045 s dla dystansu.
Odpowiadające mediany GA wynosiły 44,20 s i 41,98 s. Ilorazy median czasu GA
i NN wyniosły w przybliżeniu 834 dla makespanu i 933 dla dystansu.

Suma czasów zapisanych dla wszystkich uruchomień wyniosła około 65 godzin i
32 minuty. To suma czasów wykonania poszczególnych prób w wersji 0.6.1.
Planer interaktywny korzysta z osobnych ustawień demonstracyjnych.

## Wniosek

GA daje silną i powtarzalną poprawę, gdy celem jest możliwie szybkie
zakończenie całego harmonogramu. Dla łącznej długości tras wynik jest
niejednorodny i nie potwierdza ogólnej przewagi GA. Większy koszt obliczeń GA
ma uzasadnienie przede wszystkim wtedy, gdy kluczowe jest równoważenie pracy
dronów i skrócenie makespanu.

Wnioski dotyczą syntetycznej mapy 2D i przyjętych ograniczeń. Nie można ich
bezpośrednio przenieść na loty z pogodą, przeszkodami, ruchem innych statków
powietrznych lub dokładnym modelem baterii.

## Artefakty i pochodzenie

Tabele i wykresy znajdują się w `results/benchmark_test/analysis`. Surowe
wyniki wygenerowała wersja `0.6.1` na commicie
`f4fe56c5ac2c167046207978ef0664f43eb1f8e7`.

| Plik | SHA-256 |
|---|---|
| `raw_results.csv` | `d3ae109b3b412b29ef34469495ef7b10efa8897c8b741859b832b84123082a62` |
| `run_snapshot.json` | `a17675241559c3e1ca14479b686c192f1fe49e9565c1875b82382f1adb410e66` |
| `benchmark_validation.json` | `c08869692ae9ef54a3b1a87bb8cab375399e20632738886c7eb4e5ab8b201246` |
| `manifest.json` | `f93b7afc4a05e2bbc0b76f83c05ad144cfb9451b8363a2424e894214d0e1aa6f` |
| `selected_ga_config.json` | `cfd4a5f38a08ee74c3f8b0f9b41c4c8a7da730af4e6176aac2ae2afcf643f70a` |
