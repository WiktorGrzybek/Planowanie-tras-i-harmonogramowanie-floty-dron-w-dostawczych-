"use strict";

const byId = (id) => document.getElementById(id);
const colors = [
  "#087d68",
  "#d56e29",
  "#5166ab",
  "#9b468a",
  "#197da0",
  "#97832c",
  "#974749",
  "#47664b",
];
const limits = { drones: 8, deliveries: 30 };
const labels = { small: "Mały", medium: "Średni", tight: "Ograniczona flota" };
const model = {
  scenario: null,
  selectedId: "",
  solutions: [],
  selected: 0,
  list: "drones",
  view: "map",
  adding: false,
  loading: false,
  computing: false,
  modified: false,
  revision: 0,
};
const formatNumber = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 2 });
const formatSeconds = new Intl.NumberFormat("pl-PL", { maximumFractionDigits: 3 });
const fmt = (n) => Number.isFinite(n) ? formatNumber.format(n) : "—";
const isNN = (plan) => plan.algorithm === "nearest_neighbor";
const shortName = (plan) => (isNN(plan) ? "NN" : "GA");
const fullName = (plan) => (isNN(plan) ? "Najbliższy sąsiad" : "Genetyczny");
const color = (i) => colors[i % colors.length];
const current = () => model.solutions[model.selected];
const notice = (text, error = false) => {
  byId("notice").textContent = text;
  byId("notice").classList.toggle("error", error);
};
const press = (node, on) => node.setAttribute("aria-pressed", String(on));

function el(tag, css, text) {
  const node = document.createElement(tag);
  if (css) node.className = css;
  if (text !== undefined) node.textContent = text;
  return node;
}
function button(css, text, action) {
  const node = el("button", css, text);
  node.type = "button";
  node.addEventListener("click", action);
  return node;
}
function swatch(fill) {
  const node = el("i", "swatch");
  node.style.setProperty("--color", fill);
  return node;
}
async function request(path, options) {
  const response = await fetch(path, options);
  const value = await response.json().catch(() => ({}));
  if (!response.ok)
    throw new Error(value.error || value.message || "Błąd serwera " + response.status);
  return value;
}
function refresh() {
  drawMap();
  renderItems();
  renderSolutions();
  renderResults();
  renderSchedule();
  controls();
}
function controls() {
  const unavailable = !model.scenario || model.loading;
  byId("run").disabled = unavailable || model.computing || model.scenario.deliveries.length === 0;
  byId("runText").textContent = model.computing ? "Obliczanie…" : "Wyznacz trasy";
  byId("scenario").disabled = model.loading;
  byId("openFile").disabled = model.loading;
  byId("save").disabled = unavailable || model.scenario.deliveries.length === 0;
  byId("seed").disabled = byId("algorithm").value === "nearest_neighbor";
  byId("addItem").disabled = unavailable || model.scenario[model.list].length >= limits[model.list];
  byId("addOnMap").disabled = unavailable || model.scenario.deliveries.length >= limits.deliveries;
  press(byId("addOnMap"), model.adding);
  byId("map").classList.toggle("adding", model.adding);
  byId("mapHint").textContent = model.adding
    ? "Kliknij wolne miejsce na mapie, aby określić położenie nowej dostawy."
    : "Wybierz punkt dostawy, aby zmienić jego dane.";
  press(byId("mapTab"), model.view === "map");
  press(byId("scheduleTab"), model.view === "schedule");
  byId("mapPane").hidden = model.view !== "map";
  byId("schedulePane").hidden = model.view !== "schedule";
  press(byId("fleetTab"), model.list === "drones");
  press(byId("deliveriesTab"), model.list === "deliveries");
  byId("addItem").textContent = model.list === "drones" ? "＋ Dodaj drona" : "＋ Dodaj dostawę";
}
function invalidate(text, scenarioEdit = false) {
  model.revision++;
  model.solutions = [];
  model.selected = 0;
  if (scenarioEdit) model.modified = true;
  notice(text);
  refresh();
}
async function loadScenario(id) {
  const before = model.selectedId;
  if (model.modified && !confirm("Wczytać inny scenariusz i odrzucić lokalne zmiany?")) {
    byId("scenario").value = before;
    return;
  }
  model.loading = true;
  model.revision++;
  controls();
  try {
    const data = await request("/api/scenarios/" + encodeURIComponent(id));
    model.scenario = data;
    model.selectedId = id;
    model.modified = false;
    model.adding = false;
    byId("scenario").querySelector("option[data-file]")?.remove();
    invalidate("Scenariusz gotowy. Wyznacz trasy lub zmień dane po prawej stronie.");
  } catch (error) {
    byId("scenario").value = before;
    notice(error.message, true);
  } finally {
    model.loading = false;
    controls();
  }
}
async function run() {
  const seed = byId("seed");
  if (!seed.disabled && !seed.reportValidity()) return;
  model.computing = true;
  const revision = model.revision;
  controls();
  notice("Trwa obliczanie planu dla wybranej floty…");
  try {
    const result = await request("/api/plan", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scenario: model.scenario,
        algorithm: byId("algorithm").value,
        objective: byId("objective").value,
        seed: seed.disabled ? 42 : Number(seed.value),
      }),
    });
    if (revision !== model.revision) return;
    if (!Array.isArray(result.solutions) || !result.solutions.length)
      throw new Error("Serwer nie zwrócił planu.");
    model.solutions = result.solutions;
    model.selected = 0;
    model.adding = false;
    if (model.solutions.some((plan) => !plan.feasible)) {
      notice(
        "Plan niepełny. Pod tabelą znajdziesz przyczyny. Kliknij czerwony punkt, aby zmienić dostawę.",
        true,
      );
    } else {
      notice(
        model.solutions.length > 1
          ? "Plany gotowe. Wybierz NN lub GA nad mapą, aby porównać przebieg misji."
          : "Plan gotowy. Otwórz harmonogram, aby sprawdzić kolejność dostaw i czasy misji.",
      );
    }
    refresh();
  } catch (error) {
    if (revision === model.revision) notice(error.message, true);
  } finally {
    model.computing = false;
    controls();
  }
}

const deliveryFields = [
  ["id", "Identyfikator", "text"],
  ["x", "X (km)"],
  ["y", "Y (km)"],
  ["demand_kg", "Masa paczki (kg)", "positive"],
  ["service_time_min", "Obsługa (min)", "zero"],
  ["priority", "Priorytet", "integer"],
];
const droneFields = [
  ["id", "Identyfikator", "text"],
  ["speed_kmh", "Prędkość (km/h)", "positive"],
  ["max_range_km", "Zasięg misji (km)", "positive"],
  ["max_payload_kg", "Udźwig (kg)", "positive"],
  ["max_deliveries", "Dostawy na misję", "integer"],
  ["available_from_min", "Dostępny od (min)", "zero"],
  ["turnaround_time_min", "Przerwa techniczna (min)", "zero"],
];
let editing = null;
function nextId(list, prefix) {
  const ids = new Set(list.map((item) => item.id));
  let n = 1;
  const identifier = () => prefix + (prefix === "P" ? String(n).padStart(2, "0") : n);
  while (ids.has(identifier())) n++;
  return identifier();
}
function editItem(group, index, location) {
  if (!model.scenario || model.loading) return;
  const list = model.scenario[group];
  const fresh = index === null;
  if (fresh && list.length >= limits[group]) return;
  const fleet = group === "drones";
  const fields = fleet ? droneFields : deliveryFields;
  const defaults = fleet
    ? { ...list[0], id: nextId(list, "D") }
    : {
        id: nextId(list, "P"),
        ...(location || model.scenario.depot),
        demand_kg: 1,
        service_time_min: 1,
        priority: 1,
      };
  const value = fresh ? defaults : list[index];
  editing = { group, index, fields, old: value };
  byId("editorTitle").textContent = (fresh ? "Dodaj" : "Edytuj") + (fleet ? " drona" : " dostawę");
  byId("editorHint").textContent = fleet
    ? "Zasięg obejmuje całą misję z powrotem do magazynu."
    : "Współrzędne są w kilometrach. Priorytet zachowujemy w danych, bez wpływu na porównanie NN i GA.";
  byId("fields").replaceChildren();
  fields.forEach(([key, title, kind]) => {
    const label = el("label", null, title);
    const input = el("input");
    input.name = key;
    input.required = true;
    input.type = kind === "text" ? "text" : "number";
    if (input.type === "number") {
      input.step = kind === "integer" ? "1" : "any";
      if (kind === "integer") input.min = "1";
      if (kind === "zero" || kind === "positive") input.min = "0";
    }
    input.value = value[key] ?? (key === "priority" ? 1 : 0);
    label.append(input);
    byId("fields").append(label);
  });
  byId("remove").hidden = fresh;
  byId("remove").disabled = fleet && list.length === 1;
  byId("editError").textContent = "";
  byId("editor").showModal();
}
function submitEdit(event) {
  event.preventDefault();
  const { group, index, fields, old } = editing;
  const list = model.scenario[group];
  const value = { ...old };
  for (const [key, , kind] of fields) {
    const raw = byId("editForm").elements.namedItem(key).value.trim();
    value[key] = kind === "text" ? raw : Number(raw);
    if (
      !raw ||
      (kind !== "text" && !Number.isFinite(value[key])) ||
      (kind === "positive" && value[key] <= 0)
    ) {
      byId("editError").textContent =
        "Uzupełnij wszystkie pola. Masa, udźwig, prędkość i zasięg muszą być dodatnie.";
      return;
    }
  }
  if (list.some((item, i) => i !== index && item.id === value.id)) {
    byId("editError").textContent = "Ten identyfikator jest już używany.";
    return;
  }
  if (index === null) list.push(value);
  else list[index] = value;
  model.list = group;
  model.adding = false;
  byId("editor").close();
  invalidate("Zmieniono scenariusz. Wyznacz trasy dla nowych danych.", true);
}
function removeItem() {
  const { group, index } = editing;
  if (index === null || (group === "drones" && model.scenario.drones.length === 1)) return;
  model.scenario[group].splice(index, 1);
  byId("editor").close();
  invalidate("Usunięto element. Wyznacz trasy ponownie.", true);
}
function renderItems() {
  const box = byId("items");
  box.replaceChildren();
  if (!model.scenario) return;
  const fleet = model.list === "drones";
  const list = model.scenario[model.list];
  byId("fleetCount").textContent = model.scenario.drones.length;
  byId("deliveryCount").textContent = model.scenario.deliveries.length;
  list.forEach((v, i) => {
    const row = button("side-row", "", () => editItem(model.list, i));
    const top = el("div", "row-top");
    top.append(
      swatch(fleet ? color(i) : "#488276"),
      el("strong", null, v.id),
      el("span", "edit-link", "Edytuj ↗"),
    );
    const info = el("div", "facts");
    const facts = fleet
      ? [
          fmt(v.speed_kmh) + " km/h",
          "zasięg " + fmt(v.max_range_km) + " km",
          "udźwig " + fmt(v.max_payload_kg) + " kg",
          "do " + v.max_deliveries + " dostaw",
          "od " + fmt(v.available_from_min ?? 0) + " min",
          "przerwa " + fmt(v.turnaround_time_min ?? 5) + " min",
        ]
      : [
          "(" + fmt(v.x) + "; " + fmt(v.y) + ") km",
          fmt(v.demand_kg) + " kg",
          fmt(v.service_time_min) + " min",
        ];
    facts.forEach((t) => info.append(el("span", null, t)));
    row.append(top, info);
    box.append(row);
  });
  if (!list.length)
    box.append(el("p", "empty", "Dodaj pierwszą dostawę, wpisując współrzędne lub klikając mapę."));
}

const svgNS = "http://www.w3.org/2000/svg";
function svg(tag, attrs = {}, text) {
  const node = document.createElementNS(svgNS, tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
}
let mapWorld = null;
function drawMap() {
  const map = byId("map");
  map.replaceChildren();
  if (!model.scenario) return;
  const { depot, deliveries, drones } = model.scenario;
  const xs = [depot.x, ...deliveries.map((d) => d.x)],
    ys = [depot.y, ...deliveries.map((d) => d.y)];
  const xMin = Math.min(...xs),
    xMax = Math.max(...xs),
    yMin = Math.min(...ys),
    yMax = Math.max(...ys);
  const scale = Math.min(615 / Math.max(4, xMax - xMin), 250 / Math.max(4, yMax - yMin));
  const cx = (xMax + xMin) / 2,
    cy = (yMax + yMin) / 2;
  const project = (p) => [380 + (p.x - cx) * scale, 180 - (p.y - cy) * scale];
  mapWorld = (x, y) => ({
    x: Math.round((cx + (x - 380) / scale) * 100) / 100,
    y: Math.round((cy - (y - 180) / scale) * 100) / 100,
  });
  const [dx, dy] = project(depot);
  const rawStep = 50 / scale;
  const mag = 10 ** Math.floor(Math.log10(rawStep));
  const step = [1, 2, 5, 10].find((s) => s * mag >= rawStep) * mag;
  const gap = step * scale;
  const origin = project({ x: 0, y: 0 });
  const grid = svg("g", { stroke: "#d8e1d6", "stroke-width": 1 });
  for (let x = ((origin[0] % gap) + gap) % gap; x < 760; x += gap)
    grid.append(svg("line", { x1: x, y1: 0, x2: x, y2: 360 }));
  for (let y = ((origin[1] % gap) + gap) % gap; y < 360; y += gap)
    grid.append(svg("line", { x1: 0, y1: y, x2: 760, y2: y }));
  map.append(grid);
  const where = new Map(deliveries.map((d) => [d.id, d]));
  const plan = current();
  const assigned = new Map();
  if (plan)
    for (const schedule of plan.schedules) {
      const droneIndex = drones.findIndex((d) => d.id === schedule.drone_id);
      const shade = color(Math.max(0, droneIndex));
      for (const trip of schedule.trips) {
        const points = [
          depot,
          ...trip.delivery_ids.map((id) => where.get(id)).filter(Boolean),
          depot,
        ]
          .map((p) => project(p).join(","))
          .join(" ");
        const line = svg("polyline", {
          points,
          fill: "none",
          stroke: shade,
          "stroke-width": 2.7,
          "stroke-linejoin": "round",
          opacity: 0.83,
        });
        if (trip.trip_index % 2 === 0) line.setAttribute("stroke-dasharray", "7 3");
        line.append(
          svg(
            "title",
            {},
            schedule.drone_id +
              " / misja " +
              trip.trip_index +
              ": " +
              trip.delivery_ids.join(" → "),
          ),
        );
        map.append(line);
        trip.delivery_ids.forEach((id) => assigned.set(id, shade));
      }
    }
  deliveries.forEach((d, i) => {
    const [x, y] = project(d);
    const group = svg("g", {
      class: "map-point",
      transform: "translate(" + x + " " + y + ")",
      tabindex: 0,
      role: "button",
      "aria-label": "Edytuj dostawę " + d.id,
    });
    group.append(
      svg("circle", { r: 11, fill: "transparent" }),
      svg("circle", {
        r: 5.7,
        fill: assigned.get(d.id) || (plan ? "#bb2737" : "#477b70"),
        stroke: "white",
        "stroke-width": 2.2,
      }),
      svg(
        "text",
        {
          x: 9,
          y: -8,
          "font-size": 12,
          "font-weight": 650,
          fill: "#1e3b38",
          stroke: "#f0f3ec",
          "stroke-width": 3,
          "paint-order": "stroke",
        },
        d.id,
      ),
      svg("title", {}, d.id + " · " + fmt(d.demand_kg) + " kg"),
    );
    group.addEventListener("click", (e) => {
      e.stopPropagation();
      editItem("deliveries", i);
    });
    group.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        editItem("deliveries", i);
      }
    });
    map.append(group);
  });
  const home = svg("g", {
    transform: "translate(" + dx + " " + dy + ")",
    "pointer-events": "none",
  });
  home.append(
    svg("path", {
      d: "M0 -9 9 0 0 9 -9 0Z",
      fill: "#0f3533",
      stroke: "white",
      "stroke-width": 2.5,
    }),
    svg("title", {}, "Magazyn"),
  );
  map.append(home);
  map.append(
    svg("path", {
      d: "M15 337v5h" + gap + "v-5",
      fill: "none",
      stroke: "#65796d",
      "stroke-width": 1.5,
    }),
    svg("text", { x: 15, y: 332, "font-size": 11, fill: "#4d6559" }, fmt(step) + " km"),
  );
  const legend = byId("legend");
  legend.replaceChildren();
  const homeLegend = el("span");
  homeLegend.append(el("i", "home"), "Magazyn");
  legend.append(homeLegend);
  if (plan)
    drones.forEach((d, i) => {
      const label = el("span");
      label.append(swatch(color(i)), d.id);
      legend.append(label);
    });
  else {
    const label = el("span");
    label.append(swatch("#477b70"), "Dostawa");
    legend.append(label);
  }
  if (plan?.unassigned_delivery_ids.length) {
    const label = el("span");
    label.append(swatch("#bb2737"), "Bez przydziału");
    legend.append(label);
  }
}

function renderSolutions() {
  const box = byId("solutions");
  box.replaceChildren();
  model.solutions.forEach((plan, i) => {
    const pick = button("", shortName(plan), () => {
      model.selected = i;
      drawMap();
      renderSolutions();
      renderSchedule();
    });
    pick.title = "Pokaż plan: " + fullName(plan);
    press(pick, i === model.selected);
    box.append(pick);
  });
}
function renderSchedule() {
  const box = byId("schedulePane");
  box.replaceChildren();
  const plan = current();
  if (!plan) {
    box.append(
      el(
        "p",
        "empty",
        "Po wyznaczeniu tras zobaczysz tu czas startu, powrotu i kolejność dostaw dla każdej misji.",
      ),
    );
    return;
  }
  const wrap = el("div", "timeline");
  box.append(wrap);
  // Skala pozostaje stała przy przełączaniu między NN i GA.
  const endTime = Math.max(...model.solutions.map((p) => p.makespan_min));
  wrap.append(
    el("h3", null, fullName(plan) + " · harmonogram misji"),
    el(
      "p",
      "route-detail",
      "Oś czasu od 0 do " + fmt(endTime) + " min. " +
        (model.solutions.length > 1 ? "Skala jest taka sama dla NN i GA. " : "") +
        "Kreskowanie oznacza przerwę techniczną.",
    ),
  );
  const span = endTime || 1;
  for (const s of plan.schedules) {
    const idx = model.scenario.drones.findIndex((d) => d.id === s.drone_id);
    const shade = color(Math.max(idx, 0));
    const row = el("div", "time-row");
    const head = el("div", "time-head");
    head.append(swatch(shade), s.drone_id);
    const track = el("div", "time-track");
    row.append(head, track);
    const segment = (start, end, pause) => {
      const bar = el("span", pause ? "segment pause" : "segment");
      bar.style.left = (100 * start) / span + "%";
      bar.style.width = (100 * (end - start)) / span + "%";
      bar.style.setProperty("--color", shade);
      track.append(bar);
    };
    s.trips.forEach((trip, i) => {
      if (i) segment(s.trips[i - 1].completion_time_min, trip.start_time_min, true);
      segment(trip.start_time_min, trip.completion_time_min, false);
      row.append(
        el(
          "p",
          "route-detail",
          "M" +
            trip.trip_index +
            " · " +
            fmt(trip.start_time_min) +
            "–" +
            fmt(trip.completion_time_min) +
            " min · Magazyn → " +
            trip.delivery_ids.join(" → ") +
            " → Magazyn",
        ),
      );
    });
    if (!s.trips.length) row.append(el("p", "route-detail", "Brak przydzielonych misji."));
    wrap.append(row);
  }
}
function renderResults() {
  const box = byId("results");
  box.replaceChildren();
  const tag = byId("resultTag");
  tag.classList.remove("bad");
  tag.textContent = "Brak planu";
  if (!model.solutions.length) {
    box.append(
      el(
        "div",
        "empty",
        "Wybierz „Wyznacz trasy”, aby zobaczyć dystans, czas zakończenia i koszt obliczeń.",
      ),
    );
    return;
  }
  const good = model.solutions.every((p) => p.feasible);
  tag.textContent = good
    ? model.solutions.length > 1 ? "Kompletne plany" : "Kompletny plan"
    : "Plan niewykonalny";
  tag.classList.toggle("bad", !good);
  const byTime = byId("objective").value === "makespan";
  const wrap = el("div", "tablewrap"),
    table = el("table", "metrics"),
    head = el("tr");
  const titles = [
    "Algorytm",
    "Czas zakończenia",
    "Dystans",
    "Pusty powrót",
    "Misje",
    "Obliczenia",
    "Bez przydziału",
  ];
  titles.forEach((t) => {
    const th = el("th", null, t);
    th.scope = "col";
    head.append(th);
  });
  table.createTHead().append(head);
  const tbody = table.createTBody();
  wrap.append(table);
  box.append(wrap);
  model.solutions.forEach((p) => {
    const tr = el("tr");
    const vs = [
      fullName(p),
      fmt(p.makespan_min) + " min",
      fmt(p.total_distance_km) + " km",
      fmt(p.empty_distance_km) + " km",
      p.trip_count,
      (p.runtime_s < 0.001 ? "< 0,001" : formatSeconds.format(p.runtime_s)) + " s",
      p.unassigned_delivery_ids.length,
    ];
    vs.forEach((v, i) =>
      tr.append(el("td", i === 0 ? "method" : i === (byTime ? 1 : 2) ? "focus" : null, v)),
    );
    tbody.append(tr);
  });
  const issues = new Map();
  for (const plan of model.solutions) {
    for (const [id, reason] of Object.entries(plan.unassigned_reasons)) {
      const key = id + " — " + reason;
      if (!issues.has(key)) issues.set(key, []);
      issues.get(key).push(shortName(plan));
    }
  }
  for (const [message, methods] of issues) {
    box.append(el("p", "unsent", methods.join(" i ") + " · " + message));
  }
  if (model.solutions.length === 2 && good) {
    const nn = model.solutions.find(isNN),
      ga = model.solutions.find((p) => !isNN(p));
    if (nn && ga) {
      const key = byTime ? "makespan_min" : "total_distance_km";
      const diff = nn[key] - ga[key];
      const lead = diff > 0 ? "GA" : "NN";
      const verb = byTime ? "skraca czas do ostatniego powrotu o " : "skraca łączną trasę o ";
      const message =
        Math.abs(diff) < 1e-8
          ? "Oba plany dają tę samą wartość wybranego celu."
          : lead + " " + verb + (Math.abs(diff) < 0.01 ? "mniej niż 0,01" : fmt(Math.abs(diff))) +
            (byTime ? " min." : " km.");
      box.append(el("p", "insight", "W tym scenariuszu: " + message));
    }
  }
}
byId("map").addEventListener("click", (event) => {
  if (!model.adding || !mapWorld) return;
  const map = byId("map");
  const matrix = map.getScreenCTM();
  if (!matrix) return;
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
  if (point.x >= 0 && point.x <= 760 && point.y >= 0 && point.y <= 360)
    editItem("deliveries", null, mapWorld(point.x, point.y));
});
byId("run").addEventListener("click", run);
byId("scenario").addEventListener("change", (e) => loadScenario(e.target.value));
for (const id of ["algorithm", "objective"])
  byId(id).addEventListener("change", () =>
    invalidate("Zmieniono ustawienia. Wyznacz trasy ponownie."),
  );
byId("seed").addEventListener("input", () => {
  if (model.solutions.length || model.computing)
    invalidate("Zmieniono ziarno GA. Wyznacz trasy ponownie.");
});
byId("editForm").addEventListener("submit", submitEdit);
for (const id of ["close", "cancel"])
  byId(id).addEventListener("click", () => byId("editor").close());
byId("remove").addEventListener("click", removeItem);
byId("addOnMap").addEventListener("click", () => {
  model.adding = !model.adding;
  controls();
});
byId("addItem").addEventListener("click", () => editItem(model.list, null));
for (const [id, key] of [
  ["fleetTab", "drones"],
  ["deliveriesTab", "deliveries"],
])
  byId(id).addEventListener("click", () => {
    model.list = key;
    renderItems();
    controls();
  });
for (const [id, key] of [
  ["mapTab", "map"],
  ["scheduleTab", "schedule"],
])
  byId(id).addEventListener("click", () => {
    model.view = key;
    controls();
  });
byId("save").addEventListener("click", () => {
  if (!model.scenario) return;
  const blob = new Blob([JSON.stringify(model.scenario, null, 2)], { type: "application/json" });
  const a = el("a");
  const url = URL.createObjectURL(blob);
  a.href = url;
  a.download = model.scenario.name + ".json";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
});
byId("openFile").addEventListener("click", () => byId("upload").click());
byId("upload").addEventListener("change", async (event) => {
  const file = event.target.files?.[0];
  if (!file) return;
  event.target.value = "";
  model.loading = true;
  controls();
  try {
    if (file.size > 126 * 1024) throw new Error("Plik scenariusza może mieć do 126 KiB.");
    let scenario;
    try {
      scenario = JSON.parse((await file.text()).replace(/^\uFEFF/, ""));
    } catch {
      throw new Error("Nie można odczytać JSON. Sprawdź składnię pliku.");
    }
    const data = await request("/api/validate-scenario", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scenario }),
    });
    if (model.modified && !confirm("Wczytać plik i odrzucić lokalne zmiany?")) return;
    const menu = byId("scenario");
    menu.querySelector("option[data-file]")?.remove();
    const opt = el("option", null, "Plik · " + data.scenario.name);
    opt.value = "local-file";
    opt.dataset.file = "1";
    menu.append(opt);
    menu.value = opt.value;
    model.scenario = data.scenario;
    model.selectedId = opt.value;
    model.adding = false;
    model.modified = false;
    invalidate("Wczytano scenariusz z pliku. Wyznacz trasy dla tych danych.");
  } catch (error) {
    notice(error.message, true);
  } finally {
    model.loading = false;
    controls();
  }
});
async function init() {
  controls();
  try {
    const data = await request("/api/scenarios");
    for (const s of data.scenarios) {
      const opt = el("option", null, labels[s.id] || s.name);
      opt.value = s.id;
      byId("scenario").append(opt);
    }
    byId("scenario").value = data.default_id;
    await loadScenario(data.default_id);
  } catch (error) {
    notice(error.message, true);
  }
}
init();
