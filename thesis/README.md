# Praca inżynierska

[main.pdf](main.pdf) to złożona praca. Plik [main.tex](main.tex) zawiera dane
autora, tytuł i kolejność rozdziałów. Skład opiera się na klasie `urdpl.cls`
oraz znaku uczelni z dostarczonego szablonu `ThesisLatexUR.zip`.

## Kompilacja w Windows

1. Zainstaluj dystrybucję LaTeX z programami `pdflatex` i `bibtex`.
   Przy pierwszej kompilacji MiKTeX może poprosić o pobranie pakietów
   wykorzystywanych przez szablon, m.in. rodziny fontów NewTX. Do osi
   czasu w rozdziale 3 potrzebny jest również pakiet PGF/TikZ.
2. W katalogu głównym projektu uruchom w CMD:

   ```bat
   thesis\build.cmd
   ```

3. Otwórz `thesis\main.pdf`. Skrypt wykonuje w katalogu pracy kolejno
   `pdflatex main.tex`, `bibtex main` i jeszcze dwa przebiegi `pdflatex main.tex`,
   aby odnośniki, bibliografia i spisy miały aktualne numery stron.
4. Opcjonalnie uruchom `thesis\clean.cmd`, aby usunąć pomocnicze pliki składu.

## Edycja

- Treść rozdziałów znajduje się w `chapters/`. Plik
  `05a_interfejs.tex` opisuje korzystanie z interfejsu graficznego.
- Wykaz oznaczeń i streszczenia polskie i angielskie są w `frontmatter/`.
- Bibliografię edytuj w `bibliografia.bib`. Grafiki i zrzuty ekranu są
  w `figures/`.
- Tabele badawcze opierają się na zamrożonym zbiorze w
  `../results/benchmark_test/analysis/`. Czasy z tego zbioru dotyczą
  wersji eksperymentalnej 0.6.1. Własne przykłady uruchamiane w GUI
  służą do demonstracji.

## Sprawdzenie liczb z rozdziału 7

Po walidacji danych według głównego README uruchom w katalogu projektu
`python thesis/sprawdz_wyniki.py`. Skrypt porównuje 120 par z danymi
źródłowymi. Dla każdej mapy i celu sprawdza wynik NN, medianę 30 prób GA,
różnicę i poprawę procentową. Następnie odtwarza liczby wygranych i remisów,
mediany rozstępów międzykwartylowych oraz liczbę wcześniejszych zatrzymań.
Nie uruchamia algorytmów i nie zapisuje wyników.
