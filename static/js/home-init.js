/**
 * APAW Home Dashboard Initialization
 * Coordinates with PageLoader to ensure preloader waits for all data
 */

const HomeInit = (function () {
	"use strict";

	const CONFIG = window.APP_CONFIG || {};
	const CHART_CONFIG = CONFIG.chart_config || {};
	const REFRESH_CONFIG = CHART_CONFIG.refresh || {};

	const AUTO_REFRESH_INTERVAL = REFRESH_CONFIG.dataInterval || 120000;
	const INITIAL_REFRESH_DELAY = REFRESH_CONFIG.initialDelay || 10000;

	const WATER_STATIONS = (function () {
		const sites = CONFIG.sites || [];
		const stationsWithWater = sites
			.filter((s) => s.has_water_level === true)
			.map((s) => s.id);

		if (stationsWithWater.length > 0) return stationsWithWater;
		return ["St1", "St2", "St3", "St5"];
	})();

	let refreshCount = 0;
	let precipChart = null;
	let temperatureHourlyChart = null;
	let humidityHourlyChart = null;
	let waterCharts = {};
	let trendsChart = null;
	let waterLevelTrendsChart = null;
	let temperatureTrendsChart = null;
	let humidityTrendsChart = null;
	let activeTrendsTab = "rainfall";

	async function loadStationConfig() {
		try {
			let response = await fetch("/api/config/stations");
			let data = await response.json();

			if (data.success && data.stations) {
				const stationConfig = {};
				data.stations.forEach((station) => {
					stationConfig[station.id] = {
						name: station.name,
						color: station.color || "#409ac7",
					};
				});

				// Store chart config globally for all charts to use
				if (data.chart_config) {
					window.CHART_CONFIG = data.chart_config;
				}
				if (data.styling) {
					window.CHART_STYLING = data.styling;
				}
				if (data.colors) {
					window.CHART_COLORS = data.colors;
				}

				return stationConfig;
			}

			response = await fetch("/api/config/complete");
			data = await response.json();

			if (data.success && data.sites) {
				const stationConfig = {};
				data.sites.forEach((site) => {
					stationConfig[site.id] = {
						name: site.name,
						color: site.color || "#409ac7",
					};
				});

				if (data.chart_config) {
					window.CHART_CONFIG = data.chart_config;
				}

				return stationConfig;
			}

			throw new Error("No valid configuration found");
		} catch (error) {
			console.warn("[HOME] Config API unavailable, using template config");

			// Use fallback chart config from template
			window.CHART_CONFIG = CONFIG.chart_config || {};
			window.CHART_STYLING = window.CHART_CONFIG.styling || {};

			if (CONFIG.sites?.length > 0) {
				const stationConfig = {};
				CONFIG.sites.forEach((site) => {
					stationConfig[site.id] = {
						name: site.name,
						color: site.color || CONFIG.station_colors?.[site.id] || "#409ac7",
					};
				});
				return stationConfig;
			}

			const colors = CONFIG.station_colors || {};
			return {
				St1: { name: "Binudegahan Station", color: colors.St1 || "#409ac7" },
				St2: { name: "Mang-it Station", color: colors.St2 || "#8a60ec" },
				St3: { name: "Laganac Station", color: colors.St3 || "#ec4899" },
				St4: { name: "MDRRMO Station", color: colors.St4 || "#FABC2B" },
				St5: { name: "Luluasan Station", color: colors.St5 || "#26E4EE" },
			};
		}
	}

	async function refreshWeatherData() {
		try {
			refreshCount++;
			const response = await fetch("/api/weather-data?latest_only=true", {
				headers: { "Cache-Control": "no-cache" },
			});

			if (!response.ok) {
				if (response.status >= 500) return;
				throw new Error(`HTTP ${response.status}`);
			}

			const data = await response.json();
			const newWeatherData = data.data || data;

			if (Array.isArray(newWeatherData) && newWeatherData.length > 0) {
				window.weatherData = newWeatherData;
				window.INITIAL_WEATHER_DATA = newWeatherData;

				if (window.StationMap?.isInitialized) {
					await window.StationMap.refresh();
				}
			}
		} catch (error) {
			// Silent fail - cached data remains valid
		}
	}

	function syncAllWaterCharts(newDate) {
		// Update consolidated picker
		const pickerAll = document.getElementById("waterPickerAll");
		if (pickerAll) pickerAll.value = newDate;

		// Update all charts
		WATER_STATIONS.forEach((stationId) => {
			if (waterCharts[stationId]) {
				waterCharts[stationId].loadSpecificDate(newDate);
			}
		});
	}

	function navigateWaterChart(stationId, days) {
		const picker = document.getElementById("waterPickerAll");
		if (!picker?.value) return;

		const date = new Date(picker.value);
		date.setDate(date.getDate() + days);
		const newDate = date.toISOString().split("T")[0];
		syncAllWaterCharts(newDate);
	}

	function navigatePrecipChart(days, precipPicker) {
		if (!precipPicker?.value) return;

		const date = new Date(precipPicker.value);
		date.setDate(date.getDate() + days);
		const newDate = date.toISOString().split("T")[0];

		precipPicker.value = newDate;
		if (precipChart) precipChart.loadSpecificDate(newDate);
	}

	function navigateMetricChart(days, picker, chartInstance) {
		if (!picker?.value || !chartInstance) return;

		const date = new Date(picker.value);
		date.setDate(date.getDate() + days);
		const newDate = date.toISOString().split("T")[0];

		picker.value = newDate;
		chartInstance.loadSpecificDate(newDate);
	}

	async function initializeCharts(stationConfig) {
		const today = new Date().toISOString().split("T")[0];
		const precipPicker = document.getElementById("datePicker");
		const temperaturePicker = document.getElementById("homeTemperatureDatePicker");
		const humidityPicker = document.getElementById("homeHumidityDatePicker");
		const waterPickerAll = document.getElementById("waterPickerAll");

		if (precipPicker) precipPicker.value = today;
		if (temperaturePicker) temperaturePicker.value = today;
		if (humidityPicker) humidityPicker.value = today;
		if (waterPickerAll) waterPickerAll.value = today;

		const csvExporter = new (
			window.CSVExporter ||
			class {
				exportPrecipitationData() {
					console.warn("CSV exporter not loaded");
				}
				exportWaterLevelData() {
					console.warn("CSV exporter not loaded");
				}
			}
		)();

		if (document.getElementById("precipitationChart")) {
			precipChart = new PrecipitationChart({
				chartId: "precipitationChart",
				apiEndpoint: "/api/precipitation-data",
				autoLoad: true,
				stationConfig,
				onDataLoaded: (data) => {
					if (precipPicker && data.date) precipPicker.value = data.date;
				},
			});
			await precipChart.init();
		}

		if (document.getElementById("homeTemperatureChart") && window.WeatherMetricChart) {
			temperatureHourlyChart = new WeatherMetricChart({
				chartId: "homeTemperatureChart",
				apiEndpoint: "/api/temperature-data",
				dateRangeEndpoint: "/api/temperature-date-range",
				metricType: "temperature",
				yAxisTitle: "Temperature",
				maximum: 50,
				showControls: true,
				autoLoad: true,
				stationConfig,
				loadingId: "homeTemperatureChartLoading",
				errorId: "homeTemperatureChartError",
				datePickerId: "homeTemperatureDatePicker",
				prevButtonId: "homeBtnTempPrevDay",
				nextButtonId: "homeBtnTempNextDay",
				onDataLoaded: (data) => {
					if (temperaturePicker && data.date) {
						temperaturePicker.value = data.date;
					}
				},
			});
			await temperatureHourlyChart.init();
		}

		if (document.getElementById("homeHumidityChart") && window.WeatherMetricChart) {
			humidityHourlyChart = new WeatherMetricChart({
				chartId: "homeHumidityChart",
				apiEndpoint: "/api/humidity-data",
				dateRangeEndpoint: "/api/humidity-date-range",
				metricType: "humidity",
				yAxisTitle: "Humidity (%)",
				minimum: 0,
				showControls: true,
				autoLoad: true,
				stationConfig,
				loadingId: "homeHumidityChartLoading",
				errorId: "homeHumidityChartError",
				datePickerId: "homeHumidityDatePicker",
				prevButtonId: "homeBtnHumidityPrevDay",
				nextButtonId: "homeBtnHumidityNextDay",
				onDataLoaded: (data) => {
					if (humidityPicker && data.date) {
						humidityPicker.value = data.date;
					}
				},
			});
			await humidityHourlyChart.init();
		}

		const thresholds =
			window.WATER_LEVEL_THRESHOLDS || CONFIG.water_level_thresholds || {};
		const defaultThresholds = CONFIG.thresholds?.water_level || {
			advisory: 180,
			alert: 250,
			warning: 400,
			critical: 600,
		};

		for (const stationId of WATER_STATIONS) {
			const chartId = `waterChart-${stationId}`;

			if (!document.getElementById(chartId)) continue;

			const stationThresholds = thresholds[stationId] || defaultThresholds;

			waterCharts[stationId] = new WaterLevelChart({
				chartId: chartId,
				apiEndpoint: "/api/water-level-data",
				autoLoad: true,
				stationConfig,
				filterStations: [stationId],
				thresholds: stationThresholds,
				onDataLoaded: (data) => {
					if (waterPickerAll && data.date) waterPickerAll.value = data.date;
				},
				onThresholdBreach: (alert) => {
					console.warn(`[FLOOD ALERT - ${stationId}]`, alert);
				},
			});

			await waterCharts[stationId].init();
		}

		// Initialize Rainfall Trends Chart
		if (document.getElementById("rainfallTrendsChart") && window.TrendsChart) {
			trendsChart = new TrendsChart({
				dataType: "rainfall",
				chartId: "rainfallTrendsChart",
				apiEndpoint: "/api/rainfall-trends",
				periodsEndpoint: "/api/rainfall-trends/periods",
				stationConfig,
			});
			await trendsChart.init();
			await trendsChart._loadAvailablePeriods();
			await trendsChart.loadData();
		}

		// Initialize Water Level Trends Chart
		if (
			document.getElementById("waterLevelTrendsChart") &&
			window.TrendsChart
		) {
			// Filter stationConfig to only include water level stations
			const waterStationConfig = {};
			WATER_STATIONS.forEach((stationId) => {
				if (stationConfig[stationId]) {
					waterStationConfig[stationId] = stationConfig[stationId];
				}
			});

			waterLevelTrendsChart = new TrendsChart({
				dataType: "waterlevel",
				chartId: "waterLevelTrendsChart",
				apiEndpoint: "/api/water-level-trends",
				periodsEndpoint: "/api/water-level-trends/periods",
				stationConfig: waterStationConfig,
			});
			await waterLevelTrendsChart.init();
			// Don't load data yet - will load on tab click
		}

		// Initialize Temperature Trends Chart
		if (
			document.getElementById("temperatureTrendsChart") &&
			window.TrendsChart
		) {
			temperatureTrendsChart = new TrendsChart({
				dataType: "temperature",
				chartId: "temperatureTrendsChart",
				apiEndpoint: "/api/temperature-trends",
				periodsEndpoint: "/api/temperature-trends/periods",
				stationConfig,
			});
			await temperatureTrendsChart.init();
		}

		// Initialize Humidity Trends Chart
		if (
			document.getElementById("humidityTrendsChart") &&
			window.TrendsChart
		) {
			humidityTrendsChart = new TrendsChart({
				dataType: "humidity",
				chartId: "humidityTrendsChart",
				apiEndpoint: "/api/humidity-trends",
				periodsEndpoint: "/api/humidity-trends/periods",
				stationConfig,
			});
			await humidityTrendsChart.init();
		}

		bindPrecipNavigation(precipPicker);
		bindHourlyMetricNavigation(temperaturePicker, humidityPicker);
		bindWaterNavigation();
		bindDatePickerEvents(precipPicker, temperaturePicker, humidityPicker);
		bindExportEvents(csvExporter, precipPicker);
		bindRetryEvents();
		bindTrendsEvents();
	}

	function bindTrendsEvents() {
		const getActiveTrendsChart = () => {
			if (activeTrendsTab === "rainfall") return trendsChart;
			if (activeTrendsTab === "waterlevel") return waterLevelTrendsChart;
			if (activeTrendsTab === "temperature") return temperatureTrendsChart;
			if (activeTrendsTab === "humidity") return humidityTrendsChart;
			return null;
		};

		const getSelectedFilters = () => {
			const periodSelect = document.getElementById("trendsPeriodSelect");
			const monthSelect = document.getElementById("trendsMonthSelect");

			let period = null;
			let year = null;
			let month = null;

			if (periodSelect) {
				const val = periodSelect.value;
				if (val === "last12") {
					period = "last12";
				} else {
					year = parseInt(val, 10);
				}
			}

			if (monthSelect && monthSelect.value) {
				month = parseInt(monthSelect.value, 10);
			}

			return { period, year, month };
		};

		// Tab switching
		const tabs = document.querySelectorAll(".trends-tab");
		const trendPanels = {
			rainfall: document.getElementById("rainfallTrendsChart"),
			waterlevel: document.getElementById("waterLevelTrendsChart"),
			temperature: document.getElementById("temperatureTrendsChart"),
			humidity: document.getElementById("humidityTrendsChart"),
		};

		tabs.forEach((tab) => {
			tab.addEventListener("click", () => {
				const targetTab = tab.dataset.tab;
				if (targetTab === activeTrendsTab) return;

				// Update tab states
				tabs.forEach((t) => {
					t.classList.remove("trends-tab--active");
					t.setAttribute("aria-selected", "false");
				});
				tab.classList.add("trends-tab--active");
				tab.setAttribute("aria-selected", "true");

				// Switch panels using class toggle
				Object.values(trendPanels).forEach((panel) => {
					if (panel) panel.classList.add("hidden");
				});
				if (trendPanels[targetTab]) {
					trendPanels[targetTab].classList.remove("hidden");
				}

				activeTrendsTab = targetTab;
				const activeChart = getActiveTrendsChart();
				const { period, year, month } = getSelectedFilters();

				requestAnimationFrame(() => {
					if (!activeChart) return;
					if (activeChart.chartData) {
						activeChart._renderChart(activeChart.chartData);
					} else {
						activeChart.loadData(period, year, month);
					}
				});
			});
		});

		// Period select change - update the ACTIVE chart
		const periodSelect = document.getElementById("trendsPeriodSelect");
		const monthSelect = document.getElementById("trendsMonthSelect");

		periodSelect?.addEventListener("change", () => {
			const val = periodSelect.value;
			const isLast12 = val === "last12";
			let period = null;
			let year = null;

			if (isLast12) {
				period = "last12";
			} else {
				year = parseInt(val, 10);
			}

			// Update month dropdown based on selection type
			const referenceChart =
				trendsChart ||
				waterLevelTrendsChart ||
				temperatureTrendsChart ||
				humidityTrendsChart;
			if (referenceChart) {
				referenceChart._populateMonthSelect(
					isLast12 ? "last12" : year,
					isLast12,
				);
			}

			// Reset month selection
			if (monthSelect) {
				monthSelect.value = "";
			}

			// Reset pagination and load data for active chart
			const activeChart = getActiveTrendsChart();
			if (activeChart) {
				activeChart.currentHalf = 0;
				activeChart.currentMonth = null;
				activeChart.loadData(period, year, null);
			}
		});

		monthSelect?.addEventListener("change", () => {
			const val = monthSelect.value;
			const periodVal = periodSelect?.value;
			const isLast12 = periodVal === "last12";

			let month = null;
			let year = null;
			let period = null;

			if (val) {
				if (isLast12 && val.includes("-")) {
					// Format: "2026-1" for Last 12 months
					const parts = val.split("-");
					year = parseInt(parts[0], 10);
					month = parseInt(parts[1], 10);
				} else {
					// Simple month number for year view
					month = parseInt(val, 10);
					year = parseInt(periodVal, 10);
				}
			} else {
				// "All months" selected
				if (isLast12) {
					period = "last12";
				} else {
					year = parseInt(periodVal, 10);
				}
			}

			const activeChart = getActiveTrendsChart();
			if (activeChart) {
				activeChart.currentHalf = 0;
				activeChart.loadData(period, year, month);
			}
		});

		// Retry button
		document
			.querySelector('[data-action="retry-trends"]')
			?.addEventListener("click", () => {
				const activeChart = getActiveTrendsChart();
				if (activeChart) activeChart.retry();
			});

		// Nav buttons for mobile pagination
		document.getElementById("trendsPrevBtn")?.addEventListener("click", () => {
			const activeChart = getActiveTrendsChart();
			if (activeChart) activeChart._navigateHalf(-1);
		});

		document.getElementById("trendsNextBtn")?.addEventListener("click", () => {
			const activeChart = getActiveTrendsChart();
			if (activeChart) activeChart._navigateHalf(1);
		});
	}

	function bindPrecipNavigation(precipPicker) {
		document.getElementById("btn-prev-day")?.addEventListener("click", () => {
			navigatePrecipChart(-1, precipPicker);
		});
		document.getElementById("btn-next-day")?.addEventListener("click", () => {
			navigatePrecipChart(1, precipPicker);
		});
	}

	function bindHourlyMetricNavigation(temperaturePicker, humidityPicker) {
		document
			.getElementById("homeBtnTempPrevDay")
			?.addEventListener("click", () => {
				navigateMetricChart(-1, temperaturePicker, temperatureHourlyChart);
			});
		document
			.getElementById("homeBtnTempNextDay")
			?.addEventListener("click", () => {
				navigateMetricChart(1, temperaturePicker, temperatureHourlyChart);
			});

		document
			.getElementById("homeBtnHumidityPrevDay")
			?.addEventListener("click", () => {
				navigateMetricChart(-1, humidityPicker, humidityHourlyChart);
			});
		document
			.getElementById("homeBtnHumidityNextDay")
			?.addEventListener("click", () => {
				navigateMetricChart(1, humidityPicker, humidityHourlyChart);
			});
	}

	function bindWaterNavigation() {
		// Per-card nav arrows (mobile only)
		WATER_STATIONS.forEach((stationId) => {
			document
				.getElementById(`waterPrev-${stationId}`)
				?.addEventListener("click", () => {
					navigateWaterChart(stationId, -1);
				});
			document
				.getElementById(`waterNext-${stationId}`)
				?.addEventListener("click", () => {
					navigateWaterChart(stationId, 1);
				});
		});
	}

	function bindDatePickerEvents(precipPicker, temperaturePicker, humidityPicker) {
		precipPicker?.addEventListener("change", (e) => {
			if (e.target.value && precipChart) {
				precipChart.loadSpecificDate(e.target.value);
			}
		});

		temperaturePicker?.addEventListener("change", (e) => {
			if (e.target.value && temperatureHourlyChart) {
				temperatureHourlyChart.loadSpecificDate(e.target.value);
			}
		});

		humidityPicker?.addEventListener("change", (e) => {
			if (e.target.value && humidityHourlyChart) {
				humidityHourlyChart.loadSpecificDate(e.target.value);
			}
		});

		// Consolidated water picker
		const waterPickerAll = document.getElementById("waterPickerAll");
		waterPickerAll?.addEventListener("change", (e) => {
			if (e.target.value) syncAllWaterCharts(e.target.value);
		});
	}

	function bindExportEvents(csvExporter, precipPicker) {
		document.getElementById("btn-export-csv")?.addEventListener("click", () => {
			if (precipChart?.chartData) {
				csvExporter.exportPrecipitationData(
					precipChart.chartData,
					precipPicker?.value,
				);
			} else {
				alert("No precipitation data available to export");
			}
		});

		// Consolidated water level export
		document.getElementById("exportWaterAll")?.addEventListener("click", () => {
			const pickerAll = document.getElementById("waterPickerAll");
			for (const stationId of WATER_STATIONS) {
				const chart = waterCharts[stationId];
				if (chart?.chartData) {
					csvExporter.exportWaterLevelData(chart.chartData, pickerAll?.value);
					return;
				}
			}
			alert("No water level data available to export");
		});

		document
			.getElementById("homeBtnExportTemperatureCsv")
			?.addEventListener("click", () => {
				const picker = document.getElementById("homeTemperatureDatePicker");
				if (temperatureHourlyChart?.chartData) {
					csvExporter.exportTemperatureData(
						temperatureHourlyChart.chartData,
						picker?.value,
					);
				} else {
					alert("No temperature data available to export");
				}
			});

		document
			.getElementById("homeBtnExportHumidityCsv")
			?.addEventListener("click", () => {
				const picker = document.getElementById("homeHumidityDatePicker");
				if (humidityHourlyChart?.chartData) {
					csvExporter.exportHumidityData(
						humidityHourlyChart.chartData,
						picker?.value,
					);
				} else {
					alert("No humidity data available to export");
				}
			});
	}

	function bindRetryEvents() {
		document
			.querySelector("#chart-error .chart-error__btn")
			?.addEventListener("click", () => {
				if (precipChart) precipChart.retry();
			});

		WATER_STATIONS.forEach((stationId) => {
			const errorEl = document.getElementById(`waterError-${stationId}`);
			errorEl
				?.querySelector(".chart-error__btn")
				?.addEventListener("click", () => {
					if (waterCharts[stationId]) waterCharts[stationId].retry();
				});
		});

		document
			.querySelector("#homeTemperatureChartError .chart-error__btn")
			?.addEventListener("click", () => {
				if (temperatureHourlyChart) temperatureHourlyChart.retry();
			});

		document
			.querySelector("#homeHumidityChartError .chart-error__btn")
			?.addEventListener("click", () => {
				if (humidityHourlyChart) humidityHourlyChart.retry();
			});
	}

	function initTooltips() {
		document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach((el) => {
			new bootstrap.Tooltip(el, {
				trigger: "hover focus",
				animation: true,
				delay: { show: 200, hide: 100 },
			});
		});
	}

	function startAutoRefresh() {
		setTimeout(() => {
			refreshWeatherData();
			setInterval(refreshWeatherData, AUTO_REFRESH_INTERVAL);
		}, INITIAL_REFRESH_DELAY);
	}

	async function init() {
		try {
			const stationConfig = await loadStationConfig();
			window._stationConfig = stationConfig;

			await initializeCharts(stationConfig);
			initTooltips();
			startAutoRefresh();

			if (window.location.hostname === "localhost") {
				window.debugCharts = {
					precipitation: precipChart,
					temperatureHourly: temperatureHourlyChart,
					humidityHourly: humidityHourlyChart,
					waterLevel: waterCharts,
					rainfallTrends: trendsChart,
					waterLevelTrends: waterLevelTrendsChart,
					temperatureTrends: temperatureTrendsChart,
					humidityTrends: humidityTrendsChart,
					stationConfig,
					waterStations: WATER_STATIONS,
					refreshInterval: AUTO_REFRESH_INTERVAL,
				};
			}
		} catch (error) {
			console.error("[HOME] Initialization failed:", error);
		}
	}

	return {
		init,
		loadStationConfig,
		refreshWeatherData,
		getWaterStations: () => WATER_STATIONS,
	};
})();

window.configLoader = {
	load: HomeInit.loadStationConfig,
	getStationConfigObject: async () => {
		if (!window._stationConfig) {
			window._stationConfig = await HomeInit.loadStationConfig();
		}
		return window._stationConfig;
	},
};

document.addEventListener("DOMContentLoaded", HomeInit.init);
