from drone_fleet_sim.analysis import wilcoxon_signed_rank


def test_wilcoxon_effect_direction_is_positive_when_ga_is_better() -> None:
    result = wilcoxon_signed_rank([1.0, 2.0, 3.0, 4.0])

    assert result["n_nonzero"] == 4
    assert result["rank_biserial"] == 1.0
    assert 0.0 <= result["p_value_two_sided"] <= 1.0


def test_wilcoxon_handles_all_zero_differences() -> None:
    result = wilcoxon_signed_rank([0.0, 0.0])

    assert result["n_nonzero"] == 0
    assert result["p_value_two_sided"] == 1.0
