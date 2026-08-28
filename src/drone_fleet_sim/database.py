from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from .models import Delivery, Drone, Scenario


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS scenarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    depot_x REAL NOT NULL,
    depot_y REAL NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS deliveries (
    scenario_id INTEGER NOT NULL,
    delivery_id TEXT NOT NULL,
    x REAL NOT NULL,
    y REAL NOT NULL,
    demand_kg REAL NOT NULL,
    service_time_min REAL NOT NULL,
    priority INTEGER NOT NULL,
    PRIMARY KEY (scenario_id, delivery_id),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS drones (
    scenario_id INTEGER NOT NULL,
    drone_id TEXT NOT NULL,
    speed_kmh REAL NOT NULL,
    max_range_km REAL NOT NULL,
    max_payload_kg REAL NOT NULL,
    max_deliveries INTEGER NOT NULL,
    available_from_min REAL NOT NULL,
    turnaround_time_min REAL NOT NULL DEFAULT 5.0,
    PRIMARY KEY (scenario_id, drone_id),
    FOREIGN KEY (scenario_id) REFERENCES scenarios(id) ON DELETE CASCADE
);
"""


class ScenarioRepository:
    """Minimalne repozytorium SQLite dla scenariuszy testowych."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(SCHEMA_SQL)
            drone_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(drones)").fetchall()
            }
            if "turnaround_time_min" not in drone_columns:
                connection.execute(
                    "ALTER TABLE drones ADD COLUMN "
                    "turnaround_time_min REAL NOT NULL DEFAULT 5.0"
                )

    def save(self, scenario: Scenario) -> None:
        self.initialize()
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO scenarios(name, depot_x, depot_y, metadata_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(name) DO UPDATE SET
                    depot_x=excluded.depot_x,
                    depot_y=excluded.depot_y,
                    metadata_json=excluded.metadata_json
                """,
                (
                    scenario.name,
                    scenario.depot_x,
                    scenario.depot_y,
                    json.dumps(scenario.metadata, ensure_ascii=False),
                ),
            )
            scenario_id = connection.execute(
                "SELECT id FROM scenarios WHERE name = ?", (scenario.name,)
            ).fetchone()["id"]
            connection.execute("DELETE FROM deliveries WHERE scenario_id = ?", (scenario_id,))
            connection.execute("DELETE FROM drones WHERE scenario_id = ?", (scenario_id,))
            connection.executemany(
                """
                INSERT INTO deliveries(
                    scenario_id, delivery_id, x, y, demand_kg, service_time_min, priority
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        scenario_id,
                        delivery.id,
                        delivery.x,
                        delivery.y,
                        delivery.demand_kg,
                        delivery.service_time_min,
                        delivery.priority,
                    )
                    for delivery in scenario.deliveries
                ],
            )
            connection.executemany(
                """
                INSERT INTO drones(
                    scenario_id, drone_id, speed_kmh, max_range_km,
                    max_payload_kg, max_deliveries, available_from_min,
                    turnaround_time_min
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        scenario_id,
                        drone.id,
                        drone.speed_kmh,
                        drone.max_range_km,
                        drone.max_payload_kg,
                        drone.max_deliveries,
                        drone.available_from_min,
                        drone.turnaround_time_min,
                    )
                    for drone in scenario.drones
                ],
            )

    def list_names(self) -> list[str]:
        self.initialize()
        with self.connect() as connection:
            rows = connection.execute("SELECT name FROM scenarios ORDER BY name").fetchall()
        return [row["name"] for row in rows]

    def load(self, name: str) -> Scenario:
        self.initialize()
        with self.connect() as connection:
            scenario_row = connection.execute(
                "SELECT * FROM scenarios WHERE name = ?", (name,)
            ).fetchone()
            if scenario_row is None:
                raise KeyError(f"Nie znaleziono scenariusza: {name}")
            delivery_rows = connection.execute(
                "SELECT * FROM deliveries WHERE scenario_id = ? ORDER BY delivery_id",
                (scenario_row["id"],),
            ).fetchall()
            drone_rows = connection.execute(
                "SELECT * FROM drones WHERE scenario_id = ? ORDER BY drone_id",
                (scenario_row["id"],),
            ).fetchall()

        return Scenario(
            name=scenario_row["name"],
            depot_x=scenario_row["depot_x"],
            depot_y=scenario_row["depot_y"],
            deliveries=tuple(
                Delivery(
                    id=row["delivery_id"],
                    x=row["x"],
                    y=row["y"],
                    demand_kg=row["demand_kg"],
                    service_time_min=row["service_time_min"],
                    priority=row["priority"],
                )
                for row in delivery_rows
            ),
            drones=tuple(
                Drone(
                    id=row["drone_id"],
                    speed_kmh=row["speed_kmh"],
                    max_range_km=row["max_range_km"],
                    max_payload_kg=row["max_payload_kg"],
                    max_deliveries=row["max_deliveries"],
                    available_from_min=row["available_from_min"],
                    turnaround_time_min=row["turnaround_time_min"],
                )
                for row in drone_rows
            ),
            metadata=json.loads(scenario_row["metadata_json"]),
        )
