document.addEventListener("DOMContentLoaded", function () {
    // 1. Live Date & Time Clock
    const clockEl = document.getElementById("liveClock");
    function updateClock() {
        if (!clockEl) return;
        const now = new Date();
        clockEl.textContent = now.toLocaleString(undefined, {
            weekday: "short",
            month: "short",
            day: "numeric",
            hour: "2-digit",
            minute: "2-digit",
            second: "2-digit",
        });
    }
    updateClock();
    setInterval(updateClock, 1000);

    // 2. Dark / Light Mode Toggle
    const themeToggle = document.getElementById("themeToggle");
    const themeIcon = document.getElementById("themeIcon");
    const savedTheme = localStorage.getItem("ims_theme") || "light";
    applyTheme(savedTheme);

    if (themeToggle) {
        themeToggle.addEventListener("click", () => {
            const current = document.documentElement.getAttribute("data-theme") || "light";
            const next = current === "dark" ? "light" : "dark";
            applyTheme(next);
            localStorage.setItem("ims_theme", next);
        });
    }

    function applyTheme(theme) {
        document.documentElement.setAttribute("data-theme", theme);
        if (themeIcon) {
            themeIcon.className = theme === "dark" ? "fa-solid fa-sun" : "fa-solid fa-moon";
        }
    }

    // 3. Mobile Sidebar Toggle
    const sidebarToggle = document.getElementById("sidebarToggle");
    const sidebar = document.getElementById("sidebar");
    if (sidebarToggle && sidebar) {
        sidebarToggle.addEventListener("click", () => {
            sidebar.classList.toggle("show");
        });
    }

    // 4. Auto-dismiss alerts after 5s
    setTimeout(() => {
        document.querySelectorAll(".auto-dismiss").forEach((el) => {
            const alert = bootstrap.Alert.getOrCreateInstance(el);
            alert.close();
        });
    }, 5000);
});

// Reusable Delete Confirmation
function confirmDelete(formId, itemName) {
    if (confirm(`Are you sure you want to delete "${itemName}"? This action cannot be undone.`)) {
        document.getElementById(formId).submit();
    }
}

// Reusable Client-Side Table Pagination & Sorting
function initSmartTable(tableId, rowsPerPage = 10) {
    const table = document.getElementById(tableId);
    if (!table) return;
    const tbody = table.querySelector("tbody");
    const rows = Array.from(tbody.querySelectorAll("tr"));
    if (rows.length <= rowsPerPage) return;

    const paginationId = tableId + "_pagination";
    let container = document.getElementById(paginationId);
    if (!container) {
        container = document.createElement("div");
        container.id = paginationId;
        container.className = "d-flex justify-content-between align-items-center p-3 border-top";
        table.parentElement.after(container);
    }

    let currentPage = 1;
    const totalPages = Math.ceil(rows.length / rowsPerPage);

    function renderPage(page) {
        currentPage = page;
        const start = (page - 1) * rowsPerPage;
        const end = start + rowsPerPage;
        rows.forEach((r, idx) => {
            r.style.display = idx >= start && idx < end ? "" : "none";
        });

        let html = `<small class="text-muted">Showing ${start + 1}-${Math.min(end, rows.length)} of ${rows.length} entries</small>`;
        html += `<nav><ul class="pagination pagination-sm mb-0">`;
        for (let i = 1; i <= totalPages; i++) {
            html += `<li class="page-item ${i === currentPage ? "active" : ""}">
                        <button class="page-link" type="button" onclick="window.__tablePages['${tableId}'](${i})">${i}</button>
                     </li>`;
        }
        html += `</ul></nav>`;
        container.innerHTML = html;
    }

    window.__tablePages = window.__tablePages || {};
    window.__tablePages[tableId] = renderPage;
    renderPage(1);
}
