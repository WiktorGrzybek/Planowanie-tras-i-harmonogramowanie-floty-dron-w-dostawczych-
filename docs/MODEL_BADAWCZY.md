# Model badawczy — wersja po pierwszej przebudowie

## Zakres

Badany jest statyczny, deterministyczny problem planowania tras dronów z jednym
magazynem. Flota jest heterogeniczna. Dron może po powrocie do magazynu przejść
przygotowanie techniczne i wykonać kolejną misję.

## Założenia

1. Współrzędne są wyrażone w kilometrach na płaszczyźnie euklidesowej.
2. Każda misja rozpoczyna się i kończy w magazynie.
3. Jedna misja może obsłużyć wiele dostaw.
4. Jeden dron może wykonać wiele misji sekwencyjnie.
5. Dla każdej misji niezależnie obowiązuje maksymalny zasięg, udźwig i liczba dostaw.
6. Czas kolejnej misji zaczyna się po powrocie i upływie `turnaround_time_min`.
7. Każda dostawa ma zostać przypisana dokładnie raz.
8. Pogoda, przeszkody, kolizje, strefy zakazu lotów i okna czasowe są poza zakresem.
9. Pole `priority` nie wpływa na optymalizację w badaniu głównym.

Zasięg `max_range_km` dotyczy pełnej pętli magazyn–klienci–magazyn i jest
sprawdzany od nowa dla każdej misji. Powrót do magazynu, przygotowanie techniczne
i rozpoczęcie następnej misji oznaczają przyjęcie pełnej wymiany lub odnowienia
źródła energii. Zakresy `turnaround_time_min` są jawne w protokole; wartość 5 min
w scenariuszach demonstracyjnych pozostaje roboczym założeniem technicznym.
Przed badaniem końcowym należy je uzasadnić źródłem lub objąć analizą wrażliwości.

## Struktura rozwiązania

```text
Solution
└── DroneSchedule [po jednym na drona]
    └── TripPlan [zero lub wiele kolejnych misji]
        └── delivery_ids [jedna lub wiele dostaw]
```

## Funkcje celu

Główne uruchomienia stosują pojedyncze kryterium:

- łączny dystans: suma pełnych długości wszystkich misji,
- makespan: najpóźniejszy czas zakończenia wśród aktywnych dronów.

Pusty powrót do magazynu jest częścią pełnego dystansu. Jest raportowany osobno,
ale nie jest ponownie dodawany do celu. Kary za brak przypisania lub naruszenia
ograniczeń służą wyłącznie ocenie rozwiązań niewykonalnych.

## Metryki raportowane

- wykonalność,
- łączny dystans,
- makespan,
- pusty dystans,
- łączny czas lotu, obsługi i przygotowań,
- liczba misji,
- liczba nieprzydzielonych dostaw,
- seed i parametry GA.
