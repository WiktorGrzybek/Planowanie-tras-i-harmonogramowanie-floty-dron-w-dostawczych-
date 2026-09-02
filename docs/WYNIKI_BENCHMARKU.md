# Wyniki końcowego benchmarku

## Zakres i integralność badania

Końcowy benchmark wykonano na 60 scenariuszach ze splitu `test`. Zbiór tworzy
pełny układ 3 rozmiarów (10, 25 i 50 dostaw), 2 rozkładów przestrzennych
(`uniform`, `clustered`), 2 profili ograniczeń (`normal`, `tight`) oraz 5
replik każdej kombinacji. Dla każdego scenariusza badano osobno
`total_distance` i `makespan`.

Wyniki obejmują dokładnie 120 uruchomień nearest neighbor i 3600 uruchomień
algorytmu genetycznego, łącznie 3720 rekordów. Oba algorytmy uzyskały 100%
wykonalności; suma nieprzydzielonych dostaw wyniosła 0. Strojenie wykonano
wcześniej wyłącznie na rozłącznym splicie `tuning`, a wyników testowych nie
wykorzystano do wyboru parametrów.

## Zamrożone konfiguracje GA

| Cel | Kandydat | Populacja | Pokolenia | Mutacja | Krzyżowanie | Turniej | Elita | Early stopping |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `total_distance` | `candidate_03` | 80 | 150 | 0,15 | 0,90 | 3 | 4 | 45 |
| `makespan` | `candidate_05` | 100 | 120 | 0,15 | 0,90 | 3 | 4 | 45 |

Obie konfiguracje używały inicjalizacji `random`; zapisany seed bazowy wynosił
42, a niezależne seedy uruchomień wynikały deterministycznie z protokołu.

## Metoda agregacji i testy

Dla każdej pary scenariusz–cel pojedynczy wynik NN zestawiono z medianą 30
niezależnych uruchomień GA. Powstało 120 par, po 60 dla każdego celu. Dzięki
temu 30 seedów GA nie jest błędnie traktowanych jako 30 niezależnych
scenariuszy.

Różnicę zdefiniowano jako `NN - GA`, dlatego wartość dodatnia oznacza lepszy
wynik GA. Raport obejmuje dwustronny test Wilcoxona z `scipy.stats.wilcoxon`,
korelację rangowo-biseryjną, deterministyczny bootstrapowy 95% przedział
ufności mediany różnic oraz korektę Holma. Dwa główne cele tworzą wspólną
rodzinę korekty; analizy według rozmiaru, rozkładu i profilu ograniczeń są
eksploracyjne i mają osobne, jawne rodziny korekty.

## Wyniki ogólne

| Cel | Pary | Mediana NN | Mediana GA | Mediana NN−GA | Mediana poprawy | 95% CI różnicy | p po Holmie | Rank-biserial |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Makespan | 60 | 72,99 min | 60,35 min | 9,87 min | 14,19% | [8,61; 11,92] min | 3,79e-11 | 0,997 |
| Łączny dystans | 60 | 133,77 km | 129,14 km | 4,71 km | 6,58% | [2,01; 7,97] km | 0,373 | 0,133 |

Dla makespanu wynik jest jednoznaczny: GA istotnie skraca czas zakończenia
harmonogramu, a wielkość efektu jest bardzo duża. GA wygrywa również we
wszystkich trzech grupach rozmiaru instancji.

Dla łącznego dystansu dodatnia ogólna mediana nie stanowi dowodu istotnej
przewagi GA. Test Wilcoxona nie daje podstaw do odrzucenia hipotezy o braku
ogólnej różnicy. Wyniki zależą od rozmiaru instancji i zmieniają kierunek dla
50 dostaw, co osłabia rezultat zagregowany.

## Wyniki według rozmiaru

| Cel | Dostawy | Mediana NN−GA | Mediana poprawy GA | p po Holmie | Wniosek eksploracyjny |
|---|---:|---:|---:|---:|---|
| Makespan | 10 | 13,67 min | 24,08% | 5,72e-06 | GA krótszy |
| Makespan | 25 | 10,61 min | 16,87% | 5,72e-06 | GA krótszy |
| Makespan | 50 | 6,28 min | 7,64% | 9,54e-06 | GA krótszy |
| Dystans | 10 | 6,80 km | 12,14% | 1,32e-04 | GA krótszy |
| Dystans | 25 | 14,33 km | 10,08% | 5,72e-06 | GA krótszy |
| Dystans | 50 | -18,40 km | -8,74% | 5,72e-06 | NN krótszy |

W grupie 50 dostaw ujemna różnica oznacza, że NN uzyskał krótsze trasy. Nie
wolno zatem interpretować ogólnej poprawy 6,58% jako stabilnej przewagi GA dla
każdego rozmiaru problemu.

## Rozkład przestrzenny i ograniczenia

| Czynnik | Poziom | Poprawa makespanu | p Holma | Poprawa dystansu | p Holma |
|---|---|---:|---:|---:|---:|
| Rozkład | skupiony | 12,90% | 3,73e-09 | 5,11% | 0,922 |
| Rozkład | równomierny | 16,36% | 9,31e-09 | 10,08% | 0,786 |
| Ograniczenia | standardowe | 17,46% | 7,45e-09 | 9,32% | 0,938 |
| Ograniczenia | zaostrzone | 11,05% | 7,45e-09 | 5,70% | 0,938 |

Przekroje potwierdzają stabilną przewagę GA dla makespanu. Dodatnie mediany
dystansu w przekrojach rozkładu i ograniczeń nie są statystycznie istotne po
korekcie. Są to analizy eksploracyjne, nie dodatkowe hipotezy główne.

## Czas obliczeń i metryki dodatkowe

Mediana czasu NN wynosiła 0,053 s dla makespanu i 0,045 s dla dystansu.
Odpowiadające mediany GA wynosiły 44,20 s i 41,98 s po agregacji
scenariuszowej. Typowe porównanie wskazuje, że GA był około 834 razy wolniejszy
dla makespanu i około 933 razy wolniejszy dla dystansu, czyli w przybliżeniu
800–900 razy wolniejszy. Suma wszystkich zapisanych czasów uruchomień wyniosła
235 932,98 s, czyli około 65 godzin i 32 minuty.

Oba algorytmy były wykonalne w 100% uruchomień, a liczba nieprzydzielonych
dostaw wynosiła zawsze 0. Pusty dystans i liczba misji są raportowane jako
metryki dodatkowe; nie zostały dodane ponownie do funkcji celu.

## Interpretacja naukowa

Algorytm genetyczny daje silną i powtarzalną poprawę harmonogramu mierzonego
makespanem kosztem znacznie większego czasu obliczeń. Dla dystansu obraz jest
niejednorodny: GA pomaga na instancjach małych i średnich, ale przegrywa z NN
na największych badanych instancjach. W konsekwencji nie ma podstaw do
stwierdzenia ogólnej statystycznie istotnej przewagi GA w minimalizacji
łącznego dystansu, mimo dodatniej mediany poprawy zagregowanej.

Wyniki opisują konkretny, zamrożony protokół symulacyjny. Po poznaniu splitu
testowego nie zmieniano modelu, algorytmów, funkcji celu, seedów ani
konfiguracji. Nie wykonywano optymalizacji post hoc w celu poprawienia wyniku.

## Ograniczenia badania

- badanie dotyczy syntetycznej mapy euklidesowej 2D i jednego magazynu;
- model nie obejmuje pogody, wiatru, kolizji, stref zakazu lotów ani GPS;
- nie uwzględnia okien czasowych, dynamicznych zamówień ani szczegółowej
  energii;
- wynik GA zależy od przyjętej rodziny operatorów i zamrożonego budżetu;
- przekroje czynnikowe są eksploracyjne i mają po 20 lub 30 scenariuszy;
- wnioski nie powinny być automatycznie uogólniane na loty rzeczywiste.

## Artefakty analizy

Katalog `results/benchmark_test/analysis` zawiera:

- `paired_scenario_results.csv`, `overall_comparison.csv`,
  `factor_comparisons.csv`, `runtime_summary.csv` i
  `feasibility_summary.csv`;
- `statistical_summary.json` i automatyczny `analysis_report.md`;
- `improvement_overall.png`, `improvement_by_size.png`,
  `improvement_by_distribution.png`, `improvement_by_constraints.png`,
  `runtime_by_size.png` i `feasibility_rates.png`.

Wszystkie sześć wykresów zostało sprawdzonych wizualnie. Mają polskie opisy,
jawne jednostki, rozdzielone cele i 240 DPI.

## Pochodzenie i hashe

Benchmark wygenerowała wersja `0.6.1` na czystym commicie źródłowym
`f4fe56c5ac2c167046207978ef0664f43eb1f8e7`. Wersja `0.7.0` dodaje wyłącznie
historyczną walidację, dokumentację i prezentację wyników; nie zmienia modelu
ani surowych rezultatów.

| Artefakt | SHA-256 |
|---|---|
| `raw_results.csv` | `d3ae109b3b412b29ef34469495ef7b10efa8897c8b741859b832b84123082a62` |
| `run_snapshot.json` | `a17675241559c3e1ca14479b686c192f1fe49e9565c1875b82382f1adb410e66` |
| `benchmark_validation.json` | `c08869692ae9ef54a3b1a87bb8cab375399e20632738886c7eb4e5ab8b201246` |
| `data/generated/manifest.json` | `f93b7afc4a05e2bbc0b76f83c05ad144cfb9451b8363a2424e894214d0e1aa6f` |
| `results/tuning/selected_ga_config.json` | `cfd4a5f38a08ee74c3f8b0f9b41c4c8a7da730af4e6176aac2ae2afcf643f70a` |
