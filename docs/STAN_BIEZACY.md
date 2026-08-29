# Stan bieżący projektu

## Wersja 0.5.0 — bezpieczne strojenie

Model badawczy, nearest neighbor, algorytm genetyczny, funkcje celu i protokół
eksperymentu pozostają bez zmian. Siatka nadal obejmuje sześciu kandydatów,
pięć powtórzeń, oba cele i wyłącznie 24 scenariusze splitu `tuning`.

Do infrastruktury długich uruchomień dodano:

- wspólny, testowalny callback postępu dla `tune` i `benchmark`,
- komunikat startowy z istniejącymi i oczekiwanymi wierszami,
- jeden wpis po każdym ukończonym uruchomieniu z procentem, czasem i ETA,
- natychmiastowy flush CSV oraz czytelną obsługę `Ctrl+C` z kodem 130,
- wykrywanie duplikatów zamiast maskowania ich konwersją do `set`,
- `git_tracked_dirty` w snapshotach, obejmujące tracked i staged względem
  `HEAD`, ale ignorujące pliki nieśledzone,
- blokadę CLI dla `tune` i benchmarku splitu `test`, gdy śledzony kod jest
  zmieniony,
- ścisłą walidację każdego istniejącego rekordu przed resume,
- polecenie `validate-tuning` i deterministyczny
  `tuning_validation.json`,
- tworzenie wybranych konfiguracji, tabel i wykresów dopiero po kompletnych
  1440 wierszach.

Pełne strojenie nie zostało jeszcze uruchomione. Split `test` nadal nie został
wykorzystany do strojenia ani żadnej decyzji o parametrach. Następną ręczną
operacją jest 1440 uruchomień tuningowych wykonanych w CMD. Benchmark testowy
3720 wierszy oraz analiza końcowa pozostają zabronione do czasu ukończenia,
walidacji i zamrożenia strojenia.

`results/baseline`, `results/demo_distance`, `results/demo_makespan` i
`results/preflight` pozostają materiałami kontrolnymi i diagnostycznymi, nie
wynikami końcowymi.

## Dokumentacja pracy

Właściwa praca powstanie później w LaTeX-u. Źródłem będą pliki `.tex`,
bibliografia znajdzie się w `.bib`, wykresy i diagramy będą dołączane jako
grafiki, a rezultatem będzie również skompilowany PDF. Katalog `thesis/`
zostanie utworzony dopiero po zakończeniu kodu, benchmarku i analizy, zgodnie z
oficjalnym szablonem lub wymaganiami uczelni. Obecny DOCX pozostaje metryczką
tematu i materiałem źródłowym, a nie szablonem pracy.
