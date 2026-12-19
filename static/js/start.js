/* Kirish formasi: maydonlar bittadan, ketma-ket so'raladi.
   JS ishlamasa forma odatdagidek — hamma maydon birga ko'rinadi. */
(function () {
  "use strict";
  var form = document.getElementById("start-form");
  if (!form) return;

  var steps = Array.prototype.slice.call(form.querySelectorAll(".wizard-step"));
  var progress = form.querySelector(".wizard-progress");
  var count = form.querySelector(".wizard-count");
  var fill = form.querySelector(".wizard-bar-fill");
  var errorBox = form.querySelector(".wizard-error");
  var backBtn = form.querySelector(".wizard-back");
  var nextBtn = form.querySelector(".wizard-next");
  var submitBtn = form.querySelector(".wizard-submit");
  var phone = form.querySelector("input[name=phone]");
  var current = 0;
  // app.py dagi PHONE_CODES bilan bir xil bo'lishi kerak.
  var PHONE_CODES = ["20", "33", "50", "55", "77", "88", "90", "91", "93", "94", "95", "97", "98", "99"];

  function inputOf(step) { return step.querySelector("input, select"); }

  // ---- telefon: faqat 9 ta raqam, "90 123 45 67" ko'rinishida
  function phoneDigits() {
    var d = phone.value.replace(/\D/g, "");
    if (d.length > 9 && d.indexOf("998") === 0) d = d.slice(3);
    return d.slice(0, 9);
  }
  function formatPhone() {
    var d = phoneDigits();
    var parts = [d.slice(0, 2), d.slice(2, 5), d.slice(5, 7), d.slice(7, 9)];
    phone.value = parts.filter(Boolean).join(" ");
  }
  phone.addEventListener("input", formatPhone);
  formatPhone();

  function phoneProblem(d) {
    if (d.length !== 9) return "Telefon raqamini to'liq kiriting: +998 dan keyin 9 ta raqam.";
    var code = d.slice(0, 2), rest = d.slice(2);
    if (PHONE_CODES.indexOf(code) === -1) {
      return "\"" + code + "\" — bunday operator kodi yo'q. Raqamning boshini tekshiring (masalan, 90, 91, 93, 94, 97, 99, 33, 88).";
    }
    if (/^(\d)\1+$/.test(rest)) {
      return "Telefon raqami haqiqiyga o'xshamaydi. O'z raqamingizni kiriting.";
    }
    return "";
  }

  function problem(step) {
    var input = inputOf(step);
    var value = input.value.trim();
    if (input === phone) {
      return phoneProblem(phoneDigits());
    }
    if (!value) return "Bu maydonni to'ldiring.";
    if (input.type === "date") {
      return input.checkValidity() ? "" : "Tug'ilgan sanani to'g'ri kiriting.";
    }
    if (value.length < (input.minLength > 0 ? input.minLength : 1)) {
      return "Kamida " + input.minLength + " ta harf kiriting.";
    }
    return "";
  }

  function showError(msg) {
    errorBox.textContent = msg;
    errorBox.hidden = !msg;
  }

  function show(i) {
    current = i;
    steps.forEach(function (s, k) { s.hidden = k !== i; });
    var last = i === steps.length - 1;
    backBtn.hidden = i === 0;
    nextBtn.hidden = last;
    submitBtn.hidden = !last;
    count.textContent = (i + 1) + " / " + steps.length;
    fill.style.width = ((i + 1) / steps.length * 100) + "%";
    var input = inputOf(steps[i]);
    input.focus();
  }

  function next() {
    var msg = problem(steps[current]);
    showError(msg);
    if (msg) { inputOf(steps[current]).focus(); return; }
    if (current < steps.length - 1) show(current + 1);
    else submit();
  }

  function submit() {
    for (var i = 0; i < steps.length; i++) {
      var msg = problem(steps[i]);
      if (msg) { show(i); showError(msg); return; }
    }
    phone.value = phoneDigits();
    form.submit();
  }

  nextBtn.addEventListener("click", next);
  backBtn.addEventListener("click", function () { showError(""); show(current - 1); });
  form.addEventListener("submit", function (e) { e.preventDefault(); submit(); });
  form.addEventListener("keydown", function (e) {
    if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); next(); }
  });

  // Server xato qaytargan bo'lsa — birinchi noto'g'ri maydondan, aks holda boshidan.
  form.noValidate = true;
  form.classList.add("wizard");
  progress.hidden = false;
  var start = 0;
  if (document.querySelector(".card .alert:not(.wizard-error)")) {
    start = steps.length - 1;
    for (var k = 0; k < steps.length; k++) { if (problem(steps[k])) { start = k; break; } }
  }
  show(start);
})();
