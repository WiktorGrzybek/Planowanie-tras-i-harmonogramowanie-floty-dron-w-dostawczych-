# Model badawczy

## Problem i zakres

Badany jest statyczny i deterministyczny problem planowania tras oraz
harmonogramowania heterogenicznej floty dronów na euklidesowej mapie 2D.
Wszystkie misje rozpoczynają się i kończą w jednym wspólnym magazynie.

Dostawa ma identyfikator, współrzędne, masę i czas obsługi. Dron ma prędkość,
zasięg, udźwig, limit dostaw na misję, czas dostępności oraz techniczny czas
przygotowania `turnaround_time_min`. Jedna misja może obsłużyć wiele dostaw, a
jeden dron może wykonać wiele kolejnych misji. Każda dostawa musi zostać
przydzielona dokładnie raz.

Zasięg `max_range_km` dotyczy pełnej pętli magazyn–klienci–magazyn i jest
sprawdzany oddzielnie dla każdej misji. Po powrocie i przygotowaniu technicznym
przyjmowane jest pełne odnowienie źródła energii; projekt nie modeluje
szczegółowej fizyki baterii.

## Struktura rozwiązania

```text
Solution
└── DroneSchedule [po jednym na drona]
    └── TripPlan [zero lub wiele kolejnych misji]
        └── delivery_ids [jedna lub wiele dostaw]
```

Harmonogram uwzględnia `available_from_min`, czas lotu, czasy obsługi i przerwy
techniczne. Makespan jest najpóźniejszym końcem pracy wśród dronów, które
wykonały przynajmniej jedną misję.

## Algorytmy i kryteria

Nearest neighbor jest szybkim algorytmem bazowym. Prosty algorytm genetyczny
korzysta z reprezentacji permutacyjnej, krzyżowania OX oraz mutacji swap i
inversion. Operatory zachowują poprawność permutacji. Sztuczna procedura repair,
2-opt i insertion nie należą do głównej metody; mogą być rozpatrzone jedynie w
przyszłości.

Każde uruchomienie minimalizuje dokładnie jedno kryterium:

- `total_distance` — sumę pełnych długości wszystkich misji w km,
- `makespan` — czas zakończenia całego harmonogramu w min.

Kilometry i minuty nie są łączone. Pusty powrót jest częścią pełnej trasy,
dlatego `empty_distance_km` jest raportowany osobno, lecz nie jest ponownie
dodawany do celu. Kary za brak przypisania lub naruszenie ograniczeń służą
wyłącznie ocenie rozwiązań niewykonalnych. Pole `priority` nie wpływa na główne
porównanie.

## Metryki

Raportowane są: wartość celu, łączny i pusty dystans, makespan, czasy lotu,
obsługi i przygotowań, liczba misji, wykonalność, nieprzydzielone dostawy,
runtime, seed i pełna konfiguracja GA. Dla GA rejestrowane są również liczba
wykonanych pokoleń, wszystkie żądania oceny fitness, liczba unikalnych
chromosomów rzeczywiście ocenionych oraz wystąpienie early stopping.

Jednostką głównej analizy statystycznej jest scenariusz. Trzydzieści powtórzeń
GA służy do wyznaczenia jednej mediany scenariuszowej i nie jest traktowane jako
trzydzieści niezależnych scenariuszy.

## Poza zakresem

Główna wersja nie obejmuje pogody i wiatru, przeszkód i kolizji, stref zakazu
lotów, map GPS, okien czasowych, dynamicznych zamówień, szczegółowego modelu
energii, uczenia maszynowego, GUI ani lotów rzeczywistych dronów.
