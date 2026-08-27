from drone_fleet_sim.geometry import euclidean_distance, path_distance


def test_euclidean_distance() -> None:
    assert euclidean_distance((0.0, 0.0), (3.0, 4.0)) == 5.0


def test_path_distance() -> None:
    assert path_distance([(0.0, 0.0), (3.0, 4.0), (3.0, 0.0)]) == 9.0
