"use strict";

// ISO3 code, name and flag of every country the backend supports.
const COUNTRIES = {
  IND: { name: "India", flag: "in" },
  USA: { name: "United States", flag: "us" },
  CHN: { name: "China", flag: "cn" },
  JPN: { name: "Japan", flag: "jp" },
  DEU: { name: "Germany", flag: "de" },
};
const INDICATORS = {
  gdp: "GDP",
  gdp_growth: "GDP growth",
  inflation: "Inflation",
  unemployment: "Unemployment",
  population: "Population",
  government_debt: "Government debt",
  current_account: "Current account",
};
const RAMP = ["#1d5a5c", "#227a77", "#2a9a92", "#45bcb0", "#86dccf"];
const FIRST_YEAR = 2000, LAST_YEAR = 2024;

const $ = (selector) => document.querySelector(selector);
let token = null;
try { token = sessionStorage.getItem("atlas-token"); } catch { /* storage blocked */ }

const state = { view: null, country: null, selected: new Set(), chart: null, request: 0 };

/* ---------- helpers ---------- */

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value !== false && value != null) node.setAttribute(key, value === true ? "" : value);
  }
  node.append(...children.filter((c) => c != null && c !== false));
  return node;
}

function format(indicator, value) {
  if (value == null) return "No data";
  if (indicator === "gdp" || indicator === "population") {
    const text = new Intl.NumberFormat("en-US", { notation: "compact", maximumFractionDigits: 2 }).format(value);
    return indicator === "gdp" ? "$" + text : text;
  }
  return value.toFixed(2) + "%";
}

async function api(path, { method = "GET", body } = {}) {
  const headers = {};
  if (token) headers.Authorization = "Bearer " + token;
  if (body) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(path, { method, headers, body: body && JSON.stringify(body) });
  } catch {
    throw new Error("Can't reach the server. Check that uvicorn is still running.");
  }

  if (response.status === 401 && !path.startsWith("/auth/log")) {
    signOut();
    throw new Error("Your session ended. Sign in again.");
  }
  if (response.status === 204) return null;

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join(". ") : data.detail;
    const error = new Error(detail || "The server returned an error (" + response.status + ").");
    error.status = response.status;
    throw error;
  }
  return data;
}

/* ---------- sign in ---------- */

function setToken(value) {
  token = value;
  try {
    if (value) sessionStorage.setItem("atlas-token", value);
    else sessionStorage.removeItem("atlas-token");
  } catch { /* stay signed in for this page only */ }
}

function signOut() {
  setToken(null);
  closePanel();
  state.selected.clear();
  $("#app").hidden = true;
  $("#auth").hidden = false;
}

$("#auth-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.target;
  const body = { email: form.email.value, password: form.password.value };
  const error = $("#auth-error");
  error.textContent = "";
  try {
    if (event.submitter && event.submitter.value === "register") {
      await api("/auth/register", { method: "POST", body });
    }
    setToken((await api("/auth/login", { method: "POST", body })).access_token);
    form.reset();
    await start();
  } catch (e) {
    error.textContent = e.message;
  }
});

$("#logout").addEventListener("click", async () => {
  try { await api("/auth/logout", { method: "POST" }); } catch { /* sign out locally anyway */ }
  signOut();
});

/* ---------- map ---------- */

const svg = d3.select("#map");
const layer = svg.append("g");
const projection = d3.geoNaturalEarth1();
const path = d3.geoPath(projection);
const zoom = d3.zoom().scaleExtent([1, 12]).on("zoom", (e) => layer.attr("transform", e.transform));
let features = null;
let values = {};

async function loadMap() {
  if (features) return;
  const world = await (await fetch("vendor/world.json")).json();
  features = topojson.feature(world, world.objects.countries).features;
  layer.append("path").datum({ type: "Sphere" }).attr("class", "sphere");
  layer.append("path").datum(d3.geoGraticule10()).attr("class", "graticule");
  layer.selectAll(".country").data(features).join("path")
    .attr("class", (d) => "country" + (COUNTRIES[d.properties.code] ? " supported" : ""))
    .attr("tabindex", (d) => (COUNTRIES[d.properties.code] ? 0 : null))
    .attr("role", (d) => (COUNTRIES[d.properties.code] ? "button" : null))
    .attr("aria-label", (d) => d.properties.name)
    .on("click", (_, d) => pick(d.properties.code))
    .on("keydown", (e, d) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(d.properties.code); }
    })
    .on("pointermove", showTooltip)
    .on("pointerleave", () => { $("#tooltip").hidden = true; });
  svg.call(zoom);
}

function drawMap() {
  const { width, height } = $("#map").getBoundingClientRect();
  if (!width || !height || !features) return;
  projection.fitExtent([[12, 12], [width - 12, height - 12]], { type: "Sphere" });
  zoom.extent([[0, 0], [width, height]]).translateExtent([[0, 0], [width, height]]);
  layer.selectAll("path").attr("d", path);
}

function showTooltip(event, d) {
  const code = d.properties.code, tip = $("#tooltip"), name = $("#indicator").value;
  const text = COUNTRIES[code]
    ? `${INDICATORS[name]} ${$("#year").value}: ${format(name, values[code])}`
    : "Not covered by ATLAS yet";
  tip.replaceChildren(el("strong", {}, d.properties.name), el("div", {}, text));
  tip.hidden = false;
  const box = $("main").getBoundingClientRect();
  tip.style.left = Math.min(event.clientX - box.left + 14, box.width - 230) + "px";
  tip.style.top = event.clientY - box.top + 14 + "px";
}

let mapRequest = 0;
async function colourMap() {
  const name = $("#indicator").value, year = $("#year").value, id = ++mapRequest;
  const legend = $("#legend");
  legend.replaceChildren("Loading…");
  values = {};
  let problem = null;
  try {
    const data = await api(`/analysis/indicator/${name}?year=${year}`);
    for (const row of data.results) values[row.country_code] = row.value;
  } catch (e) {
    if (e.status !== 404) problem = e.message;
  }
  if (id !== mapRequest) return;

  // With five countries, the shade is simply the rank.
  const ranked = Object.keys(values).sort((a, b) => values[b] - values[a]);
  const colour = (code) => {
    const rank = ranked.indexOf(code);
    return rank < 0 ? null : RAMP[RAMP.length - 1 - rank];
  };
  layer.selectAll(".supported").style("fill", (d) => colour(d.properties.code));

  if (problem) { legend.replaceChildren(el("span", { class: "error" }, problem)); return; }
  const missing = Object.keys(COUNTRIES).filter((code) => !(code in values));
  legend.replaceChildren(
    el("strong", {}, `${INDICATORS[name]}, ${year}`),
    ...[...ranked, ...missing].map((code) => el("div", {},
      el("span", { class: "swatch", style: "background:" + (colour(code) || "#4a6675") }),
      el("span", {}, COUNTRIES[code].name),
      el("span", {}, format(name, values[code])))),
  );
}

function markSelected() {
  layer.selectAll(".supported").classed("selected", (d) =>
    state.view === "country" ? d.properties.code === state.country
      : (state.view === "compare" || state.view === "simulate") && state.selected.has(d.properties.code));
}

function zoomTo(code) {
  const feature = features.find((f) => f.properties.code === code);
  const { width, height } = $("#map").getBoundingClientRect();
  // Centre on the largest landmass so that outlying islands don't skew the view.
  let shape = feature.geometry;
  if (shape.type === "MultiPolygon") {
    shape = d3.greatest(shape.coordinates.map((c) => ({ type: "Polygon", coordinates: c })), (p) => d3.geoArea(p));
  }
  const [[x0, y0], [x1, y1]] = path.bounds(shape);
  const k = Math.max(1, Math.min(6, 0.6 / Math.max((x1 - x0) / width, (y1 - y0) / height)));
  const centre = width > 700 ? (width - 460) / 2 : width / 2;
  svg.transition().duration(500).call(zoom.transform,
    d3.zoomIdentity.translate(centre, width > 700 ? height / 2 : height * 0.18).scale(k).translate(-(x0 + x1) / 2, -(y0 + y1) / 2));
}

/* ---------- panel ---------- */

function openPanel(view) {
  state.view = view;
  $("#panel").classList.add("open");
  document.querySelectorAll("nav [data-view]").forEach((b) => b.setAttribute("aria-pressed", b.dataset.view === view));
  markSelected();
}

function closePanel() {
  state.view = null;
  state.request++;
  $("#panel").classList.remove("open");
  document.querySelectorAll("nav [data-view]").forEach((b) => b.setAttribute("aria-pressed", "false"));
  markSelected();
}

// Returns a function that draws into the panel only if the user hasn't moved on.
function panel(...children) {
  const id = ++state.request;
  const body = $("#panel-body");
  if (state.chart) { state.chart.destroy(); state.chart = null; }
  body.replaceChildren(...children);
  $("#panel").scrollTop = 0;
  return () => id === state.request;
}

function pick(code) {
  if (!COUNTRIES[code]) return;
  if (state.view === "compare" || state.view === "simulate") {
    if (!state.selected.delete(code)) state.selected.add(code);
    markSelected();
    views[state.view]();
  } else {
    showCountry(code);
  }
}

function chips() {
  return el("div", { class: "chips" }, ...Object.entries(COUNTRIES).map(([code, c]) =>
    el("button", { type: "button", "aria-pressed": String(state.selected.has(code)), onclick: () => pick(code) }, c.name)));
}

function drawChart(canvas, config) {
  if (state.chart) state.chart.destroy();
  Chart.defaults.color = "#93abb5";
  Chart.defaults.borderColor = "#2c4454";
  Chart.defaults.font.family = "Plex, system-ui, sans-serif";
  state.chart = new Chart(canvas, config);
}

function chartOptions(indicator, horizontal) {
  const axis = { ticks: { callback: (v) => format(indicator, v) } };
  const category = {
    grid: { display: false },
    ticks: { maxRotation: 0, autoSkip: !horizontal },
  };
  return {
    maintainAspectRatio: false,
    animation: false,
    indexAxis: horizontal ? "y" : "x",
    interaction: { mode: "index", intersect: false, axis: horizontal ? "y" : "x" },
    scales: horizontal ? { x: axis, y: category } : { x: category, y: axis },
    plugins: {
      legend: { display: false },
      tooltip: { callbacks: { label: (c) => format(indicator, horizontal ? c.parsed.x : c.parsed.y) } },
    },
  };
}

async function showCountry(code) {
  state.country = code;
  openPanel("country");
  zoomTo(code);
  const heading = el("div", { class: "title" },
    el("img", { src: `vendor/flags/${COUNTRIES[code].flag}.svg`, alt: "" }),
    el("h2", {}, COUNTRIES[code].name));
  const current = panel(heading, el("p", { class: "muted" }, "Fetching the latest figures from the World Bank…"));

  let data;
  try {
    data = await api("/countries/" + code);
  } catch (e) {
    if (current()) panel(heading, el("p", { class: "error" }, e.message),
      el("button", { onclick: () => showCountry(code) }, "Try again"));
    return;
  }
  if (!current()) return;

  const rows = Object.entries(data.indicators).map(([name, item]) => el("tr", {},
    el("td", {}, INDICATORS[name]),
    el("td", {}, format(name, item.value)),
    el("td", { class: "muted" }, item.available ? String(item.year) : "–")));

  const select = el("select", { "aria-label": "Indicator to chart" },
    ...Object.entries(INDICATORS).map(([value, label]) => el("option", { value }, label)));
  select.value = $("#indicator").value;
  const canvas = el("canvas", { role: "img" });
  const note = el("p", { class: "muted" });

  const stillCurrent = panel(heading,
    el("table", {}, el("thead", {}, el("tr", {}, el("th", {}, "Indicator"), el("th", {}, "Latest"), el("th", {}, "Year"))),
      el("tbody", {}, ...rows)),
    el("h3", {}, `History, ${FIRST_YEAR} to ${LAST_YEAR}`), select,
    el("div", { class: "chart" }, canvas), note);

  let latest = 0;
  async function chartHistory() {
    const name = select.value, id = ++latest;
    note.textContent = "Loading…";
    try {
      const history = await api(`/economic-data/${code}/${name}/history?start_year=${FIRST_YEAR}&end_year=${LAST_YEAR}`);
      if (!stillCurrent() || id !== latest) return;
      const byYear = new Map(history.data.map((d) => [d.year, d.value]));
      const years = d3.range(FIRST_YEAR, LAST_YEAR + 1);
      canvas.setAttribute("aria-label", `${INDICATORS[name]} by year for ${data.country_name}`);
      drawChart(canvas, {
        type: "line",
        data: { labels: years, datasets: [{ data: years.map((y) => byYear.get(y) ?? null), borderColor: "#1f9e94", backgroundColor: "#1f9e94", borderWidth: 2, pointRadius: 2, pointHoverRadius: 5 }] },
        options: chartOptions(name, false),
      });
      note.textContent = history.missing_years.length === years.length ? "The World Bank has no data for these years."
        : history.missing_years.length ? "No data for: " + history.missing_years.join(", ") : "";
    } catch (e) {
      if (stillCurrent() && id === latest) note.textContent = e.message;
    }
  }
  select.addEventListener("change", chartHistory);
  chartHistory();
}

/* ---------- views ---------- */

const views = {
  async compare() {
    const year = $("#year").value, name = $("#indicator").value;
    const top = [
      el("h2", {}, "Compare countries"),
      el("p", { class: "muted" }, "Pick two or more, here or on the map. The indicator and year come from the top bar."),
      chips(),
    ];
    const codes = [...state.selected];
    if (codes.length < 2) { panel(...top); return; }
    const current = panel(...top, el("p", { class: "muted" }, "Loading…"));
    try {
      const data = await Promise.all(codes.map((c) => api(`/countries/${c}?year=${year}`)));
      if (!current()) return;
      const canvas = el("canvas", { role: "img", "aria-label": INDICATORS[name] + " by country" });
      panel(...top,
        el("h3", {}, `${INDICATORS[name]}, ${year}`),
        el("div", { class: "chart", style: `height:${codes.length * 40 + 40}px` }, canvas),
        el("h3", {}, `All indicators, ${year}`),
        el("div", { class: "scroll" }, el("table", {},
          el("thead", {}, el("tr", {}, el("th", {}, "Indicator"), ...data.map((d) => el("th", {}, d.country_name)))),
          el("tbody", {}, ...Object.entries(INDICATORS).map(([key, label]) => el("tr", {},
            el("td", {}, label), ...data.map((d) => el("td", {}, format(key, d.indicators[key].value)))))))));
      drawChart(canvas, {
        type: "bar",
        data: { labels: data.map((d) => d.country_name), datasets: [{ data: data.map((d) => d.indicators[name].value), backgroundColor: "#1f9e94", borderRadius: 4, maxBarThickness: 22 }] },
        options: chartOptions(name, true),
      });
    } catch (e) {
      if (current()) panel(...top, el("p", { class: "error" }, e.message));
    }
  },

  simulate() {
    const previous = $("#change");
    const input = el("input", { id: "change", type: "number", step: "any", min: "-99", required: true, value: previous ? previous.value : "10" });
    const output = el("div");
    const button = el("button", { class: "primary", disabled: !state.selected.size }, "Run and save");
    const form = el("form", {
      class: "row",
      onsubmit: async (event) => {
        event.preventDefault();
        button.disabled = true;
        output.replaceChildren(el("p", { class: "muted" }, "Running the model. This can take a little while."));
        try {
          const result = await api("/simulations", { method: "POST", body: { commodity: "crude_oil", percentage_change: Number(input.value), countries: [...state.selected] } });
          output.replaceChildren(el("p", { class: "muted" }, "Saved."), ...results(result));
        } catch (e) {
          output.replaceChildren(el("p", { class: "error" }, e.message));
        }
        button.disabled = false;
      },
    }, el("label", {}, "Crude oil price change (%) ", input), button);
    panel(el("h2", {}, "Oil price scenario"),
      el("p", { class: "muted" }, "Pick countries here or on the map."), chips(), form, output);
  },

  async saved() {
    const title = el("h2", {}, "Saved simulations");
    const current = panel(title, el("p", { class: "muted" }, "Loading…"));
    try {
      const { simulations } = await api("/simulations");
      if (!current()) return;
      if (!simulations.length) {
        panel(title, el("p", {}, "Nothing saved yet. Run a scenario under Simulate and it will appear here."));
        return;
      }
      panel(title, ...simulations.map((s) => el("div", { class: "saved" },
        el("button", { onclick: () => openSaved(s.id) },
          `Oil ${signed(s.percentage_change)}%: ${s.countries.join(", ")}`,
          el("small", {}, " " + new Date(s.created_at).toLocaleString())),
        el("button", {
          onclick: async () => {
            if (!confirm("Delete this simulation?")) return;
            try { await api("/simulations/" + s.id, { method: "DELETE" }); views.saved(); }
            catch (e) { alert(e.message); }
          },
        }, "Delete"))));
    } catch (e) {
      if (current()) panel(title, el("p", { class: "error" }, e.message));
    }
  },

  async model() {
    const top = [
      el("h2", {}, "Model accuracy"),
      el("p", {}, "The model is trained on years up to 2019 and tested on 2020 onwards. MAE and RMSE are typical errors in percentage points (smaller is better)."),
      el("p", { class: "muted" }, "A negative R² means the model did worse than simply guessing the test-period average. The test period is very short, so read these cautiously."),
    ];
    const current = panel(...top, el("p", { class: "muted" }, "Evaluating…"));
    try {
      const data = await api("/analysis/model-performance");
      if (!current()) return;
      const labels = { inflation_change: "Inflation", gdp_growth_change: "GDP growth", current_account_change: "Current account" };
      panel(...top, ...Object.entries(data).flatMap(([country, metrics]) => [
        el("h3", {}, country),
        el("table", {},
          el("thead", {}, el("tr", {}, ...["Change in", "MAE", "RMSE", "R²", "Train / test"].map((h) => el("th", {}, h)))),
          el("tbody", {}, ...Object.entries(metrics).map(([key, m]) => el("tr", {},
            el("td", {}, labels[key]), el("td", {}, m.mae.toFixed(2)), el("td", {}, m.rmse.toFixed(2)),
            el("td", {}, m.r_squared == null ? "–" : m.r_squared.toFixed(2)),
            el("td", {}, `${m.training_observations} / ${m.testing_observations}`))))),
      ]));
    } catch (e) {
      if (current()) panel(...top, el("p", { class: "error" }, e.message));
    }
  },
};

const signed = (value) => (value > 0 ? "+" : "") + value;

function results(simulation) {
  const largest = d3.max(Object.values(simulation.results).flatMap((r) => Object.values(r).map((v) => Math.abs(v.estimated_impact)))) || 1;
  return [
    el("p", {}, `Estimated effect of a ${signed(simulation.percentage_change)}% oil price change on each indicator's year-on-year movement, in percentage points. These are exploratory estimates from past correlations. They are not forecasts and do not show cause.`),
    ...Object.entries(simulation.results).flatMap(([country, indicators]) => [
      el("h3", {}, country),
      ...Object.entries(indicators).map(([name, v]) => el("div", { class: "impact" },
        el("span", {}, name),
        el("span", { class: "track" }, el("span", { class: "bar " + (v.estimated_impact < 0 ? "down" : "up"), style: `width:${(Math.abs(v.estimated_impact) / largest) * 50}%` })),
        el("span", {}, signed(Number(v.estimated_impact.toFixed(2))) + " pts"),
        el("small", {}, `${v.reliability} (R² ${v.r_squared.toFixed(2)}, ${v.observations} years)`))),
    ]),
  ];
}

async function openSaved(id) {
  const back = el("button", { onclick: () => views.saved() }, "Back to saved");
  const current = panel(back, el("p", { class: "muted" }, "Loading…"));
  try {
    const simulation = await api("/simulations/" + id);
    if (current()) panel(back, el("h2", {}, `Oil ${signed(simulation.percentage_change)}%`), ...results(simulation));
  } catch (e) {
    if (current()) panel(back, el("p", { class: "error" }, e.message));
  }
}

/* ---------- controls ---------- */

for (const [value, label] of Object.entries(INDICATORS)) $("#indicator").append(el("option", { value }, label));
for (let y = LAST_YEAR; y >= FIRST_YEAR; y--) $("#year").append(el("option", { value: y }, String(y)));
for (const c of Object.values(COUNTRIES)) $("#country-list").append(el("option", { value: c.name }));
$("#year").value = "2023";

for (const id of ["#indicator", "#year"]) {
  $(id).addEventListener("change", () => {
    colourMap();
    if (state.view === "compare") views.compare();
  });
}

$("#search").addEventListener("change", (event) => {
  const query = event.target.value.trim().toLowerCase();
  const match = Object.entries(COUNTRIES).find(([code, c]) => code.toLowerCase() === query || c.name.toLowerCase().startsWith(query));
  if (query && match) { event.target.value = ""; showCountry(match[0]); }
});

document.querySelectorAll("nav [data-view]").forEach((button) => button.addEventListener("click", () => {
  if (state.view === button.dataset.view) { closePanel(); return; }
  openPanel(button.dataset.view);
  views[button.dataset.view]();
}));

$("#close").addEventListener("click", closePanel);
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && state.view) closePanel(); });
document.querySelectorAll("[data-zoom]").forEach((button) => button.addEventListener("click", () => {
  const t = svg.transition().duration(250);
  if (button.dataset.zoom === "reset") t.call(zoom.transform, d3.zoomIdentity);
  else t.call(zoom.scaleBy, button.dataset.zoom === "in" ? 1.6 : 1 / 1.6);
}));
new ResizeObserver(drawMap).observe($("#map"));

async function start() {
  $("#auth").hidden = true;
  $("#app").hidden = false;
  await loadMap();
  drawMap();
  await colourMap();
}

if (token) start();
else signOut();
