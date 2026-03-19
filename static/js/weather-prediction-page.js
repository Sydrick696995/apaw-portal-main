(function () {
	"use strict";

	const REFRESH_INTERVAL_MS = 60000;
	const MAX_HISTORY_POINTS = 30;
	let refreshTimer = null;
	let isRecordingEnabled = true;
	const predictionHistory = {
		hourly: new Map(),
		daily: new Map(),
		weekly: new Map(),
	};
	const predictionCharts = {
		hourly: null,
		daily: null,
		weekly: null,
	};

	function formatGeneratedTimestamp(isoString) {
		if (!isoString) return "--";
		const parsed = new Date(isoString);
		if (Number.isNaN(parsed.getTime())) return "--";

		const options = {
			year: "numeric",
			month: "long",
			day: "2-digit",
			hour: "2-digit",
			minute: "2-digit",
			hour12: true,
		};
		return parsed.toLocaleString(undefined, options);
	}

	function setText(node, value) {
		if (!node) return;
		node.textContent = value;
	}

	function getStationColor(stationId) {
		const key = String(stationId || "").toLowerCase();
		const stationColors = window.APP_CONFIG?.colors?.station_colors || {};
		const fallback = {
			st1: "#0d6efd",
			st2: "#198754",
			st3: "#fd7e14",
			st4: "#dc3545",
			st5: "#6f42c1",
		};
		return stationColors[key] || fallback[key] || "#334155";
	}

	function pushHistoryPoint(horizonKey, station, timestamp, temperature) {
		if (!predictionHistory[horizonKey]) return;
		if (temperature == null || Number.isNaN(Number(temperature))) return;

		if (!predictionHistory[horizonKey].has(station.id)) {
			predictionHistory[horizonKey].set(station.id, {
				id: station.id,
				name: station.name,
				color: getStationColor(station.id),
				points: [],
			});
		}

		const series = predictionHistory[horizonKey].get(station.id);
		series.name = station.name;
		series.color = getStationColor(station.id);
		series.points.push({ x: timestamp, y: Number(temperature) });

		if (series.points.length > MAX_HISTORY_POINTS) {
			series.points = series.points.slice(series.points.length - MAX_HISTORY_POINTS);
		}
	}

	function renderPredictionChart(horizonKey, title, containerId) {
		if (!window.CanvasJS) {
			return;
		}

		const container = document.getElementById(containerId);
		if (!container) {
			return;
		}

		const seriesData = Array.from(predictionHistory[horizonKey].values())
			.filter((series) => Array.isArray(series.points) && series.points.length > 0)
			.map((series) => ({
				type: "line",
				name: series.name,
				showInLegend: true,
				lineThickness: 2,
				markerSize: 5,
				color: series.color,
				xValueType: "dateTime",
				xValueFormatString: "HH:mm",
				yValueFormatString: "#0.0 \u00b0C",
				dataPoints: series.points,
			}));

		if (!predictionCharts[horizonKey]) {
			predictionCharts[horizonKey] = new window.CanvasJS.Chart(containerId, {
				animationEnabled: true,
				theme: "light2",
				title: {
					text: title,
					fontSize: 16,
					fontFamily: "Poppins, sans-serif",
				},
				axisX: {
					valueFormatString: "HH:mm",
					labelFontColor: "#64748b",
					gridColor: "#e2e8f0",
				},
				axisY: {
					title: "Predicted Temperature",
					suffix: " \u00b0C",
					labelFontColor: "#64748b",
					gridColor: "#e2e8f0",
					includeZero: false,
				},
				legend: {
					verticalAlign: "top",
					horizontalAlign: "center",
					fontSize: 12,
				},
				toolTip: {
					shared: true,
				},
				data: seriesData,
			});
		} else {
			predictionCharts[horizonKey].options.data = seriesData;
		}

		predictionCharts[horizonKey].render();
	}

	function renderAllPredictionCharts() {
		renderPredictionChart("hourly", "Hourly Prediction Record", "prediction-chart-hourly");
		renderPredictionChart("daily", "Daily Prediction Record", "prediction-chart-daily");
		renderPredictionChart("weekly", "Weekly Prediction Record", "prediction-chart-weekly");
	}

	function clearPredictionHistory() {
		predictionHistory.hourly.clear();
		predictionHistory.daily.clear();
		predictionHistory.weekly.clear();
		renderAllPredictionCharts();
	}

	function updateRecordingToggleLabel() {
		const toggleButton = document.querySelector("[data-prediction-toggle-recording]");
		if (!toggleButton) return;
		toggleButton.textContent = isRecordingEnabled ? "Pause Recording" : "Resume Recording";
	}

	function bindChartControls() {
		const toggleButton = document.querySelector("[data-prediction-toggle-recording]");
		if (toggleButton) {
			toggleButton.addEventListener("click", () => {
				isRecordingEnabled = !isRecordingEnabled;
				updateRecordingToggleLabel();
			});
		}

		const clearButton = document.querySelector("[data-prediction-clear-history]");
		if (clearButton) {
			clearButton.addEventListener("click", () => {
				clearPredictionHistory();
			});
		}

		const exportButtons = document.querySelectorAll("[data-prediction-export]");
		exportButtons.forEach((button) => {
			button.addEventListener("click", () => {
				const horizon = button.getAttribute("data-prediction-export");
				exportPredictionHistoryCsv(horizon);
			});
		});
	}

	function csvEscape(value) {
		const text = String(value ?? "");
		if (text.includes('"') || text.includes(",") || text.includes("\n")) {
			return `"${text.replace(/"/g, '""')}"`;
		}
		return text;
	}

	function getHistoryRows(horizonKey) {
		const rows = [];
		const seriesMap = predictionHistory[horizonKey];
		if (!seriesMap) {
			return rows;
		}

		seriesMap.forEach((series) => {
			series.points.forEach((point) => {
				rows.push({
					timestamp: new Date(point.x).toISOString(),
					station_id: series.id,
					station_name: series.name,
					predicted_temperature_c: Number(point.y).toFixed(1),
					color: series.color,
				});
			});
		});

		rows.sort((a, b) => new Date(a.timestamp) - new Date(b.timestamp));
		return rows;
	}

	function exportPredictionHistoryCsv(horizonKey) {
		if (!["hourly", "daily", "weekly"].includes(horizonKey)) {
			return;
		}

		const rows = getHistoryRows(horizonKey);
		if (!rows.length) {
			console.warn(`[WEATHER-PREDICTION] No ${horizonKey} history available for export.`);
			return;
		}

		const headers = [
			"timestamp",
			"station_id",
			"station_name",
			"predicted_temperature_c",
			"color",
		];

		const csvLines = [headers.join(",")];
		rows.forEach((row) => {
			csvLines.push(headers.map((header) => csvEscape(row[header])).join(","));
		});

		const csvContent = csvLines.join("\n");
		const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
		const url = URL.createObjectURL(blob);
		const link = document.createElement("a");
		const stamp = new Date().toISOString().replace(/[:.]/g, "-");
		link.href = url;
		link.download = `weather_prediction_${horizonKey}_history_${stamp}.csv`;
		document.body.appendChild(link);
		link.click();
		document.body.removeChild(link);
		URL.revokeObjectURL(url);
	}

	function recordPredictionSnapshot(overview) {
		if (!isRecordingEnabled) {
			return;
		}

		const timestamp = new Date(overview?.generated_at || Date.now());
		const stations = overview?.stations || [];

		stations.forEach((station) => {
			const predictions = station.predictions || {};
			pushHistoryPoint("hourly", station, timestamp, predictions.hourly?.temperature);
			pushHistoryPoint("daily", station, timestamp, predictions.daily?.temperature);
			pushHistoryPoint("weekly", station, timestamp, predictions.weekly?.temperature);
		});

		renderAllPredictionCharts();
	}

	function updateStationCard(stationNode, stationData) {
		if (!stationNode || !stationData || !stationData.predictions) return;

		setText(stationNode.querySelector("[data-station-name]"), stationData.name || "--");

		const cards = stationNode.querySelectorAll("[data-forecast-card]");
		cards.forEach((cardNode) => {
			const horizonKey = cardNode.getAttribute("data-horizon-key");
			const forecast = stationData.predictions[horizonKey];
			if (!forecast) return;

			setText(cardNode.querySelector("[data-forecast-title]"), forecast.title || "--");
			setText(cardNode.querySelector("[data-forecast-horizon]"), forecast.horizon || "--");
			setText(cardNode.querySelector("[data-forecast-outlook]"), forecast.outlook || "--");
			setText(
				cardNode.querySelector("[data-forecast-confidence]"),
				typeof forecast.confidence === "number" ? `${forecast.confidence}% confidence` : "--"
			);
			setText(cardNode.querySelector("[data-forecast-source]"), forecast.source || "--");

			const temperatureWrap = cardNode.querySelector("[data-forecast-temperature-wrap]");
			if (temperatureWrap) {
				if (forecast.temperature == null || Number.isNaN(Number(forecast.temperature))) {
					temperatureWrap.textContent = "Temp: --";
				} else {
					temperatureWrap.innerHTML =
						`Temp: <span data-temp-c="${Number(forecast.temperature)}" data-temp-decimals="1">` +
						`${Number(forecast.temperature).toFixed(1)}</span><span data-temp-unit>&deg;C</span>`;
				}
			}

			setText(
				cardNode.querySelector("[data-forecast-humidity]"),
				forecast.humidity == null || Number.isNaN(Number(forecast.humidity))
					? "Humidity: --"
					: `Humidity: ${Number(forecast.humidity).toFixed(1)}%`
			);
			setText(
				cardNode.querySelector("[data-forecast-rainfall]"),
				forecast.rainfall == null || Number.isNaN(Number(forecast.rainfall))
					? "Rain: --"
					: `Rain: ${Number(forecast.rainfall).toFixed(2)} mm/hr`
			);
		});
	}

	function applyPredictionOverview(overview) {
		if (!overview) return;

		setText(document.querySelector("[data-pred-model-name]"), overview.model?.name || "--");
		setText(document.querySelector("[data-pred-model-message]"), overview.model?.message || "--");
		setText(document.querySelector("[data-pred-model-status]"), overview.model?.status || "--");
		setText(
			document.querySelector("[data-pred-generated-at]"),
			formatGeneratedTimestamp(overview.generated_at)
		);

		const stationLookup = new Map((overview.stations || []).map((station) => [station.id, station]));
		const stationNodes = document.querySelectorAll("[data-station-id]");
		stationNodes.forEach((stationNode) => {
			const stationId = stationNode.getAttribute("data-station-id");
			updateStationCard(stationNode, stationLookup.get(stationId));
		});

		if (window.TemperatureUnit && typeof window.TemperatureUnit.applyToDocument === "function") {
			window.TemperatureUnit.applyToDocument(document);
		}

		recordPredictionSnapshot(overview);
	}

	async function fetchPredictions() {
		const cacheBust = Date.now();
		const response = await fetch(`/api/weather-predictions?refresh=true&ts=${cacheBust}`, {
			method: "GET",
			cache: "no-store",
			headers: {
				Accept: "application/json",
			},
		});

		if (!response.ok) {
			throw new Error(`Prediction request failed: ${response.status}`);
		}

		const payload = await response.json();
		if (!payload.success || !payload.prediction_overview) {
			throw new Error("Invalid prediction payload");
		}

		applyPredictionOverview(payload.prediction_overview);
	}

	async function refreshPredictions() {
		try {
			await fetchPredictions();
		} catch (error) {
			console.warn("[WEATHER-PREDICTION] Refresh failed:", error);
		}
	}

	function startAutoRefresh() {
		if (refreshTimer) {
			window.clearInterval(refreshTimer);
		}
		refreshTimer = window.setInterval(refreshPredictions, REFRESH_INTERVAL_MS);
	}

	function init() {
		bindChartControls();
		updateRecordingToggleLabel();
		refreshPredictions();
		startAutoRefresh();
	}

	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", init);
	} else {
		init();
	}
})();
