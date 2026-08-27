# Planowanie tras i harmonogramowanie floty dronów

Wstępny prototyp projektu pracy inżynierskiej. Kod służy do rozwijania i sprawdzania prostych metod planowania tras dla niewielkiej floty dronów. Obecna wersja nie jest rozwiązaniem końcowym ani zakończonym eksperymentem badawczym.

## Aktualnie przygotowane

- podstawowe modele dostaw, dronów, scenariuszy i tras,
- wstępny moduł obliczania metryk i sprawdzania ograniczeń,
- pierwsza wersja flotowego nearest neighbor,
- roboczy prototyp algorytmu genetycznego,
- kilka przykładowych scenariuszy JSON i początkowa obsługa SQLite,
- podstawowy eksport oraz wizualizacja tras,
- niewielki zestaw testów automatycznych.

## Elementy do dopracowania

- warianty algorytmu nearest neighbor,
- dekoder i procedura naprawy w algorytmie genetycznym,
- operator insertion i proste 2-opt,
- parametry algorytmu i powtarzalne eksperymenty,
- większy zestaw scenariuszy i testów,
- systematyczna dokumentacja pracy.

## Instalacja

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
pip install -e .[dev]
```

## Uruchomienie wersji demonstracyjnej

```bash
python run_demo.py run data/scenarios/medium.json --algorithm both --output results/demo
```

## Testy

```bash
pytest
```

Wyniki w katalogu `results/demo` są jedynie przykładem działania aktualnej wersji kodu. Nie są końcowymi wynikami pracy.
