const jobsEl = document.getElementById("jobs");
const emptyEl = document.getElementById("empty");

function escapeHtml(value) {
    return String(value || "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
}

function canCancel(status) {
    return status === "queued" || status === "running" || status === "cancelling";
}

function render(jobs) {
    jobsEl.innerHTML = "";
    emptyEl.style.display = jobs.length ? "none" : "block";
    jobs.forEach((item) => {
        const card = document.createElement("div");
        card.className = "download-card";
        card.innerHTML = `
            <div><strong>URL:</strong> ${escapeHtml(item.url || "")}</div>
            <div><strong>Mode:</strong> ${item.playlists ? "Playlist" : "Single video"}</div>
            <div><strong>Started:</strong> ${escapeHtml(item.started_at || "")}</div>
            <div class="status">Status: ${escapeHtml(item.status)}</div>
            <div>${escapeHtml(item.message || "")}</div>
            <progress value="${item.progress || 0}" max="100"></progress>
            <div><strong>Progress:</strong> ${item.progress || 0}%</div>
            ${canCancel(item.status) ? `<button type="button" class="secondary cancelJob" data-job="${escapeHtml(item.id)}">Cancel download</button>` : ""}
        `;
        jobsEl.appendChild(card);
    });
    jobsEl.querySelectorAll(".cancelJob").forEach((button) => {
        button.addEventListener("click", async () => {
            button.disabled = true;
            await fetch(`/jobs/${encodeURIComponent(button.getAttribute("data-job"))}/cancel`, { method: "POST" });
            refresh();
        });
    });
}

async function refresh() {
    const response = await fetch("/jobs?recent=1");
    const data = await response.json();
    render(data.jobs || []);
}

refresh();
setInterval(refresh, 1000);
