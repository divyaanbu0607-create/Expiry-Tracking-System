document.addEventListener("DOMContentLoaded", () => {
  document.querySelectorAll(".flash-close").forEach((button) => {
    button.addEventListener("click", () => button.closest(".flash")?.remove());
  });

  const menuToggle = document.getElementById("menuToggle");
  const sidebar = document.getElementById("sidebar");
  menuToggle?.addEventListener("click", () => sidebar?.classList.toggle("sidebar-open"));
  document.addEventListener("click", (event) => {
    if (sidebar?.classList.contains("sidebar-open") &&
        !sidebar.contains(event.target) &&
        event.target !== menuToggle) {
      sidebar.classList.remove("sidebar-open");
    }
  });

  document.querySelectorAll("form[data-confirm]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      if (!window.confirm(form.dataset.confirm)) event.preventDefault();
    });
  });

  if (!window.Chart) return;
  Chart.defaults.font.family = "'DM Sans', sans-serif";
  Chart.defaults.color = "#7b849b";

  const dashboardData = document.getElementById("dashboard-data");
  if (dashboardData) {
    const data = JSON.parse(dashboardData.textContent);
    const statusCanvas = document.getElementById("statusChart");
    if (statusCanvas) {
      new Chart(statusCanvas, {
        type: "doughnut",
        data: {
          labels: data.labels,
          datasets: [{
            data: data.values,
            backgroundColor: ["#26b99a", "#f0a343", "#e36b77"],
            borderWidth: 0,
            hoverOffset: 5,
          }],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          cutout: "76%",
          plugins: { legend: { display: false } },
        },
      });
    }
    const monthCanvas = document.getElementById("monthChart");
    if (monthCanvas) renderBarChart(monthCanvas, data.months, data.monthly, "#7568d9");
  }

  const reportDataNode = document.getElementById("report-data");
  if (reportDataNode) {
    const data = JSON.parse(reportDataNode.textContent);
    const categories = document.getElementById("categoryChart");
    const months = document.getElementById("reportMonthChart");
    if (categories) renderBarChart(categories, data.categories, data.categoryValues, "#26b99a");
    if (months) renderBarChart(months, data.months, data.monthly, "#7568d9");
  }
});

function renderBarChart(canvas, labels, values, color) {
  new Chart(canvas, {
    type: "bar",
    data: {
      labels,
      datasets: [{
        data: values,
        backgroundColor: color,
        borderRadius: 6,
        maxBarThickness: 36,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { grid: { display: false }, border: { display: false } },
        y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#edf0f6" }, border: { display: false } },
      },
    },
  });
}
