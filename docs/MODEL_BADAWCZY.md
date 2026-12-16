# Model badawczy

## Co planuje program

Program układa dostawy dla kilku dronów działających z jednego magazynu.
Wszystkie zamówienia są znane przed rozpoczęciem obliczeń, a odległość między
punktami jest liczona na płaskiej mapie 2D.

Dostawa zawiera położenie, masę i czas obsługi. Dron ma prędkość, zasięg,
udźwig, limit dostaw na misję, czas dostępności i czas przygotowania do
następnego lotu. Każda misja zaczyna się i kończy w magazynie.

## Postać rozwiązania

```text
Solution
└── DroneSchedule      harmonogram jednego drona
    └── TripPlan       jedna zamknięta misja
        └── Delivery   dostawy w kolejności obsługi
```

Jedna misja może zawierać kilka dostaw. Jeden dron może wykonać kilka misji.
Każda dostawa musi zostać przypisana dokładnie raz.

Misja jest wykonalna, gdy jednocześnie:

- jej pełna długość, łącznie z powrotem, nie przekracza zasięgu drona,
- suma mas przesyłek mieści się w udźwigu,
- liczba dostaw nie przekracza limitu drona.

Po powrocie i przerwie technicznej model przyjmuje pełną gotowość do kolejnej
misji. Nie jest to szczegółowy model baterii.

## Porównywane algorytmy

**Nearest neighbor (NN)** buduje plan krok po kroku. W każdym kroku wybiera
najlepszy obecnie wykonalny ruch. Działa szybko i zawsze daje ten sam wynik dla
tych samych danych, lecz nie cofa wcześniejszych decyzji.

**Algorytm genetyczny (GA)** przeszukuje różne kolejności dostaw. Chromosom jest
permutacją identyfikatorów dostaw, a dekoder GA zamienia go w misje.
Krzyżowanie OX oraz mutacje zamiany i odwrócenia fragmentu zachowują poprawną
permutację.

## Cele i metryki

Każde uruchomienie minimalizuje jeden cel:

- `total_distance` — sumę długości wszystkich misji w kilometrach,
- `makespan` — moment zakończenia ostatniej misji w minutach.

Kilometry i minuty nie są łączone w jedną arbitralną wartość. Pusty dystans
jest częścią pełnej trasy i dlatego nie jest dodawany ponownie. Program
dodatkowo raportuje między innymi liczbę misji, wykonalność, czas obliczeń i
nieprzydzielone dostawy.

## Zakres wyników

Wnioski dotyczą wyłącznie przyjętej symulacji. Projekt nie obejmuje pogody,
kolizji, stref zakazu lotów, GPS, okien czasowych, zamówień dynamicznych,
szczegółowego modelu energii ani rzeczywistych lotów. Planer graficzny pozwala
zmieniać parametry scenariusza i sprawdzać przydział na mapie. Gdy paczka
przekracza udźwig wszystkich dronów, użytkownik widzi jej identyfikator na
mapie i przyczynę pod tabelą. Program sprawdza też, czy choć jeden dron
spełnia jednocześnie warunek udźwigu i zasięgu dla lotu z powrotem do bazy.
