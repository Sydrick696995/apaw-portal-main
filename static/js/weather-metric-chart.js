class WeatherMetricChart {
	constructor(config) {
		this.chartId = config.chartId;
		this.apiEndpoint = config.apiEndpoint;
		this.dateRangeEndpoint = config.dateRangeEndpoint;
		this.metricType = config.metricType || "temperature";
		this.yAxisTitle = config.yAxisTitle || "Value";
		this.minimum = config.minimum;
		this.maximum = config.maximum;
		this.decimals = config.decimals ?? 1;
		this.showControls = config.showControls !== false;
		this.autoLoad = config.autoLoad !== false;
		this.filterStations = config.filterStations || null;
		this.onDataLoaded = config.onDataLoaded || null;
		this.stationConfig = config.stationConfig || {};

		this.elementIds = {
			loading: config.loadingId,
			error: config.errorId,
			datePicker: config.datePickerId,
			prevButton: config.prevButtonId,
			nextButton: config.nextButtonId,
			errorMessage: config.errorMessageId,
		};

		this.chart = null;
		this.chartData = null;
		this.dateRange = null;
		this.elements = {};
		this.dataCache = new Map();
		this.currentPage = 0;
		this.totalPages = 2;
		this.hoursPerPage = 12;
		this._resizeTimer = null;
		this._retryTimeout = null;
		this._loadDebounceTimer = null;
		this._resizeHandler = null;
		this._unitHandler = null;
	}

	_getChartConfig() {
		return window.APP_CONFIG?.chart_config || {};
	}

	_getResponsiveDimensions() {
		const width = window.innerWidth;
		const chartConfig = this._getChartConfig();
		const bp = chartConfig.breakpoints || {
			mobile_sm: 480,
			mobile: 768,
			tablet: 1024,
		};
		const responsive = chartConfig.responsive || {};
		const defaults = {
			mobile_sm: { height: 230, fontSize: 10, lineThickness: 2, markerSize: 4 },
			mobile: { height: 280, fontSize: 11, lineThickness: 2.5, markerSize: 5 },
			tablet: { height: 320, fontSize: 12, lineThickness: 3, markerSize: 6 },
			desktop: { height: 340, fontSize: 12, lineThickness: 3, markerSize: 6 },
		};

		if (width < bp.mobile_sm) {
			return { ...defaults.mobile_sm, ...responsive.mobile_sm };
		}
		if (width < bp.mobile) {
			return { ...defaults.mobile, ...responsive.mobile };
		}
		if (width < bp.tablet) {
			return { ...defaults.tablet, ...responsive.tablet };
		}
		return { ...defaults.desktop, ...responsive.desktop };
	}

	_isMobile() {
		const breakpoints = this._getChartConfig().breakpoints || { mobile: 768 };
		return window.innerWidth < breakpoints.mobile;
	}

	_getDisplayUnit() {
		if (this.metricType === "temperature") {
			return window.TemperatureUnit?.getUnit?.() === "F" ? "\u00b0F" : "\u00b0C";
		}
		return "%";
	}

	_formatValue(value) {
		if (value === null || value === undefined) {
			return "--";
		}

		if (this.metricType === "temperature" && window.TemperatureUnit?.formatValue) {
			return window.TemperatureUnit.formatValue(value, this.decimals);
		}

		return Number(value).toFixed(this.decimals);
	}

	_formatValueWithUnit(value) {
		if (value === null || value === undefined) {
			return `-- ${this._getDisplayUnit()}`;
		}
		return `${this._formatValue(value)} ${this._getDisplayUnit()}`;
	}

	_getPlotValue(value) {
		if (value === null || value === undefined) {
			return value;
		}
		if (this.metricType === "temperature" && window.TemperatureUnit?.convertFromCelsius) {
			return window.TemperatureUnit.convertFromCelsius(
				value,
				window.TemperatureUnit.getUnit(),
			);
		}
		return value;
	}

	_getAxisBound(value) {
		if (typeof value !== "number") {
			return undefined;
		}

		if (this.metricType === "temperature" && window.TemperatureUnit?.convertFromCelsius) {
			return window.TemperatureUnit.convertFromCelsius(
				value,
				window.TemperatureUnit.getUnit(),
			);
		}

		return value;
	}

	async init() {
		this._cacheElements();

		if (!this.elements.chartContainer) {
			console.error(`[${this.chartId}] Chart container not found`);
			return;
		}

		if (window.getComputedStyle(this.elements.chartContainer).position === "static") {
			this.elements.chartContainer.style.position = "relative";
		}

		this._setupResizeHandler();
		this._setupUnitHandler();

		if (this.showControls) {
			await this._loadDateRange();
		}

		if (this.autoLoad) {
			this.loadLatestData();
		}
	}

	_cacheElements() {
		this.elements = {
			chartContainer: document.getElementById(this.chartId),
			loading: document.getElementById(this.elementIds.loading),
			error: document.getElementById(this.elementIds.error),
			errorMessage: this.elementIds.errorMessage
				? document.getElementById(this.elementIds.errorMessage)
				: document.querySelector(`#${this.elementIds.error} .chart-error__message`),
			datePicker: document.getElementById(this.elementIds.datePicker),
			prevButton: document.getElementById(this.elementIds.prevButton),
			nextButton: document.getElementById(this.elementIds.nextButton),
		};
	}

	_setupResizeHandler() {
		const debounceMs = this._getChartConfig().animation?.resizeDebounce || 230;
		this._resizeHandler = () => {
			if (this._resizeTimer) clearTimeout(this._resizeTimer);
			this._resizeTimer = setTimeout(() => {
				if (this.chart && this.chartData) {
					this._renderChart(this.chartData);
				}
			}, debounceMs);
		};
		window.addEventListener("resize", this._resizeHandler);
	}

	_setupUnitHandler() {
		if (this.metricType !== "temperature") {
			return;
		}
		this._unitHandler = () => {
			if (this.chartData) {
				this._renderChart(this.chartData);
			}
		};
		window.addEventListener("temperature-unit:changed", this._unitHandler);
	}

	async _loadDateRange() {
		try {
			const response = await fetch(this.dateRangeEndpoint);
			if (!response.ok) throw new Error(`HTTP ${response.status}`);

			const data = await response.json();
			if (!data.success) throw new Error(data.error || "Invalid date range");

			this.dateRange = {
				earliest: data.earliest_date,
				latest: data.latest_date,
			};

			if (this.elements.datePicker) {
				this.elements.datePicker.min = this.dateRange.earliest;
				this.elements.datePicker.max = this.dateRange.latest;
				this.elements.datePicker.value = this.dateRange.latest;
			}
		} catch (error) {
			console.warn(`[${this.chartId}] Date range error:`, error);
		}
	}

	loadLatestData() {
		return this._loadMetricData();
	}

	retry() {
		this._hideError();
		return this.loadLatestData();
	}

	loadSpecificDate(dateString) {
		this.currentPage = 0;
		if (this._loadDebounceTimer) clearTimeout(this._loadDebounceTimer);

		this._loadDebounceTimer = setTimeout(() => {
			this._loadMetricData(dateString);
		}, 300);

		return new Promise((resolve) => {
			const originalCallback = this.onDataLoaded;
			this.onDataLoaded = (data) => {
				if (originalCallback) originalCallback(data);
				resolve(data);
			};
		});
	}

	async _loadMetricData(dateString = null) {
		if (dateString && this.dataCache.has(dateString)) {
			const cachedData = this.dataCache.get(dateString);
			this.chartData = cachedData;
			this._renderChart(cachedData);
			if (typeof this.onDataLoaded === "function") {
				this.onDataLoaded(cachedData);
			}
			return cachedData;
		}

		return this._loadWithRetry(dateString, 1);
	}

	async _loadWithRetry(dateString, attempt) {
		const retry = this._getChartConfig().retry || { maxAttempts: 3, delays: [1000, 2000, 5000] };
		this._showLoading();

		try {
			const apiUrl = dateString ? `${this.apiEndpoint}?date=${dateString}` : this.apiEndpoint;
			const response = await fetch(apiUrl);
			if (!response.ok) throw new Error(`HTTP ${response.status}`);

			const data = await response.json();
			if (!data.success) throw new Error(data.error || "Invalid response format");

			this.chartData = data;
			if (data.date) {
				this.dataCache.set(data.date, data);
			}

			if (this.elements.datePicker && data.date) {
				this.elements.datePicker.value = data.date;
			}

			this._hideLoading();
			this._hideError();
			this._renderChart(data);

			if (typeof this.onDataLoaded === "function") {
				this.onDataLoaded(data);
			}

			return data;
		} catch (error) {
			if (attempt < retry.maxAttempts) {
				const delay = retry.delays[attempt - 1] || 1000;
				this._retryTimeout = setTimeout(() => {
					this._loadWithRetry(dateString, attempt + 1);
				}, delay);
				return null;
			}

			this._hideLoading();
			this._showError(`Error loading ${this.metricType} data.`);
			console.error(`[${this.chartId}] Load failed:`, error);
			return null;
		}
	}

	_renderChart(apiData) {
		const dataSeries = [];
		const isMobile = this._isMobile();

		for (const stationId in apiData.stations) {
			if (this.filterStations && !this.filterStations.includes(stationId)) {
				continue;
			}

			const stationData = apiData.stations[stationId];
			const config = this.stationConfig[stationId] || { name: stationData.name || stationId, color: "#409ac7" };
			const displayName = isMobile ? config.name.replace(" Station", "") : config.name;

			dataSeries.push({
				type: "spline",
				name: displayName,
				showInLegend: !(this.filterStations && this.filterStations.length === 1),
				visible: true,
				color: config.color,
				stationId,
				dataPoints: (stationData.data || []).map((point) => ({
					label: point.label,
					y: this._getPlotValue(point.y),
					rawY: point.y,
					actualLabel: point.label,
					day: point.day,
					stationName: config.name,
					count: point.count || 0,
					timestamp: point.timestamp,
				})),
			});
		}

		if (this.chart) {
			this._updateChart(dataSeries);
		} else {
			this._createChart(dataSeries);
		}

		this._updateNavigationButtons();
	}

	_updateChart(dataSeries) {
		const dims = this._getResponsiveDimensions();
		const isMobile = this._isMobile();

		this.chart.options.height = dims.height;
		this.chart.options.axisX.labelFontSize = dims.fontSize;
		this.chart.options.axisY.labelFontSize = dims.fontSize;
		this.chart.options.axisX.titleFontSize = dims.fontSize + 2;
		this.chart.options.axisY.titleFontSize = dims.fontSize + 2;
		this.chart.options.axisY.suffix = ` ${this._getDisplayUnit()}`;
		if (typeof this.minimum === "number") {
			this.chart.options.axisY.minimum = this._getAxisBound(this.minimum);
		} else {
			delete this.chart.options.axisY.minimum;
		}

		if (typeof this.maximum === "number") {
			this.chart.options.axisY.maximum = this._getAxisBound(this.maximum);
		} else {
			delete this.chart.options.axisY.maximum;
		}

		if (this.chart.options.legend) {
			this.chart.options.legend.fontSize = isMobile ? dims.fontSize : dims.fontSize + 4;
			this.chart.options.legend.markerMargin = isMobile ? 4 : 8;
			this.chart.options.legend.itemSpacing = isMobile ? 8 : 15;
		}

		this.chart.options.data = dataSeries.map((series) => ({
			...series,
			lineThickness: dims.lineThickness,
			markerSize: dims.markerSize,
		}));

		this.chart.render();
	}

	_createChart(dataSeries) {
		const self = this;
		const dims = this._getResponsiveDimensions();

		this.chart = new CanvasJS.Chart(this.chartId, {
			animationEnabled: true,
			animationDuration: 400,
			theme: "light1",
			height: dims.height,
			backgroundColor: "transparent",
			title: { text: "", fontSize: 0, margin: 30 },
			axisX: {
				title: "Time of Day",
				titleFontSize: dims.fontSize + 2,
				labelFontSize: dims.fontSize,
				labelFontColor: "#64748b",
				lineColor: "#e2e8f0",
				tickColor: "#e2e8f0",
				interval: 2,
				margin: 0,
			},
			axisY: {
				title: this.yAxisTitle,
				titleFontSize: dims.fontSize,
				labelFontSize: dims.fontSize,
				labelFontColor: "#64748b",
				lineColor: "#e2e8f0",
				tickColor: "#e2e8f0",
				gridColor: "#f1f5f9",
				gridThickness: 1,
				suffix: ` ${this._getDisplayUnit()}`,
				...(typeof this.minimum === "number"
					? { minimum: this._getAxisBound(this.minimum) }
					: {}),
				...(typeof this.maximum === "number"
					? { maximum: this._getAxisBound(this.maximum) }
					: {}),
			},
			toolTip: {
				shared: true,
				contentFormatter: (e) => this._formatTooltip(e),
				borderThickness: 0,
				borderColor: "transparent",
				cornerRadius: 12,
				backgroundColor: "transparent",
				animationEnabled: false,
			},
			...(this.filterStations && this.filterStations.length === 1
				? {}
				: {
					legend: {
						cursor: "pointer",
						itemclick(e) {
							e.dataSeries.visible = typeof e.dataSeries.visible === "undefined" ? false : !e.dataSeries.visible;
							e.chart.render();
						},
						fontSize: self._isMobile() ? dims.fontSize - 1 : dims.fontSize + 4,
						fontWeight: 500,
						fontColor: "#475569",
						horizontalAlign: self._isMobile() ? "left" : "center",
						verticalAlign: "bottom",
						dockInsidePlotArea: false,
						markerType: "circle",
						markerMargin: self._isMobile() ? 4 : 8,
						itemSpacing: self._isMobile() ? 8 : 15,
					},
				}),
			data: dataSeries.map((series) => ({
				...series,
				lineThickness: dims.lineThickness,
				markerSize: dims.markerSize,
			})),
		});

		this.chart.render();
	}

	_formatTooltip(e) {
		if (!e.entries || e.entries.length === 0) return "";

		let html = `<div class="prec-tooltip" style="width: 280px;">`;
		const firstPoint = e.entries[0].dataPoint;
		html += `<div class="prec-tooltip__header">${firstPoint.day || "Today"} ${firstPoint.actualLabel || firstPoint.label}</div>`;
		html += `<div class="prec-tooltip__body">`;

		e.entries.forEach((entry) => {
			const color = entry.dataSeries.color;
			const name = entry.dataPoint.stationName || entry.dataSeries.name;
			const count = entry.dataPoint.count || 0;
			const rawValue = entry.dataPoint.rawY ?? entry.dataPoint.y;
			const displayValue = count === 0 ? "Offline" : this._formatValueWithUnit(rawValue);
			const valueColor = count === 0 ? "#94a3b8" : color;

			html += `
				<div class="prec-tooltip__station">
					<div class="prec-tooltip__station-left">
						<span class="prec-tooltip__dot" style="background: ${color};"></span>
						<span class="prec-tooltip__station-name">${name}:</span>
					</div>
					<span class="prec-tooltip__value" style="color: ${valueColor};">${displayValue}</span>
				</div>
			`;
		});

		html += `</div></div>`;
		return html;
	}

	async slidePrev() {
		if (this.currentPage > 0) {
			this.currentPage -= 1;
			this._renderChart(this.chartData);
			return;
		}

		if (!this.dateRange || !this.chartData) return;
		const currentDate = new Date(this.chartData.date);
		currentDate.setDate(currentDate.getDate() - 1);
		const prevDate = this._formatDate(currentDate);
		if (prevDate < this.dateRange.earliest) return;
		await this._loadMetricData(prevDate);
		this.currentPage = this.totalPages - 1;
		this._renderChart(this.chartData);
	}

	async slideNext() {
		if (this.currentPage < this.totalPages - 1) {
			this.currentPage += 1;
			this._renderChart(this.chartData);
			return;
		}

		if (!this.dateRange || !this.chartData) return;
		const currentDate = new Date(this.chartData.date);
		currentDate.setDate(currentDate.getDate() + 1);
		const nextDate = this._formatDate(currentDate);
		if (nextDate > this.dateRange.latest) return;
		await this._loadMetricData(nextDate);
		this.currentPage = 0;
		this._renderChart(this.chartData);
	}

	_updateNavigationButtons() {
		const prevBtn = this.elements.prevButton;
		const nextBtn = this.elements.nextButton;
		if (!prevBtn || !nextBtn || !this.chartData || !this.dateRange) return;

		if (this._isMobile()) {
			const atEarliestDate = this.chartData.date <= this.dateRange.earliest;
			const atLatestDate = this.chartData.date >= this.dateRange.latest;
			prevBtn.style.display = !(atEarliestDate && this.currentPage === 0) ? "flex" : "none";
			nextBtn.style.display = !(atLatestDate && this.currentPage === this.totalPages - 1) ? "flex" : "none";
			return;
		}

		prevBtn.disabled = this.chartData.date <= this.dateRange.earliest;
		nextBtn.disabled = this.chartData.date >= this.dateRange.latest;
	}

	_showLoading() {
		this.elements.loading?.classList.remove("hidden");
		this._hideError();
	}

	_hideLoading() {
		this.elements.loading?.classList.add("hidden");
	}

	_showError(message) {
		if (this.elements.errorMessage) {
			this.elements.errorMessage.textContent = message;
		}
		this.elements.error?.classList.add("show");
		if (this.elements.chartContainer) {
			this.elements.chartContainer.style.display = "none";
		}
	}

	_hideError() {
		this.elements.error?.classList.remove("show");
		if (this.elements.chartContainer) {
			this.elements.chartContainer.style.display = "block";
		}
	}

	_formatDate(date) {
		const year = date.getFullYear();
		const month = String(date.getMonth() + 1).padStart(2, "0");
		const day = String(date.getDate()).padStart(2, "0");
		return `${year}-${month}-${day}`;
	}

	destroy() {
		if (this._resizeTimer) clearTimeout(this._resizeTimer);
		if (this._retryTimeout) clearTimeout(this._retryTimeout);
		if (this._loadDebounceTimer) clearTimeout(this._loadDebounceTimer);
		if (this._resizeHandler) {
			window.removeEventListener("resize", this._resizeHandler);
		}
		if (this._unitHandler) {
			window.removeEventListener("temperature-unit:changed", this._unitHandler);
		}
		if (this.chart) this.chart.destroy();
	}

	getCurrentData() {
		return this.chartData;
	}
}

window.WeatherMetricChart = WeatherMetricChart;