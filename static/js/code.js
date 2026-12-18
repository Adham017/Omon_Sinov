/* Kodni highlight.js bilan ranglash, qator raqamlari va (fill_code uchun)
   kod ichidagi bo'sh joyga input qo'yish. Internet kerak emas. */
(function () {
  "use strict";
  var BLANK = "____";
  var MARK = "OMONBLANKMARK";

  function escapeHtml(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function highlight(code) {
    if (window.hljs) {
      try { return window.hljs.highlight(code, { language: "python", ignoreIllegals: true }).value; }
      catch (e) { /* oddiy matn sifatida ko'rsatiladi */ }
    }
    return escapeHtml(code);
  }

  /**
   * container ichiga kodni chizadi.
   * opts.blankInput: true bo'lsa ____ o'rniga <input> qo'yiladi va u qaytariladi.
   * opts.blankText: input o'rniga ko'rsatiladigan matn (admin sahifasi uchun).
   */
  function render(container, code, opts) {
    opts = opts || {};
    code = (code || "").replace(/\r\n/g, "\n").replace(/\s+$/, "");
    var withMark = code.split(BLANK).join(MARK);
    var html = highlight(withMark);
    var blankHtml;
    if (opts.blankInput) {
      blankHtml = '<input class="blank-input" type="text" maxlength="40" spellcheck="false" ' +
        'autocomplete="off" autocapitalize="off" aria-label="Bo\'sh joy uchun javob">';
    } else if (opts.blankText !== undefined && opts.blankText !== null && opts.blankText !== "") {
      blankHtml = '<span class="blank-filled">' + escapeHtml(opts.blankText) + "</span>";
    } else {
      blankHtml = '<span class="blank-mark">____</span>';
    }
    html = html.split(MARK).join(blankHtml);

    var lines = code.split("\n").length;
    var nums = [];
    for (var i = 1; i <= lines; i++) nums.push(i);

    container.innerHTML =
      '<div class="code-view"><pre class="code-gutter" aria-hidden="true">' + nums.join("\n") +
      '</pre><pre class="code-body"><code class="hljs language-python">' + html + "</code></pre></div>";
    return container.querySelector(".blank-input");
  }

  function renderAll(root) {
    (root || document).querySelectorAll(".code-block[data-code]").forEach(function (el) {
      render(el, el.getAttribute("data-code"), { blankText: el.getAttribute("data-blank") });
    });
  }

  window.OmonCode = { render: render, renderAll: renderAll, escapeHtml: escapeHtml };
  document.addEventListener("DOMContentLoaded", function () { renderAll(document); });
})();
