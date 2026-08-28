from drone_fleet_sim.database import ScenarioRepository
from drone_fleet_sim.models import Delivery, Drone, Scenario


def test_database_roundtrip(tmp_path) -> None:
    scenario = Scenario(
        name="roundtrip",
        depot_x=1.0,
        depot_y=2.0,
        deliveries=(Delivery("P1", 3.0, 4.0, 0.5),),
        drones=(Drone("D1", 40.0, 20.0, 2.0, 3, turnaround_time_min=7.5),),
        metadata={"source": "test"},
    )
    repository = ScenarioRepository(tmp_path / "test.sqlite")
    repository.save(scenario)
    loaded = repository.load("roundtrip")
    assert loaded == scenario
    assert repository.list_names() == ["roundtrip"]
