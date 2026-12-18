/* Omon Sinov — test sahifasi. */
(function () {
  "use strict";

  var ROMAN = { math: "I", prog: "II", logic: "III" };
  var state = {
    questions: [], answers: {}, flags: {}, index: 0,
    endAt: 0, finished: false, finishing: false,
    pending: {}, saveTimer: null, inFlight: false
  };
  var el = {};
  var storeKey = "omon_sinov_" + window.OMON.attemptId;

  function $(id) { return document.getElementById(id); }

  // ------------------------------------------------------------ server
  function api(url, body, method) {
    return fetch(url, {
      method: method || "POST",
      headers: { "Content-Type": "application/json" },
      credentials: "same-origin",
      body: body ? JSON.stringify(body) : undefined
    }).then(function (res) {
      return res.json().catch(function () { return {}; }).then(function (data) {
        if (res.status === 409 && data.finished) { goToResult(); throw new Error("finished"); }
        if (res.status === 401) { window.location.href = "/"; throw new Error("auth"); }
        if (!res.ok) throw new Error(data.error || ("HTTP " + res.status));
        if (typeof data.remaining === "number") syncTimer(data.remaining);
        return data;
      });
    });
  }

  function goToResult() {
    state.finished = true;
    try { localStorage.removeItem(storeKey); } catch (e) {}
    window.location.href = "/result";
  }

  // ------------------------------------------------------------ local backup
  function backup() {
    try {
      localStorage.setItem(storeKey, JSON.stringify({ index: state.index, pending: state.pending }));
    } catch (e) {}
  }
  function restoreBackup() {
    try { return JSON.parse(localStorage.getItem(storeKey) || "{}"); } catch (e) { return {}; }
  }

  // ------------------------------------------------------------ saving
  function setSaveStatus(text, cls) {
    el.saveStatus.textContent = text;
    el.saveStatus.className = "save-status " + (cls || "");
  }

  function queueSave(qid, value, immediate) {
    state.answers[qid] = value;
    state.pending[qid] = value;
    backup();
    updatePalette();
    setSaveStatus("Saqlanmoqda…", "");
    clearTimeout(state.saveTimer);
    state.saveTimer = setTimeout(flushSaves, immediate ? 0 : 600);
  }

  function flushSaves() {
    if (state.inFlight || state.finished) return Promise.resolve();
    var ids = Object.keys(state.pending);
    if (!ids.length) return Promise.resolve();
    var qid = ids[0];
    var value = state.pending[qid];
    state.inFlight = true;
    return api("/api/answer", { question_id: Number(qid), answer: value })
      .then(function () {
        if (state.pending[qid] === value) delete state.pending[qid];
        backup();
        state.inFlight = false;
        if (Object.keys(state.pending).length) return flushSaves();
        setSaveStatus("Saqlandi ✓", "ok");
      })
      .catch(function (err) {
        state.inFlight = false;
        if (err.message === "finished" || err.message === "auth") return;
        setSaveStatus("Aloqa yo'q — qayta urinilmoqda…", "err");
        clearTimeout(state.saveTimer);
        state.saveTimer = setTimeout(flushSaves, 3000);
      });
  }

  function flushBeacon() {
    // Sahifa yopilayotganda saqlanmagan javoblarni yuboradi.
    if (!navigator.sendBeacon) return;
    Object.keys(state.pending).forEach(function (qid) {
      var blob = new Blob([JSON.stringify({ question_id: Number(qid), answer: state.pending[qid] })],
        { type: "application/json" });
      navigator.sendBeacon("/api/answer", blob);
    });
  }

  // ------------------------------------------------------------ timer
  function syncTimer(remaining) {
    var newEnd = Date.now() + remaining * 1000;
    if (!state.endAt || Math.abs(newEnd - state.endAt) > 2000) state.endAt = newEnd;
  }

  function tick() {
    if (state.finished) return;
    var left = Math.max(0, Math.round((state.endAt - Date.now()) / 1000));
    var m = Math.floor(left / 60), s = left % 60;
    el.timer.textContent = (m < 10 ? "0" : "") + m + ":" + (s < 10 ? "0" : "") + s;
    el.timer.classList.toggle("timer-warn", left <= 300);
    if (left <= 0 && !state.finishing) {
      showToast("Vaqt tugadi. Test avtomatik topshirilmoqda…");
      finishTest();
    }
  }

  // ------------------------------------------------------------ palette
  function isAnswered(qid) {
    var v = state.answers[qid];
    return typeof v === "string" && v.trim() !== "";
  }

  function buildPalette() {
    var groups = {};
    var order = [];
    state.questions.forEach(function (q, i) {
      if (!groups[q.section]) { groups[q.section] = []; order.push(q.section); }
      groups[q.section].push(i);
    });
    el.paletteGroups.innerHTML = "";
    order.forEach(function (sec) {
      var wrap = document.createElement("div");
      wrap.className = "palette-group";
      var title = document.createElement("div");
      title.className = "palette-title";
      title.textContent = state.questions[groups[sec][0]].section_name;
      wrap.appendChild(title);
      var grid = document.createElement("div");
      grid.className = "palette-grid";
      groups[sec].forEach(function (i) {
        var b = document.createElement("button");
        b.type = "button";
        b.className = "pal-btn";
        b.textContent = state.questions[i].number;
        b.setAttribute("data-index", i);
        b.addEventListener("click", function () { go(i); });
        grid.appendChild(b);
      });
      wrap.appendChild(grid);
      el.paletteGroups.appendChild(wrap);
    });
    updatePalette();
  }

  function updatePalette() {
    el.paletteGroups.querySelectorAll(".pal-btn").forEach(function (b) {
      var i = Number(b.getAttribute("data-index"));
      var q = state.questions[i];
      b.classList.toggle("answered", isAnswered(q.id));
      b.classList.toggle("flagged", !!state.flags[q.id]);
      b.classList.toggle("current", i === state.index);
      b.setAttribute("aria-current", i === state.index ? "true" : "false");
      b.title = "Savol " + q.number + (isAnswered(q.id) ? " — javob berilgan" : "") +
        (state.flags[q.id] ? " — keyinroq qarayman" : "");
    });
  }

  // ------------------------------------------------------------ question view
  function sectionHeader(q) {
    var count = state.questions.filter(function (x) { return x.section === q.section; }).length;
    return '<div class="q-section"><span class="q-section-name">' + ROMAN[q.section] + ". " +
      OmonCode.escapeHtml(q.section_name) + '</span><span class="q-section-count">' + count +
      ' savol</span></div>';
  }

  function render() {
    var q = state.questions[state.index];
    if (!q) return;
    var card = el.card;
    var html = sectionHeader(q) +
      '<div class="q-head"><span class="q-num">' + q.number + '.</span><div class="q-text">' +
      OmonCode.escapeHtml(q.text) + "</div></div>";
    if (q.code && q.type !== "write_code") html += '<div class="code-block" id="q-code"></div>';

    if (q.type === "multiple_choice") {
      html += '<div class="options" role="radiogroup">';
      q.options.forEach(function (opt, i) {
        var letter = "ABCD".charAt(i);
        var selected = state.answers[q.id] === opt.value;
        html += '<button type="button" class="option' + (selected ? " selected" : "") +
          '" role="radio" aria-checked="' + selected + '" data-value="' + OmonCode.escapeHtml(opt.value) +
          '"><span class="opt-letter">' + letter + ')</span><span class="opt-text">' +
          OmonCode.escapeHtml(opt.text) + "</span></button>";
      });
      html += "</div>";
    } else if (q.type === "fill_code") {
      html += '<div class="hint">Bo\'sh joyga (<code>____</code>) to\'g\'ri kodni yozing.</div>' +
        '<div class="expected"><div class="expected-label">Kutilgan natija (output):</div><pre>' +
        OmonCode.escapeHtml(q.expected_output) + "</pre></div>";
    } else if (q.type === "write_code") {
      html += '<label class="output-label" for="code-answer">Dasturingizni shu yerga yozing (Python):</label>' +
        '<div class="editor"><pre class="editor-gutter" id="editor-gutter" aria-hidden="true">1</pre>' +
        '<textarea id="code-answer" class="code-editor" rows="8" spellcheck="false" autocomplete="off" ' +
        'autocapitalize="off" maxlength="600" wrap="off"></textarea></div>' +
        '<div class="hint">Tab — 4 ta bo\'sh joy. ' + (q.expected_output !== undefined
          ? "Dastur ishga tushirilib, chiqqan natija kutilgan natija bilan solishtiriladi.</div>" +
            '<div class="expected"><div class="expected-label">Kutilgan natija (output):</div><pre>' +
            OmonCode.escapeHtml(q.expected_output) + "</pre></div>"
          : "Funksiyangiz serverda bir nechta yashirin qiymat bilan tekshiriladi — " +
            "misollardagi qiymatlarnigina emas, istalgan qiymat uchun to'g'ri ishlashi kerak.</div>");
    } else if (q.type === "output") {
      html += '<label class="output-label" for="output-answer">Bu kod nima chiqaradi? Natijani yozing:</label>' +
        '<textarea id="output-answer" class="output-answer" rows="3" spellcheck="false" ' +
        'autocomplete="off" placeholder="Kod chiqaradigan natija"></textarea>';
    }
    card.innerHTML = html;

    if (q.code && q.type !== "write_code") {
      var input = OmonCode.render($("q-code"), q.code, { blankInput: q.type === "fill_code" });
      if (input) {
        input.value = state.answers[q.id] || "";
        sizeInput(input);
        input.addEventListener("input", function () { sizeInput(input); queueSave(q.id, input.value); });
        input.addEventListener("keydown", function (e) { if (e.key === "Enter") e.preventDefault(); });
      }
    }
    card.querySelectorAll(".option").forEach(function (btn) {
      btn.addEventListener("click", function () {
        card.querySelectorAll(".option").forEach(function (b) {
          b.classList.remove("selected"); b.setAttribute("aria-checked", "false");
        });
        btn.classList.add("selected");
        btn.setAttribute("aria-checked", "true");
        queueSave(q.id, btn.getAttribute("data-value"), true);
      });
    });
    var editor = $("code-answer");
    if (editor) {
      var gutter = $("editor-gutter");
      var syncGutter = function () {
        var n = Math.max(editor.value.split("\n").length, 8), nums = [];
        for (var i = 1; i <= n; i++) nums.push(i);
        gutter.textContent = nums.join("\n");
        gutter.scrollTop = editor.scrollTop;
      };
      editor.value = state.answers[q.id] !== undefined ? state.answers[q.id] : (q.code || "");
      syncGutter();
      editor.addEventListener("input", function () { syncGutter(); queueSave(q.id, editor.value); });
      editor.addEventListener("scroll", function () { gutter.scrollTop = editor.scrollTop; });
      editor.addEventListener("keydown", function (e) {
        if (e.key === "Tab" && !e.shiftKey) {
          e.preventDefault();
          var s = editor.selectionStart, en = editor.selectionEnd;
          editor.value = editor.value.slice(0, s) + "    " + editor.value.slice(en);
          editor.selectionStart = editor.selectionEnd = s + 4;
          syncGutter(); queueSave(q.id, editor.value);
        }
      });
    }
    var ta = $("output-answer");
    if (ta) {
      ta.value = state.answers[q.id] || "";
      ta.addEventListener("input", function () { queueSave(q.id, ta.value); });
    }

    el.flagBox.checked = !!state.flags[q.id];
    el.prev.disabled = state.index === 0;
    el.next.textContent = state.index === state.questions.length - 1 ? "Yakunlash" : "Keyingi →";
    updatePalette();
    backup();
  }

  function sizeInput(input) {
    input.style.width = Math.max(6, input.value.length + 2) + "ch";
  }

  function go(i) {
    if (i < 0 || i >= state.questions.length) return;
    state.index = i;
    render();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  // ------------------------------------------------------------ finishing
  function openConfirm() {
    var unanswered = state.questions.filter(function (q) { return !isAnswered(q.id); }).length;
    var flagged = state.questions.filter(function (q) { return state.flags[q.id]; }).length;
    var text = unanswered
      ? "Javobsiz qolgan savollar: " + unanswered + " ta (jami " + state.questions.length + " ta)."
      : "Barcha " + state.questions.length + " ta savolga javob berdingiz.";
    if (flagged) text += " \"Keyinroq qarayman\" belgisi qo'yilgan: " + flagged + " ta.";
    text += " Yakunlagandan keyin javoblarni o'zgartirib bo'lmaydi.";
    el.confirmText.textContent = text;
    el.modal.hidden = false;
    el.confirmCancel.focus();
  }

  function finishTest() {
    if (state.finishing) return;
    state.finishing = true;
    el.modal.hidden = true;
    el.finishBtn.disabled = true;
    setSaveStatus("Test topshirilmoqda…", "");
    var attempts = 0;
    function trySubmit() {
      attempts++;
      state.inFlight = false;
      flushSaves().then(function () {
        return api(window.OMON.finishUrl, {});
      }).then(goToResult).catch(function (err) {
        if (err.message === "finished") return;
        setSaveStatus("Aloqa yo'q — qayta urinilmoqda…", "err");
        setTimeout(trySubmit, Math.min(10000, 2000 * attempts));
      });
    }
    trySubmit();
  }

  // ------------------------------------------------------------ misc
  var toastTimer;
  function showToast(text) {
    el.toast.textContent = text;
    el.toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.toast.hidden = true; }, 5000);
  }

  function onVisibility() {
    if (state.finished || state.finishing) return;
    if (document.visibilityState === "hidden") {
      flushBeacon();
      api("/api/event", { type: "hidden" }).then(function (d) {
        state.lastSwitchCount = d.tab_switches;
      }).catch(function () {});
    } else {
      showToast("Diqqat: boshqa oynaga o'tish qayd etildi. Test davomida shu sahifada qoling.");
      api("/api/event", { type: "ping" }).catch(function () {});
    }
  }

  function init() {
    el.card = $("question-card");
    el.paletteGroups = $("palette-groups");
    el.timer = $("timer");
    el.prev = $("prev-btn");
    el.next = $("next-btn");
    el.flagBox = $("flag-box");
    el.saveStatus = $("save-status");
    el.finishBtn = $("finish-btn");
    el.modal = $("confirm-modal");
    el.confirmText = $("confirm-text");
    el.confirmCancel = $("confirm-cancel");
    el.toast = $("toast");

    el.prev.addEventListener("click", function () { go(state.index - 1); });
    el.next.addEventListener("click", function () {
      if (state.index === state.questions.length - 1) openConfirm(); else go(state.index + 1);
    });
    el.finishBtn.addEventListener("click", openConfirm);
    el.confirmCancel.addEventListener("click", function () { el.modal.hidden = true; });
    $("confirm-ok").addEventListener("click", finishTest);
    el.modal.addEventListener("click", function (e) { if (e.target === el.modal) el.modal.hidden = true; });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") el.modal.hidden = true; });
    el.flagBox.addEventListener("change", function () {
      var q = state.questions[state.index];
      state.flags[q.id] = el.flagBox.checked;
      updatePalette();
      api("/api/flag", { question_id: q.id, flagged: el.flagBox.checked }).catch(function () {
        showToast("Belgini saqlab bo'lmadi, aloqani tekshiring.");
      });
    });
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("pagehide", flushBeacon);

    api("/api/state", null, "GET").then(function (data) {
      state.questions = data.questions;
      state.answers = data.answers || {};
      (data.flags || []).forEach(function (id) { state.flags[id] = true; });
      var saved = restoreBackup();
      var ids = {};
      state.questions.forEach(function (q) { ids[q.id] = true; });
      Object.keys(saved.pending || {}).forEach(function (qid) {
        if (ids[qid]) { state.answers[qid] = saved.pending[qid]; state.pending[qid] = saved.pending[qid]; }
      });
      if (typeof saved.index === "number" && saved.index < state.questions.length) state.index = saved.index;
      buildPalette();
      render();
      tick();
      setInterval(tick, 1000);
      setInterval(function () { api("/api/event", { type: "ping" }).catch(function () {}); }, 30000);
      if (Object.keys(state.pending).length) flushSaves();
    }).catch(function (err) {
      if (err.message === "finished" || err.message === "auth") return;
      el.card.innerHTML = '<div class="alert">Savollarni yuklab bo\'lmadi: ' +
        OmonCode.escapeHtml(err.message) + '. Sahifani yangilang.</div>';
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})();
