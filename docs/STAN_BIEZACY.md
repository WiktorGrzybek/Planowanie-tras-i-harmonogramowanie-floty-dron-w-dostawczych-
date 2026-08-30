# Stan bieżący projektu

## Wersja 0.6.1 — finalny audyt przed benchmarkiem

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
- trwały zapis `flush + fsync` po nagłówku i każdym kompletnym rekordzie CSV,
  wykonywany poza pomiarem `runtime_sec`,
- czytelną obsługę `Ctrl+C` z kodem 130,
- wykrywanie duplikatów zamiast maskowania ich konwersją do `set`,
- `git_tracked_dirty` w snapshotach, obejmujące tracked i staged względem
  `HEAD`, ale ignorujące pliki nieśledzone,
- blokadę CLI dla `tune` i benchmarku splitu `test`, gdy Git lub prawidłowy
  `HEAD` są niedostępne albo śledzony kod jest zmieniony,
- ścisłą walidację każdego istniejącego rekordu przed resume,
- historyczny audyt `validate-tuning`, który nie zależy od bieżącego HEAD ani
  systemu, ale sprawdza source commit, dane i hashe artefaktów,
- tworzenie wybranych konfiguracji, tabel i wykresów dopiero po kompletnych
  1440 wierszach,
- publiczne polecenie `validate-results` potwierdzające wyłącznie kompletny
  benchmark; częściowe rekordy są walidowane wewnętrznie przed resume,
- `--max-new-rows` do sekwencyjnego wykonywania benchmarku partiami,
- automatyczny raport `benchmark_validation.json` dopiero po 3720/3720,
- blokadę końcowej analizy przed pełną walidacją i zgodnością SHA-256.

Następną ręczną operacją jest benchmark testowy: 60 scenariuszy × dwa cele ×
(jeden NN + 30 GA), czyli 3720 wierszy. Szacowany czas na tym komputerze to
około 64 godziny. Benchmark nie został jeszcze uruchomiony i może być
wykonywany partiami z resume. Analiza końcowa jest zabroniona przed pełną
walidacją 3720/3720.

Przed każdą sesją należy aktywować niezmienione `.venv`, sprawdzić czysty
`HEAD`, podłączyć zasilacz, wyłączyć usypianie i hibernację, nie edytować
śledzonych plików i utrzymać wykonanie sekwencyjne. Zalecane są partie po 200
nowych rekordów uruchamiane tą samą, niezmienioną komendą. Nie wolno zmieniać
Pythona ani
zależności pomiędzy sesjami. Po partii należy skopiować `raw_results.csv` i
`run_snapshot.json` bez modyfikowania oryginałów. Początkowe ETA może być
niestabilne do czasu ukończenia kilku uruchomień GA.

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
