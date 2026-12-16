@echo off
setlocal
cd /d "%~dp0" || exit /b 1
pdflatex -interaction=nonstopmode -halt-on-error main.tex || exit /b 1
bibtex main || exit /b 1
pdflatex -interaction=nonstopmode -halt-on-error main.tex || exit /b 1
pdflatex -interaction=nonstopmode -halt-on-error main.tex || exit /b 1
echo Gotowe: main.pdf
