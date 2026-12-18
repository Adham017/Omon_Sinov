/* Omon Sinov — admin paneli: jadval saralash/qidirish, savol formasi. */
(function () {
  "use strict";

  // ---------------------------------------------------------- results table
  function initResults() {
    var table = document.getElementById("results-table");
    if (!table) return;
    var tbody = table.tBodies[0];
    var search = document.getElementById("search");
    var statusFilter = document.getElementById("status-filter");

    function cellValue(row, idx, type) {
      var cell = row.cells[idx];
      if (!cell) return "";
      var v = cell.hasAttribute("data-v") ? cell.getAttribute("data-v") : cell.textContent.trim();
      return type === "num" ? parseFloat(v) || 0 : v.toLowerCase();
    }

    table.querySelectorAll("th.sortable").forEach(function (th, idx) {
      th.addEventListener("click", function () {
        var type = th.getAttribute("data-type");
        var asc = th.getAttribute("data-dir") !== "asc";
        table.querySelectorAll("th").forEach(function (h) {
          h.removeAttribute("data-dir");
          var a = h.querySelector(".arrow"); if (a) a.remove();
        });
        th.setAttribute("data-dir", asc ? "asc" : "desc");
        th.insertAdjacentHTML("beforeend", '<span class="arrow">' + (asc ? "▲" : "▼") + "</span>");
        var rows = Array.prototype.slice.call(tbody.rows).filter(function (r) { return r.cells.length > 1; });
        rows.sort(function (a, b) {
          var x = cellValue(a, idx, type), y = cellValue(b, idx, type);
          if (x < y) return asc ? -1 : 1;
          if (x > y) return asc ? 1 : -1;
          return 0;
        });
        rows.forEach(function (r) { tbody.appendChild(r); });
      });
    });

    function filter() {
      var q = (search.value || "").toLowerCase().trim();
      var st = statusFilter.value;
      Array.prototype.forEach.call(tbody.rows, function (r) {
        if (r.cells.length < 2) return;
        var text = [1, 2, 3, 4].map(function (i) { return r.cells[i].textContent; }).join(" ").toLowerCase();
        var digits = q.replace(/\D/g, "");
        var phoneOk = digits && r.cells[2].textContent.replace(/\D/g, "").indexOf(digits) !== -1;
        var match = !q || text.indexOf(q) !== -1 || phoneOk;
        if (st && r.getAttribute("data-status") !== st) match = false;
        r.style.display = match ? "" : "none";
      });
    }
    search.addEventListener("input", filter);
    statusFilter.addEventListener("change", filter);
  }

  // ---------------------------------------------------------- question form
  function initQuestionForm() {
    var form = document.getElementById("question-form");
    if (!form) return;
    var typeSel = document.getElementById("f-type");
    var sectionSel = document.getElementById("f-section");
    var code = document.getElementById("f-code");
    var codeHelp = document.getElementById("code-help");
    var result = document.getElementById("check-result");

    function applyType() {
      var t = typeSel.value;
      form.querySelectorAll(".type-only").forEach(function (el) {
        el.style.display = el.getAttribute("data-types").split(",").indexOf(t) !== -1 ? "" : "none";
      });
      codeHelp.textContent = t === "fill_code"
        ? "majburiy; bo'sh joy o'rniga aynan bitta ____ (4 ta pastki chiziq) yozing"
        : t === "output" ? "majburiy; o'quvchi shu kod nima chiqarishini topadi"
          : t === "write_code" ? "ixtiyoriy boshlang'ich kod — o'quvchi muharririda oldindan yozilgan bo'ladi"
          : "ixtiyoriy (test savollarida); Python sintaksisida ko'rsatiladi";
      if (t !== "multiple_choice" && sectionSel.value !== "prog") sectionSel.value = "prog";
      result.innerHTML = "";
    }
    typeSel.addEventListener("change", applyType);
    sectionSel.addEventListener("change", function () {
      if (sectionSel.value !== "prog" && typeSel.value !== "multiple_choice") {
        typeSel.value = "multiple_choice"; applyType();
      }
    });
    applyType();

    // Tab tugmasi kod maydonida 4 ta bo'sh joy qo'yadi
    form.querySelectorAll("textarea.code-input").forEach(function (ta) {
      ta.addEventListener("keydown", function (e) {
        if (e.key === "Tab" && !e.shiftKey) {
          e.preventDefault();
          var s = ta.selectionStart, en = ta.selectionEnd;
          ta.value = ta.value.slice(0, s) + "    " + ta.value.slice(en);
          ta.selectionStart = ta.selectionEnd = s + 4;
        }
      });
    });

    function blankCount() { return (code.value.match(/____/g) || []).length; }

    form.addEventListener("submit", function (e) {
      if (typeSel.value === "fill_code" && blankCount() !== 1) {
        e.preventDefault();
        result.innerHTML = '<div class="row bad">Kodda aynan bitta <code>____</code> bo\'lishi kerak — hozir ' +
          blankCount() + " ta. Saqlanmadi.</div>";
        code.focus();
      }
    });

    var btn = document.getElementById("check-btn");
    btn.addEventListener("click", function () {
      var t = typeSel.value;
      if (t === "fill_code" && blankCount() !== 1) {
        result.innerHTML = '<div class="row bad">Kodda aynan bitta <code>____</code> bo\'lishi kerak.</div>';
        return;
      }
      btn.disabled = true;
      result.innerHTML = '<div class="row">Ishga tushirilmoqda…</div>';
      fetch(window.OMON_ADMIN.checkUrl, {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          type: t, code: code.value,
          expected_output: document.getElementById("f-expected").value,
          accepted_answers: document.getElementById("f-accepted").value.split("\n"),
          solution: document.getElementById("f-solution").value,
          checker: document.getElementById("f-checker").value
        })
      }).then(function (r) { return r.json(); }).then(function (data) {
        btn.disabled = false;
        if (!data.ok) { result.innerHTML = '<div class="row bad">' + OmonCode.escapeHtml(data.error || "Xato") + "</div>"; return; }
        result.innerHTML = data.results.map(function (r) {
          return '<div class="row ' + (r.match ? "ok" : "bad") + '">' +
            (r.answer !== null ? "Javob <code>" + OmonCode.escapeHtml(r.answer) + "</code>: " : "") +
            (r.match ? "✔ natija kutilgan natijaga mos" : "✘ natija mos emas") +
            "<pre>" + OmonCode.escapeHtml(r.output || "(bo'sh natija)") + "</pre></div>";
        }).join("");
      }).catch(function (err) {
        btn.disabled = false;
        result.innerHTML = '<div class="row bad">So\'rov xatosi: ' + OmonCode.escapeHtml(err.message) + "</div>";
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () { initResults(); initQuestionForm(); });
})();
