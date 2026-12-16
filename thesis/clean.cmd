@echo off
cd /d "%~dp0" || exit /b 1
del /q main.aux main.bbl main.blg main.log main.out main.toc main.lof main.lot main.lol main.run.xml main.bcf main.fdb_latexmk main.fls 2>nul
