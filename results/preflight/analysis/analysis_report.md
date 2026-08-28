# Automatyczny raport techniczny analizy

**Status:** DIAGNOSTYCZNY — DANE NIEPEŁNE

Oczekiwana liczba uruchomień GA na scenariusz i cel: 30.
Jednostką analizy jest scenariusz; GA jest najpierw agregowany medianą.

## Wyniki ogólne

| Cel | Pary | Mediana NN | Mediana GA | Mediana różnicy | Poprawa [%] | p Holm | Efekt |
|---|---:|---:|---:|---:|---:|---:|---:|
| makespan | 1 | 32.6092 | 31.4457 | 1.1635 | 3.57 | 1 | 1.000 |
| total_distance | 1 | 36.0884 | 39.3077 | -3.2193 | -8.92 | 1 | -1.000 |

## Analizy eksploracyjne

Wygenerowano 6 porównań według rozmiaru, rozkładu i profilu ograniczeń. Ich p-value skorygowano metodą Holma w rodzinach cel–czynnik.

## Ostrzeżenia

- Analiza wykonana z --allow-incomplete ma charakter wyłącznie diagnostyczny.
- tuning_n10_clustered_normal_r01/makespan: oczekiwano 30 wyników GA, otrzymano 2.
- tuning_n10_clustered_normal_r01/total_distance: oczekiwano 30 wyników GA, otrzymano 2.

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
