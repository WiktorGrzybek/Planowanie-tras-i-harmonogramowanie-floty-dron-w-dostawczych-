# Kolejne etapy prac

## Etap 2 — jakość algorytmów

- dodać procedurę naprawy rozwiązań,
- dodać operator insertion i lokalne przeszukiwanie 2-opt,
- przygotować i udokumentować strojenie parametrów GA — **infrastruktura gotowa**,
- rozważyć dodatkowe warianty heurystyki zachłannej bez zmiany kryteriów.

## Etap 3 — generator i protokół eksperymentu — **gotowe**

- generator kontrolowanych instancji: 10, 25 i 50 dostaw,
- rozkłady jednostajne i skupione,
- normalne i ciasne ograniczenia,
- osobne zbiory do strojenia oraz testowania,
- pięć instancji każdej kombinacji (łącznie 60 testowych scenariuszy),
- 30 niezależnych uruchomień GA na scenariusz,
- pomiar czasu, seedów, konfiguracji, liczby pokoleń i wykonalności.

## Etap 4 — analiza wyników — **infrastruktura gotowa**

- mediana, IQR i przedziały ufności,
- porównanie na poziomie tych samych scenariuszy,
- test Wilcoxona i wielkość efektu,
- osobna analiza dystansu i makespanu,
- eksperyment wrażliwości dopiero po zamknięciu głównego badania.

Do wykonania pozostaje samo strojenie, zatwierdzenie ustawień i długie
uruchomienie badania. Nie należy jeszcze tworzyć tabel z „wynikami końcowymi”.

## Etap 5 — tekst pracy

- przegląd literatury i klasyfikacja DDP / TSP-D / VRP-D,
- formalny model problemu i założenia,
- architektura, algorytmy oraz metodologia eksperymentu,
- wyniki, dyskusja ograniczeń i wnioski,
- końcowe formatowanie po otrzymaniu oficjalnego szablonu uczelni.
