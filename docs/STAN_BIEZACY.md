# Stan bieżący projektu

## Ukończona przebudowa modelu i infrastruktury badawczej

- zabezpieczono pierwotną wersję w historii Git i wykonano baseline,
- zastąpiono pojedynczą trasę strukturą `TripPlan -> DroneSchedule -> Solution`,
- dodano wiele kolejnych misji jednego drona,
- dodano `turnaround_time_min` do modeli, JSON i SQLite,
- ograniczenia zasięgu, udźwigu i liczby dostaw są sprawdzane dla każdej misji,
- nearest neighbor i dekoder GA tworzą harmonogramy wielomisyjne i reagują na
  wybrane kryterium,
- priorytet dostawy nie wpływa obecnie na żaden algorytm,
- rozdzielono minimalizację dystansu i makespanu na osobne uruchomienia,
- pusty dystans jest raportowany, ale nie jest drugi raz dodawany do celu,
- makespan uwzględnia tylko drony wykonujące co najmniej jedną misję,
- średnia populacji GA uwzględnia wszystkie osobniki, także duplikaty,
- domyślny GA ma losową inicjalizację niezależną od NN; zasiewanie NN jest tylko
  jawnym wariantem konfiguracyjnym,
- odrzucane są wartości `NaN` i nieskończoności w danych wejściowych,
- konfiguracje z `config/default.json` i `config/experiment.json` są faktycznie
  wczytywane przez program,
- generator tworzy 24 instancje tuningowe i 60 rozłącznych instancji testowych,
- runner obsługuje oba cele, 30 uruchomień GA, czas, seedy, pełną konfigurację,
  snapshot środowiska, checkpoint po każdym wierszu i bezpieczne wznowienie,
- strojenie korzysta wyłącznie ze splitu `tuning` i wybiera konfigurację osobno
  dla dystansu oraz makespanu,
- analiza agreguje powtórzenia GA medianą na poziomie scenariusza, a następnie
  liczy IQR, bootstrapowy 95% CI, test Wilcoxona i korelację rangowo-biseryjną,
- zaktualizowano CLI, raporty, wizualizacje, scenariusze, dokumentację i testy.

## Następny krok

1. Uruchomić strojenie na gotowych 24 instancjach i zatwierdzić parametry GA.
2. Zamrozić konfigurację po konsultacji z promotorem.
3. Uruchomić właściwy benchmark testowy (3720 wierszy).
4. Wykonać analizę statystyczną i dopiero te wyniki opisać jako końcowe.

Wyniki w `results/baseline`, `results/demo_distance` i `results/demo_makespan`
nie są wynikami końcowego eksperymentu badawczego. Nieaktualny `results/demo`
został zastąpiony tymi dwoma jednoznacznie nazwanymi zestawami.
