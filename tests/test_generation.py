from dataclasses import replace

from drone_fleet_sim.configuration import (
    load_application_config,
    load_experiment_protocol,
)
from drone_fleet_sim.generation import (
    generate_benchmark,
    generate_scenario,
    iter_instance_specs,
)
from drone_fleet_sim.geometry import euclidean_distance
from drone_fleet_sim.scenario_io import scenario_to_dict


def test_configuration_files_are_active_and_valid() -> None:
    app = load_application_config("config/default.json")
    protocol = load_experiment_protocol("config/experiment.json")

    assert app.genetic_algorithm.initialization == "random"
    assert protocol.instance_count("tuning") == 24
    assert protocol.instance_count("test") == 60
    assert protocol.ga_repetitions == 30
    assert len(protocol.tuning_grid) == 6
    assert (
        protocol.instance_count("tuning")
        * len(protocol.objectives)
        * len(protocol.tuning_grid)
        * protocol.tuning_repetitions
    ) == 1440
    assert {
        candidate["population_size"] * candidate["generations"]
        for candidate in protocol.tuning_grid
    } == {12_000}


def test_generator_is_deterministic_and_individually_feasible() -> None:
    protocol = load_experiment_protocol("config/experiment.json")
    spec = next(iter(iter_instance_specs(protocol, "test")))

    first = generate_scenario(protocol, spec)
    second = generate_scenario(protocol, spec)

    assert scenario_to_dict(first) == scenario_to_dict(second)
    assert all(
        any(
            2.0 * euclidean_distance(first.depot, (delivery.x, delivery.y))
            <= drone.max_range_km + 1e-9
            and delivery.demand_kg <= drone.max_payload_kg + 1e-9
            for drone in first.drones
        )
        for delivery in first.deliveries
    )


def test_full_benchmark_has_disjoint_expected_splits(tmp_path) -> None:
    protocol = load_experiment_protocol("config/experiment.json")

    manifest = generate_benchmark(protocol, tmp_path)

    tuning = [row for row in manifest["instances"] if row["split"] == "tuning"]
    test = [row for row in manifest["instances"] if row["split"] == "test"]
    assert len(tuning) == 24
    assert len(test) == 60
    assert {row["instance_seed"] for row in tuning}.isdisjoint(
        {row["instance_seed"] for row in test}
    )
    assert len(list((tmp_path / "tuning").glob("*.json"))) == 24
    assert len(list((tmp_path / "test").glob("*.json"))) == 60


def tiny_protocol():
    protocol = load_experiment_protocol("config/experiment.json")
    generator = dict(protocol.generator)
    generator["fleet_size_by_delivery_count"] = {"3": 2}
    return replace(
        protocol,
        sizes=(3,),
        test_replicas=1,
        tuning_replicas=1,
        ga_repetitions=2,
        generator=generator,
    )
