// ATTENDANCE PAGE (teacher): "Find a student" - ASYNCHRONOUS live search
// While the teacher types, fetch() asks the server for matching rows as JSON and the table is
// redrawn WITHOUT reloading the page. If JavaScript is off, the form still works as a normal search.
var searchForm = document.getElementById("search-form");
var resultsBox = document.getElementById("results");
var countText = document.getElementById("count");
var waitTimer = null;

// Build one <td> with plain text (textContent never runs HTML, so names cannot inject code)
function makeCell(text) {
  var td = document.createElement("td");
  td.textContent = text;
  return td;
}

// Draw the table (or the "no match" note) from the JSON the server sent
function showResults(data) {
  countText.textContent = data.count + (data.count === 1 ? " result" : " results");
  resultsBox.innerHTML = "";

  if (data.count === 0) {
    var note = document.createElement("p");
    note.className = "note";
    note.textContent = "No student matches that search.";
    resultsBox.appendChild(note);
    return;
  }

  var wrap = document.createElement("div");
  wrap.className = "table-wrap";
  var table = document.createElement("table");

  var headRow = document.createElement("tr");
  ["Student", "Subject", "Present", "Late", "Absent", "Attendance", "Status"].forEach(function (title) {
    var th = document.createElement("th");
    th.textContent = title;
    headRow.appendChild(th);
  });
  var thead = document.createElement("thead");
  thead.appendChild(headRow);
  table.appendChild(thead);

  var tbody = document.createElement("tbody");
  data.results.forEach(function (r) {
    var tr = document.createElement("tr");
    tr.appendChild(makeCell(r.student));
    tr.appendChild(makeCell(r.subject));
    tr.appendChild(makeCell(r.present));
    tr.appendChild(makeCell(r.late));
    tr.appendChild(makeCell(r.absent));
    tr.appendChild(makeCell(r.pct === null ? "-" : r.pct.toFixed(1) + "%"));

    var statusCell = document.createElement("td");
    var pill = document.createElement("span");
    pill.className = "pill " + r.level;
    pill.textContent = r.label;
    statusCell.appendChild(pill);
    tr.appendChild(statusCell);
    tbody.appendChild(tr);
  });
  table.appendChild(tbody);
  wrap.appendChild(table);
  resultsBox.appendChild(wrap);
}

// Ask the server (GET /attendance/find/?q=...&level=...&term=...)
function runSearch() {
  var params = new URLSearchParams(new FormData(searchForm));
  countText.textContent = "Searching...";

  fetch(searchForm.dataset.url + "?" + params.toString(), { headers: { "Accept": "application/json" } })
    .then(function (response) {
      if (!response.ok) { throw new Error("Server answered " + response.status); }
      return response.json();
    })
    .then(showResults)
    .catch(function () {
      countText.textContent = "Could not load the results. Press Search to try again.";
    });
}

if (searchForm) {
  // Search button / Enter key: do it with fetch instead of reloading the page
  searchForm.addEventListener("submit", function (event) {
    event.preventDefault();
    runSearch();
  });
  // Typing: wait 250 ms after the last key so we do not call the server on every letter
  document.getElementById("q").addEventListener("input", function () {
    clearTimeout(waitTimer);
    waitTimer = setTimeout(runSearch, 250);
  });
  // Changing the status drop-down searches straight away
  document.getElementById("level").addEventListener("change", runSearch);
}
