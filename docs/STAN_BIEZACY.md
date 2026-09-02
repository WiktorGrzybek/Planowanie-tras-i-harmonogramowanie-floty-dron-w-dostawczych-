# Stan bieżący projektu

## Wersja 0.7.0 — benchmark i analiza zamrożone

Model badawczy, nearest neighbor, algorytm genetyczny, dekoder, funkcje celu,
seedy, generator i protokół eksperymentu pozostają bez zmian. Benchmark
wygenerowała wersja `0.6.1` na czystym commicie źródłowym
`f4fe56c5ac2c167046207978ef0664f43eb1f8e7`. Wersja `0.7.0` obejmuje wyłącznie
historyczną walidację, testy integralności, dokumentację i polskie etykiety
wykresów.

## Ukończone badania

Strojenie zakończono wynikiem 1440/1440 wyłącznie na 24 scenariuszach splitu
`tuning`. Wybrano `candidate_05` dla `makespan` i `candidate_03` dla
`total_distance`. Split `test` nie uczestniczył w żadnej decyzji strojenia.

Końcowy benchmark obejmuje:

- 60 scenariuszy splitu `test`,
- oba cele: `makespan` i `total_distance`,
- 120 uruchomień nearest neighbor,
- 3600 uruchomień algorytmu genetycznego,
- 3720/3720 poprawnie zwalidowanych rekordów,
- 100% wykonalności obu algorytmów i 0 nieprzydzielonych dostaw.

Suma zapisanych czasów obliczeń wyniosła około 65 godzin i 32 minuty. Surowe
wyniki, snapshot i deterministyczny raport integralności są zamrożone w
`results/benchmark_test` i nie powinny być ponownie generowane ani edytowane.

## Wyniki końcowej analizy

Analiza jest końcowa, kompletna i pozbawiona ostrzeżeń o niepełnych danych.
Agreguje medianą 30 wyników GA przed sparowaniem z pojedynczym wynikiem NN,
tworząc 120 par scenariusz–cel.

- Dla makespanu mediana poprawy GA wynosi 14,19%, mediana różnicy 9,87 min,
  p po korekcie Holma 3,79e-11, a korelacja rangowo-biseryjna 0,997. GA
  wygrywa dla wszystkich rozmiarów.
- Dla dystansu mediana poprawy wynosi 6,58%, ale p=0,373 nie potwierdza
  ogólnej statystycznie istotnej przewagi GA. GA uzyskuje krótszy dystans dla
  10 i 25 dostaw, natomiast dla 50 dostaw NN jest lepszy, a mediana poprawy
  GA wynosi -8,74%.
- Typowe uruchomienie GA jest około 800–900 razy wolniejsze od NN.

Pełna interpretacja, wyniki czynnikowe i hashe znajdują się w
`docs/WYNIKI_BENCHMARKU.md`. Pięć tabel CSV, JSON, raport automatyczny i sześć
sprawdzonych wizualnie wykresów znajdują się w
`results/benchmark_test/analysis`.

## Walidacja i odtwarzalność

Generowanie benchmarku i resume nadal wymagają tego samego czystego commita,
protokołu, danych, konfiguracji i środowiska. Publiczne `validate-results`
działa historycznie i tylko do odczytu: sprawdza 3720/3720 rekordów, schemat,
wartości, unikalność, seedy, GA, protokół, hashe scenariuszy i konfiguracji,
hash CSV, hash snapshotu, source Git SHA oraz
`source_git_tracked_dirty=false`. Bieżący `HEAD`, platforma i Python nie
unieważniają prawidłowo zamrożonego benchmarku. Bez `.git` wszystkie kontrole
integralności nadal działają, a brak możliwości potwierdzenia istnienia
commita jest zgłaszany jawnie.

## Następny etap

Następną pracą jest przygotowanie właściwej pracy inżynierskiej w LaTeX-u.
Katalog `thesis/` nie został jeszcze utworzony. Źródłem będą pliki `.tex`,
bibliografia znajdzie się w `.bib`, wykresy i diagramy będą dołączane jako
grafiki, a rezultatem będzie skompilowany PDF. Struktura zostanie dopasowana
do oficjalnego szablonu lub wymagań uczelni. Obecny DOCX pozostaje wyłącznie
metryczką tematu i materiałem źródłowym, a nie szablonem pracy.

Pełnego benchmarku ani strojenia nie należy uruchamiać ponownie bez wyraźnego,
naukowo uzasadnionego powodu. Nie wolno optymalizować algorytmów po poznaniu
wyników testowych w ramach tego samego badania.
