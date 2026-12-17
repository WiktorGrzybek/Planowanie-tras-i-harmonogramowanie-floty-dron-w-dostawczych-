"""Kontrola zgodności tabeli par z surowymi wynikami analizowanymi w pracy."""

from pathlib import Path
from runpy import run_path

import pytest


SCRIPT = Path(__file__).resolve().parents[1] / "thesis" / "sprawdz_wyniki.py"


def test_published_pairs_match_raw_results(capsys):
    run_path(str(SCRIPT), run_name="__main__")
    assert capsys.readouterr().out.count("GA/NN/remis") == 6


@pytest.mark.parametrize("field", [
    "nn_value", "ga_median_value", "difference_nn_minus_ga", "improvement_percent", "size",
])
def test_thesis_check_rejects_changed_pair(field):
    check_pair = run_path(str(SCRIPT))["check_pair"]
    meta = {"size": "10", "spatial_distribution": "uniform", "constraint_profile": "normal"}
    rows = [{**meta, "algorithm": "nearest_neighbor", "objective_value": "20"}]
    rows.extend(
        {**meta, "algorithm": "genetic_algorithm", "algorithm_seed": str(seed),
         "objective_value": str(seed)}
        for seed in range(1, 31)
    )
    pair = {
        **meta, "scenario": "mapa", "objective_metric": "makespan",
        "nn_value": "20", "ga_median_value": "15.5",
        "difference_nn_minus_ga": "4.5", "improvement_percent": "22.5",
    }
    assert check_pair(pair, rows)[:2] == (20, 15.5)
    with pytest.raises(ValueError, match=field):
        check_pair({**pair, field: "99"}, rows)
