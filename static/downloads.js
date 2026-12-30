const downloadSearchForm = document.getElementById("downloadSearchForm");
const filterInput = document.getElementById("downloadFilter");
const downloadSearchBtn = document.getElementById("downloadSearchBtn");
const downloadSearchStatus = document.getElementById("downloadSearchStatus");
const downloadCurrentBtn = document.getElementById("downloadCurrentBtn");
const libraryRoot = document.getElementById("libraryRoot");

const PAGE_SIZE = 24;
let libraryState = {
    mode: "browse",
    query: "",
    page: 1,
    pages: 1,
    songs: [],
    playlistPages: {},
};

function escapeHtml(value) {
    return String(value || "")
        .replaceAll("&", "&amp;")
        .replaceAll("<", "&lt;")
        .replaceAll(">", "&gt;")
        .replaceAll('"', "&quot;");
}

function visiblePlayButtons() {
    return [...document.querySelectorAll(".playLocal")];
}

function highlightPlayingRow(button) {
    document.querySelectorAll(".track-row.playing").forEach((row) => {
        row.classList.remove("playing");
    });
    const row = button && button.closest(".track-row");
    if (!row) {
        return;
    }
    row.classList.add("playing");
    row.scrollIntoView({ behavior: "smooth", block: "center", inline: "nearest" });
}

function playLocal(button) {
    const buttons = visiblePlayButtons();
    const index = buttons.indexOf(button);
    const src = button.getAttribute("data-src");
    const title = button.getAttribute("data-title") || "Downloaded song";
    highlightPlayingRow(button);
    return window.playTrack({
        title,
        src,
        index,
        source: "local",
        statusText: `Playing: ${title}`,
        onPlay: () => highlightPlayingRow(button),
    });
}

function songCard(song) {
    const filename = song.filename || "";
    const src = song.stream_url || `/file/${filename}`;
    const title = song.title || filename;
    return `
        <li class="track-row" data-filename="${escapeHtml(filename)}">
            <div class="track-title">
                ${escapeHtml(title)}
                ${song.downloaded_at ? `<div class="hint">${escapeHtml(song.downloaded_at)}</div>` : ""}
                ${song.folder ? `<div class="hint">${escapeHtml(song.folder)}</div>` : ""}
            </div>
            <div class="track-actions">
                <button type="button" class="playLocal" data-src="${escapeHtml(src)}" data-title="${escapeHtml(title)}">Play</button>
                <a class="button secondary" href="${escapeHtml(src)}?download=1">Download</a>
                <button type="button" class="deleteSong secondary" data-filename="${escapeHtml(filename)}" data-title="${escapeHtml(title)}">Delete</button>
            </div>
        </li>
    `;
}

function pagerHtml(page, pages, kind, extra = "") {
    if (pages <= 1) {
        return "";
    }
    return `
        <div class="pager" data-pager="${escapeHtml(kind)}" ${extra}>
            <button type="button" class="secondary pagerPrev" ${page <= 1 ? "disabled" : ""}>Previous</button>
            <span class="hint">Page ${page} of ${pages}</span>
            <button type="button" class="secondary pagerNext" ${page >= pages ? "disabled" : ""}>Next</button>
        </div>
    `;
}

function bindSongActions(root = document) {
    root.querySelectorAll(".playLocal").forEach((button) => {
        button.addEventListener("click", () => playLocal(button));
    });
    root.querySelectorAll(".deleteSong").forEach((button) => {
        button.addEventListener("click", () => deleteSong(button));
    });
}

async function deleteSong(button) {
    const filename = button.getAttribute("data-filename");
    const title = button.getAttribute("data-title") || "this song";
    if (!filename || !confirm(`Delete "${title}" from downloads?`)) {
        return;
    }
    const response = await fetch("/api/library/song", {
        method: "DELETE",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ filename }),
    });
    const payload = await response.json();
    if (!response.ok) {
        downloadSearchStatus.textContent = payload.message || "Could not delete this song.";
        downloadSearchStatus.style.color = "#ff6b6b";
        return;
    }
    const current = window.getCurrentTrack && window.getCurrentTrack();
    if (current && current.src && current.src.includes(filename)) {
        window.pausePlayback();
    }
    await reloadLibrary();
}

async function deletePlaylist(folder) {
    if (!folder || !confirm(`Delete playlist "${folder}" and all of its songs?`)) {
        return;
    }
    const response = await fetch(`/api/library/playlist/${encodeURIComponent(folder)}`, {
        method: "DELETE",
    });
    const payload = await response.json();
    if (!response.ok) {
        downloadSearchStatus.textContent = payload.message || "Could not delete this playlist.";
        downloadSearchStatus.style.color = "#ff6b6b";
        return;
    }
    await reloadLibrary();
}

async function loadPlaylistSongs(folder, page = 1) {
    const response = await fetch(`/api/library/playlist/${encodeURIComponent(folder)}?page=${page}&page_size=${PAGE_SIZE}`);
    const payload = await response.json();
    if (!response.ok) {
        throw new Error(payload.message || "Could not load playlist.");
    }
    libraryState.playlistPages[folder] = payload.page;
    const card = [...document.querySelectorAll("[data-playlist]")].find((item) => item.getAttribute("data-playlist") === folder);
    if (!card) {
        return payload;
    }
    const list = card.querySelector(".song-grid");
    const pager = card.querySelector("[data-playlist-pager]");
    list.innerHTML = (payload.songs || []).map(songCard).join("");
    list.hidden = false;
    if (pager) {
        pager.innerHTML = pagerHtml(payload.page, payload.pages, "playlist", `data-folder="${escapeHtml(folder)}"`);
        bindPager(pager);
    }
    bindSongActions(card);
    return payload;
}

function bindPager(root) {
    root.querySelectorAll(".pagerPrev").forEach((button) => {
        button.addEventListener("click", () => changePage(-1, button.closest(".pager")));
    });
    root.querySelectorAll(".pagerNext").forEach((button) => {
        button.addEventListener("click", () => changePage(1, button.closest(".pager")));
    });
}

async function changePage(delta, pager) {
    if (!pager) {
        return;
    }
    const kind = pager.getAttribute("data-pager");
    if (kind === "playlist") {
        const folder = pager.getAttribute("data-folder");
        const current = libraryState.playlistPages[folder] || 1;
        await loadPlaylistSongs(folder, current + delta);
        return;
    }
    libraryState.page = Math.max(1, libraryState.page + delta);
    await reloadLibrary();
}

function renderBrowse(payload) {
    const playlists = payload.playlists || [];
    const singles = payload.singles || [];
    libraryState.mode = "browse";
    libraryState.page = payload.page || 1;
    libraryState.pages = payload.pages || 1;
    libraryState.songs = singles;

    if (!playlists.length && !payload.single_count) {
        libraryRoot.innerHTML = "<p>No downloads yet.</p>";
        return;
    }

    const playlistHtml = playlists.map((playlist) => `
        <div class="playlist" data-playlist="${escapeHtml(playlist.name)}">
            <h3>${escapeHtml(playlist.name)}</h3>
            <p class="hint">${playlist.count} song(s)${playlist.downloaded_at ? ` · Downloaded: ${escapeHtml(playlist.downloaded_at)}` : ""}</p>
            <div class="track-actions">
                <button type="button" class="togglePlaylist" data-folder="${escapeHtml(playlist.name)}">Show songs</button>
                <a class="button secondary" href="/download-playlist/${encodeURIComponent(playlist.name)}">ZIP</a>
                <button type="button" class="deletePlaylist secondary" data-folder="${escapeHtml(playlist.name)}">Delete playlist</button>
            </div>
            <ul class="song-grid" hidden></ul>
            <div data-playlist-pager></div>
        </div>
    `).join("");

    const recent = payload.recent || [];
    const recentHtml = recent.length ? `
        <div class="single-files">
            <h3>Recent songs</h3>
            <ul class="song-grid">${recent.map(songCard).join("")}</ul>
        </div>
    ` : "";

    const singlesHtml = payload.single_count ? `
        <div class="single-files">
            <h3>Individual Downloads</h3>
            <ul class="song-grid">${singles.map(songCard).join("")}</ul>
            ${pagerHtml(payload.page, payload.pages, "singles")}
        </div>
    ` : "";

    libraryRoot.innerHTML = `
        ${recentHtml}
        ${playlists.length ? `<h3>Playlists</h3>${playlistHtml}` : ""}
        ${singlesHtml}
    `;

    libraryRoot.querySelectorAll(".togglePlaylist").forEach((button) => {
        button.addEventListener("click", async () => {
            const folder = button.getAttribute("data-folder");
            const card = button.closest("[data-playlist]");
            const list = card.querySelector(".song-grid");
            if (!list.hidden && list.innerHTML) {
                list.hidden = true;
                button.textContent = "Show songs";
                return;
            }
            button.disabled = true;
            try {
                await loadPlaylistSongs(folder, 1);
                button.textContent = "Hide songs";
            } catch (error) {
                downloadSearchStatus.textContent = error.message;
                downloadSearchStatus.style.color = "#ff6b6b";
            } finally {
                button.disabled = false;
            }
        });
    });
    libraryRoot.querySelectorAll(".deletePlaylist").forEach((button) => {
        button.addEventListener("click", () => deletePlaylist(button.getAttribute("data-folder")));
    });
    bindSongActions(libraryRoot);
    bindPager(libraryRoot);
}

function renderSearch(payload) {
    libraryState.mode = "search";
    libraryState.query = payload.query || "";
    libraryState.page = payload.page || 1;
    libraryState.pages = payload.pages || 1;
    libraryState.songs = payload.songs || [];
    if (!libraryState.songs.length) {
        libraryRoot.innerHTML = "";
        downloadSearchStatus.textContent = `No downloaded songs found for "${libraryState.query}".`;
        downloadSearchStatus.style.color = "#ff6b6b";
        return;
    }
    downloadSearchStatus.textContent = `Showing ${payload.total} song(s) for "${libraryState.query}".`;
    downloadSearchStatus.style.color = "#a9b7c6";
    libraryRoot.innerHTML = `
        <div class="single-files">
            <h3>Search results</h3>
            <ul class="song-grid">${libraryState.songs.map(songCard).join("")}</ul>
            ${pagerHtml(payload.page, payload.pages, "search")}
        </div>
    `;
    bindSongActions(libraryRoot);
    bindPager(libraryRoot);
}

async function reloadLibrary() {
    const query = (filterInput && filterInput.value.trim()) || "";
    const params = new URLSearchParams({
        page: String(libraryState.page || 1),
        page_size: String(PAGE_SIZE),
    });
    if (query) {
        params.set("q", query);
    }
    const response = await fetch(`/api/library?${params.toString()}`);
    const payload = await response.json();
    if (!response.ok) {
        libraryRoot.innerHTML = `<p class="hint">${escapeHtml(payload.message || "Could not load downloads.")}</p>`;
        return false;
    }
    if (payload.mode === "search") {
        renderSearch(payload);
        return payload.total > 0;
    }
    downloadSearchStatus.textContent = "Search downloaded songs by title.";
    downloadSearchStatus.style.color = "#a9b7c6";
    renderBrowse(payload);
    return true;
}

async function applyDownloadSearch(query) {
    if (filterInput) {
        filterInput.value = query;
    }
    libraryState.page = 1;
    return reloadLibrary();
}

async function runYoutubeSearch(query) {
    return applyDownloadSearch(query);
}

async function playSearchResult(index = 0) {
    const buttons = visiblePlayButtons();
    const button = buttons[index];
    if (!button) {
        window.setPlayerStatus("Search downloaded songs first, then say Play.", true);
        return false;
    }
    return playLocal(button);
}

async function playLocalQuery(query) {
    const cleaned = String(query || "").trim();
    if (!cleaned) {
        return false;
    }
    const response = await fetch(`/local-song?q=${encodeURIComponent(cleaned)}`);
    const payload = await response.json();
    if (!payload.found) {
        await applyDownloadSearch(cleaned);
        return false;
    }
    await applyDownloadSearch(cleaned);
    return window.playTrack({
        title: payload.title,
        src: payload.stream_url,
        index: 0,
        source: "local",
        statusText: `Playing: ${payload.title}`,
    });
}

if (downloadSearchForm && filterInput) {
    downloadSearchForm.addEventListener("submit", (event) => {
        event.preventDefault();
        if (downloadSearchBtn) {
            downloadSearchBtn.disabled = true;
            downloadSearchBtn.textContent = "Searching...";
        }
        applyDownloadSearch(filterInput.value).finally(() => {
            if (downloadSearchBtn) {
                downloadSearchBtn.disabled = false;
                downloadSearchBtn.textContent = "Search";
            }
        });
    });
}

if (downloadCurrentBtn) {
    downloadCurrentBtn.addEventListener("click", () => {
        const track = window.getCurrentTrack();
        if (track && track.src) {
            const joiner = track.src.includes("?") ? "&" : "?";
            window.location.href = `${track.src}${joiner}download=1`;
        }
    });
}

window.runYoutubeSearch = runYoutubeSearch;
window.playSearchResult = playSearchResult;
window.playLocalQuery = playLocalQuery;
window.getQueueLength = () => visiblePlayButtons().length;

reloadLibrary();
