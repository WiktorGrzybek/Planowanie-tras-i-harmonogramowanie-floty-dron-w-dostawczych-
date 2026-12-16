"""Lokalny interfejs do planowania tras na kopiach scenariuszy demonstracyjnych."""

from __future__ import annotations

import json
import math
import webbrowser
from dataclasses import replace
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from threading import Lock
from time import perf_counter
from urllib.parse import unquote, urlsplit

from .algorithms import GeneticAlgorithmConfig, solve_genetic, solve_nearest_neighbor
from .evaluation import build_trip_plan
from .models import Scenario
from .objective import ObjectiveConfig
from .scenario_io import scenario_from_dict, scenario_to_dict


DEMO_GA = GeneticAlgorithmConfig(population_size=24, generations=35, stagnation_generations=12)
ASSETS = {
    "/": ("index.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
}
MAX_BODY = 128 * 1024


def _read_scenario(data: object) -> Scenario:
    if not isinstance(data, dict):
        raise ValueError("Scenariusz musi być obiektem JSON.")
    if not isinstance(data.get("name"), str) or not data["name"].strip():
        raise ValueError("Podaj nazwę scenariusza.")
    for key, limit, label in (("deliveries", 30, "dostaw"), ("drones", 8, "dronów")):
        rows = data.get(key)
        if not isinstance(rows, list) or not 1 <= len(rows) <= limit:
            raise ValueError(f"Wybierz od 1 do {limit} {label}.")
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get("id"), str) or not row["id"].strip():
                raise ValueError("Każdy dron i każda dostawa wymagają identyfikatora.")
            for name, value in row.items():
                if name != "id" and (type(value) not in (int, float) or not math.isfinite(value)):
                    raise ValueError(f"{row['id']}: pole {name} wymaga skończonej liczby.")
            for name in ("max_deliveries", "priority"):
                if name in row and type(row[name]) is not int:
                    raise ValueError(f"{row['id']}: {name} wymaga liczby całkowitej.")
    depot = data.get("depot")
    if not isinstance(depot, dict) or any(
        type(depot.get(k)) not in (int, float) or not math.isfinite(depot[k])
        for k in ("x", "y")
    ):
        raise ValueError("Podaj dwie współrzędne magazynu.")
    try:
        return scenario_from_dict(data)
    except (KeyError, TypeError) as error:
        raise ValueError(f"Sprawdź pola scenariusza. {error}") from error


def _unassigned_reason(scenario: Scenario, delivery_id: str) -> str:
    """Sprawdź osobny lot z jedną paczką według tych samych reguł co planer."""
    trips = [build_trip_plan(scenario, drone, (delivery_id,)) for drone in scenario.drones]
    if any(trip.feasible for trip in trips):
        return "Możliwy jest osobny lot. Sprawdź przydział w harmonogramie."
    issues = []
    if all("max_payload_kg" in trip.violations for trip in trips):
        issues.append("masa paczki przekracza udźwig każdego drona")
    if all("max_range_km" in trip.violations for trip in trips):
        issues.append("lot z powrotem do magazynu przekracza zasięg każdego drona")
    if not issues:
        return "Żaden dron nie ma jednocześnie wystarczającego udźwigu i zasięgu."
    return " i ".join(issues).capitalize() + "."


def plan(payload):
    if not isinstance(payload, dict):
        raise ValueError("Oczekiwano obiektu z parametrami planowania.")
    algorithm = payload.get("algorithm")
    if algorithm not in ("both", "nearest_neighbor", "genetic"):
        raise ValueError("Wybierz NN, GA lub obie metody.")
    objective = ObjectiveConfig(metric=payload.get("objective"))
    objective.validate()
    seed = payload.get("seed", 42)
    if type(seed) is not int or not 0 <= seed <= 2**31 - 1:
        raise ValueError("Ziarno GA musi być liczbą całkowitą od 0 do 2147483647.")
    scenario = _read_scenario(payload.get("scenario"))
    solutions = []
    for method in ("nearest_neighbor", "genetic"):
        if algorithm not in ("both", method):
            continue
        start = perf_counter()
        if method == "nearest_neighbor":
            solution = solve_nearest_neighbor(scenario, objective)
        else:
            solution = solve_genetic(scenario, replace(DEMO_GA, seed=seed), objective).solution
        elapsed = perf_counter() - start
        reasons = {
            key: _unassigned_reason(scenario, key) for key in solution.unassigned_delivery_ids
        }
        solutions.append(
            {
                **solution.to_dict(),
                "algorithm": method,
                "runtime_s": elapsed,
                "unassigned_reasons": reasons,
            }
        )
    return {"solutions": solutions}


def make_server(scenario_dir: Path, port: int = 0):
    examples = {}
    for path in sorted(scenario_dir.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
            examples[path.stem] = scenario_to_dict(_read_scenario(data))
        except (ValueError, OverflowError, RecursionError) as error:
            raise ValueError(f"{path.name}: {error}") from error
    if not examples:
        raise ValueError(f"Brak przykładowych scenariuszy w {scenario_dir}. Uruchom GUI z katalogu projektu.")
    assets = files("drone_fleet_sim").joinpath("gui_assets")
    planning = Lock()

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status, body, mime="application/json"):
            if mime == "application/json":
                body = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            path = unquote(urlsplit(self.path).path)
            scenario_id = path.removeprefix("/api/scenarios/")
            if path in ASSETS:
                filename, mime = ASSETS[path]
                self._reply(200, assets.joinpath(filename).read_bytes(), mime)
            elif path == "/api/scenarios":
                self._reply(200, {"scenarios": [{"id": k, "name": v["name"]} for k, v in examples.items()],
                                  "default_id": "small" if "small" in examples else next(iter(examples))})
            elif path.startswith("/api/scenarios/") and scenario_id in examples:
                self._reply(200, examples[scenario_id])
            else:
                self._reply(404, {"error": "Nie znaleziono zasobu."})

        def do_POST(self):
            if self.path not in ("/api/plan", "/api/validate-scenario"):
                return self._reply(404, {"error": "Nieznane polecenie."})
            origin = self.headers.get("Origin")
            if origin and origin not in (f"http://127.0.0.1:{self.server.server_port}",
                                         f"http://localhost:{self.server.server_port}"):
                return self._reply(403, {"error": "Uruchom planer w jego lokalnej karcie."})
            if self.headers.get_content_type() != "application/json":
                return self._reply(415, {"error": "Wymagany format application/json."})
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 0 < length <= MAX_BODY:
                    return self._reply(413, {"error": "Niepoprawny rozmiar danych."})
                payload = json.loads(self.rfile.read(length))
                if self.path == "/api/validate-scenario":
                    data = payload.get("scenario") if isinstance(payload, dict) else None
                    result = {"scenario": scenario_to_dict(_read_scenario(data))}
                else:
                    if not planning.acquire(blocking=False):
                        return self._reply(
                            HTTPStatus.CONFLICT, {"error": "Trwa obliczanie innego planu."}
                        )
                    try:
                        result = plan(payload)
                    finally:
                        planning.release()
                self._reply(200, result)
            except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as error:
                self._reply(400, {"error": f"Sprawdź dane scenariusza. {error}"})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def run_gui(directory: Path, port: int, open_browser: bool) -> int:
    if not 0 <= port <= 65535:
        raise ValueError("Port musi należeć do zakresu 0–65535.")
    with make_server(directory, port) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"Planer floty: {url}\nAby zakończyć, naciśnij Ctrl+C.", flush=True)
        if open_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0
