# Protokół eksperymentu 1.0.0

## Zasada nadrzędna

Zbiór tuningowy służy wyłącznie do wyboru parametrów GA. Zbiór testowy wolno
wykorzystać dopiero po zamrożeniu konfiguracji. Nie należy dostrajać algorytmu
na podstawie wyników testowych.

## Instancje

Pełny czynnikowy układ obejmuje:

- rozmiary: 10, 25 i 50 dostaw,
- rozkłady przestrzenne: jednostajny i skupiony w trzech klastrach,
- profile ograniczeń: normalny i ciasny,
- 2 repliki każdej kombinacji w zbiorze tuningowym (24 instancje),
- 5 replik każdej kombinacji w zbiorze testowym (60 instancji).

Splity mają rozłączne bazy seedów. Każdy plik zawiera wersję generatora, czynniki,
replikę i seed. `manifest.json` zapisuje również SHA-256 każdego scenariusza.
Generator sprawdza, czy każda dostawa może być wykonana indywidualnie przez co
najmniej jeden dron.

Numeryczne zakresy map, popytu i parametrów dronów są jawnie zamrożone w
`config/experiment.json`. Są to założenia robocze wersji 1.0.0: przed badaniem
końcowym trzeba je zatwierdzić z promotorem i uzasadnić literaturą lub analizą
wrażliwości. Zmiana któregokolwiek zakresu wymaga podniesienia wersji generatora
i ponownego utworzenia obu splitów.

## Strojenie GA

Polecenie `tune` ocenia każdą konfigurację z `tuning_grid` w pięciu niezależnych
uruchomieniach na każdej instancji tuningowej i dla obu celów. Konfiguracja jest
wybierana osobno dla dystansu i makespanu. Reguła wyboru maksymalizuje odsetek
wykonalnych przebiegów, a następnie minimalizuje medianę względnej straty liczoną
z median scenariuszowych. Wynikiem jest `selected_ga_config.json`.

GA domyślnie używa inicjalizacji `random`. Wariant `nearest_neighbor` jest
dostępny wyłącznie jako jawny eksperyment dodatkowy i nie jest wariantem głównym,
ponieważ uzależniałby GA od porównywanego baseline'u.

## Badanie testowe

Dla każdego z 60 scenariuszy i każdego celu:

1. nearest neighbor jest wykonywany raz,
2. GA jest wykonywany 30 razy z niezależnymi, zapisanymi seedami,
3. rejestrowane są: wykonalność, wartość celu, łączny i pusty dystans, makespan,
   łączny czas działania, liczba misji, liczba nieprzydzielonych dostaw, runtime,
   wykonane pokolenia i pełna konfiguracja GA.

Łącznie powstaje 3720 wierszy: 120 NN i 3600 GA. Snapshot zapisuje protokół,
konfiguracje dla obu celów, wersje Pythona/pakietu/NumPy, platformę i commit Git.
CSV jest opróżniany po każdym przebiegu, a wznowienie odrzuca próbę połączenia
wyników z różnymi konfiguracjami.

## Analiza statystyczna

Jednostką analizy jest scenariusz, nie pojedynczy seed GA. Dla każdego
scenariusza i celu 30 wykonalnych wyników GA jest najpierw agregowanych medianą,
a następnie parowanych z jednym wynikiem NN. Dzięki temu nie powstaje
pseudoreplikacja.

Raport zawiera:

- wykonalność obu algorytmów,
- medianę, kwartyle i IQR różnicy `NN - mediana(GA)`,
- bootstrapowy 95% przedział ufności mediany różnic,
- dwustronny test rangowanych znaków Wilcoxona z korektą remisów,
- dopasowaną korelację rangowo-biseryjną jako wielkość efektu,
- wyniki główne osobno dla dystansu i makespanu oraz przekroje po czynnikach.

Dodatnia różnica i dodatnia korelacja rangowo-biseryjna oznaczają przewagę GA.
Testy w przekrojach czynnikowych należy traktować jako analizy dodatkowe; główne
wnioski opierają się na porównaniach ogólnych zaplanowanych przed badaniem.
