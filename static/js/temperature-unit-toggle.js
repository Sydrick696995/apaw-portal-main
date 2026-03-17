/*
 * Temperature Unit Toggle (C/F) with localStorage persistence.
 * Exposes window.TemperatureUnit for other modules.
 */
(function () {
	"use strict";

	const STORAGE_KEY = "apaw.temperature.unit";
	const UNIT_C = "C";
	const UNIT_F = "F";
	const DEFAULT_UNIT = UNIT_C;

	let currentUnit = DEFAULT_UNIT;

	function normalizeUnit(unit) {
		return unit === UNIT_F ? UNIT_F : UNIT_C;
	}

	function getSavedUnit() {
		try {
			const saved = window.localStorage.getItem(STORAGE_KEY);
			return saved ? normalizeUnit(saved) : DEFAULT_UNIT;
		} catch (error) {
			return DEFAULT_UNIT;
		}
	}

	function persistUnit(unit) {
		try {
			window.localStorage.setItem(STORAGE_KEY, unit);
		} catch (error) {
			// Ignore storage errors (private mode, blocked storage, etc.)
		}
	}

	function celsiusToFahrenheit(valueC) {
		return valueC * 9 / 5 + 32;
	}

	function convertFromCelsius(valueC, targetUnit) {
		if (valueC == null || Number.isNaN(Number(valueC))) return null;
		const numeric = Number(valueC);
		return targetUnit === UNIT_F ? celsiusToFahrenheit(numeric) : numeric;
	}

	function formatValue(valueC, decimals = 2, unit = currentUnit) {
		const converted = convertFromCelsius(valueC, unit);
		if (converted == null) return "--";
		return converted.toFixed(decimals);
	}

	function formatWithUnit(valueC, decimals = 2, unit = currentUnit) {
		return {
			value: formatValue(valueC, decimals, unit),
			unit: unit === UNIT_F ? "\u00b0F" : "\u00b0C",
		};
	}

	function updateToggleButtons() {
		const toggles = document.querySelectorAll("[data-temp-toggle]");
		toggles.forEach((btn) => {
			const btnUnit = normalizeUnit(btn.getAttribute("data-temp-toggle"));
			const isActive = btnUnit === currentUnit;
			btn.classList.toggle("active", isActive);
			btn.setAttribute("aria-pressed", isActive ? "true" : "false");
		});
	}

	function applyToDocument(root = document) {
		const temperatureNodes = root.querySelectorAll("[data-temp-c]");
		temperatureNodes.forEach((node) => {
			const valueAttr = node.getAttribute("data-temp-c");
			const valueC = Number(valueAttr);
			const decimals = Number(node.getAttribute("data-temp-decimals") || 2);
			const formatted = formatWithUnit(valueC, decimals);
			node.textContent = formatted.value;
		});

		const unitNodes = root.querySelectorAll("[data-temp-unit]");
		unitNodes.forEach((node) => {
			node.innerHTML = currentUnit === UNIT_F ? "&deg;F" : "&deg;C";
		});
	}

	function setUnit(unit) {
		const normalized = normalizeUnit(unit);
		if (normalized === currentUnit) return;

		currentUnit = normalized;
		persistUnit(currentUnit);
		updateToggleButtons();
		applyToDocument(document);

		window.dispatchEvent(
			new CustomEvent("temperature-unit:changed", {
				detail: { unit: currentUnit },
			})
		);
	}

	function bindToggleHandlers() {
		const toggles = document.querySelectorAll("[data-temp-toggle]");
		toggles.forEach((btn) => {
			btn.addEventListener("click", () => {
				setUnit(btn.getAttribute("data-temp-toggle"));
			});
		});
	}

	function init() {
		currentUnit = getSavedUnit();
		bindToggleHandlers();
		updateToggleButtons();
		applyToDocument(document);
	}

	window.TemperatureUnit = {
		getUnit: () => currentUnit,
		setUnit,
		convertFromCelsius,
		formatValue,
		formatWithUnit,
		applyToDocument,
	};

	if (document.readyState === "loading") {
		document.addEventListener("DOMContentLoaded", init);
	} else {
		init();
	}
})();
