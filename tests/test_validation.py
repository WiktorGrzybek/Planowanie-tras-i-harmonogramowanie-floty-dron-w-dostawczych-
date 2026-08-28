from math import inf, nan

import pytest

from drone_fleet_sim.models import Delivery, Drone, Scenario
from drone_fleet_sim.objective import ObjectiveConfig


@pytest.mark.parametrize("value", [nan, inf, -inf])
def test_delivery_rejects_non_finite_coordinates(value: float) -> None:
    with pytest.raises(ValueError, match="skończoną liczbą"):
        Delivery("A", value, 0.0)


def test_drone_rejects_non_finite_numeric_value() -> None:
    with pytest.raises(ValueError, match="skończoną liczbą"):
        Drone("D1", 40.0, inf, 2.0, 2)


def test_scenario_rejects_non_finite_depot() -> None:
    with pytest.raises(ValueError, match="skończoną liczbą"):
        Scenario(
            "invalid",
            nan,
            0.0,
            (),
            (Drone("D1", 40.0, 10.0, 2.0, 2),),
        )


def test_objective_rejects_non_finite_penalty() -> None:
    with pytest.raises(ValueError, match="skończona"):
        ObjectiveConfig(unassigned_delivery_penalty=nan).validate()
