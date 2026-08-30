# Stan bieżący projektu

## Wersja 0.6.0 — zamrożone strojenie i przygotowany benchmark finalny

Model badawczy, nearest neighbor, algorytm genetyczny, funkcje celu i protokół
eksperymentu pozostają bez zmian. Siatka nadal obejmuje sześciu kandydatów,
pięć powtórzeń, oba cele i wyłącznie 24 scenariusze splitu `tuning`.

Strojenie zakończono wynikiem 1440/1440: 24 scenariusze, dwa cele, sześciu
kandydatów i pięć powtórzeń. Wszystkie uruchomienia były wykonalne. Wybrano
`candidate_05` dla `makespan` i `candidate_03` dla `total_distance`. Split
`test` nie został wykorzystany do strojenia. Wyniki, snapshot, konfiguracje,
tabele i dwa wykresy są zamrożone w `results/tuning`, a ich audyt opisuje
`docs/WYNIKI_STROJENIA.md`.

Infrastruktura długich uruchomień obejmuje:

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
- historyczny audyt `validate-tuning`, który nie zależy od bieżącego HEAD ani
  systemu, ale sprawdza source commit, dane i hashe artefaktów,
- tworzenie wybranych konfiguracji, tabel i wykresów dopiero po kompletnych
  1440 wierszach,
- polecenie `validate-results` sprawdzające częściowy lub pełny benchmark,
- `--max-new-rows` do sekwencyjnego wykonywania benchmarku partiami,
- automatyczny raport `benchmark_validation.json` dopiero po 3720/3720,
- blokadę końcowej analizy przed pełną walidacją i zgodnością SHA-256.

Następną ręczną operacją jest benchmark testowy: 60 scenariuszy × dwa cele ×
(jeden NN + 30 GA), czyli 3720 wierszy. Szacowany czas na tym komputerze to
około 64 godziny. Benchmark nie został jeszcze uruchomiony i może być
wykonywany partiami z resume. Analiza końcowa jest zabroniona przed pełną
walidacją 3720/3720.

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
