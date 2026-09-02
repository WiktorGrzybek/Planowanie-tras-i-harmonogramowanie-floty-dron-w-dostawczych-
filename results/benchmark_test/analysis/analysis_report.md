# Automatyczny raport techniczny analizy

**Status:** KOMPLETNY

Oczekiwana liczba uruchomień GA na scenariusz i cel: 30.
Jednostką analizy jest scenariusz; GA jest najpierw agregowany medianą.

## Wyniki ogólne

| Cel | Pary | Mediana NN | Mediana GA | Mediana różnicy | Poprawa [%] | p Holm | Efekt |
|---|---:|---:|---:|---:|---:|---:|---:|
| makespan | 60 | 72.9909 | 60.3522 | 9.8716 | 14.19 | 3.79287e-11 | 0.997 |
| total_distance | 60 | 133.7687 | 129.1390 | 4.7063 | 6.58 | 0.373111 | 0.133 |

## Analizy eksploracyjne

Wygenerowano 14 porównań według rozmiaru, rozkładu i profilu ograniczeń. Ich p-value skorygowano metodą Holma w rodzinach cel–czynnik.

## Ostrzeżenia

- Brak ostrzeżeń o kompletności danych.

## Artefakty

- `paired_scenario_results.csv`
- `overall_comparison.csv`
- `factor_comparisons.csv`
- `runtime_summary.csv`
- `feasibility_summary.csv`
- `improvement_overall.png`
- `improvement_by_size.png`
- `improvement_by_distribution.png`
- `improvement_by_constraints.png`
- `runtime_by_size.png`
- `feasibility_rates.png`
- `statistical_summary.json`
- `analysis_report.md`
