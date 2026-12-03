const chartRegistry = new Map();

export function renderChart(canvasId, config) {
  if (typeof window === "undefined" || typeof window.Chart === "undefined") {
    return null;
  }
  const canvas = document.getElementById(canvasId);
  if (!canvas) return null;

  if (chartRegistry.has(canvasId)) {
    chartRegistry.get(canvasId).destroy();
    chartRegistry.delete(canvasId);
  }

  const instance = new window.Chart(canvas.getContext("2d"), {
    ...config,
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: {
          labels: {
            font: { family: "Inter, system-ui, sans-serif", size: 12 },
            color: "#475569",
          },
        },
        ...(config.options?.plugins || {}),
      },
      ...(config.options || {}),
    },
  });

  chartRegistry.set(canvasId, instance);
  return instance;
}
