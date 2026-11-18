// Small progressive enhancements. Every page also works without JavaScript.
(function () {
  "use strict";
  function fmt(n) { return n.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ",") + " VND"; }

  // Running total of the selected fines (UC014 screen 7, UC015 screen 8)
  ["payform", "cashform"].forEach(function (id) {
    var form = document.getElementById(id);
    if (!form) return;
    var total = document.getElementById("total");
    function update() {
      var sum = 0;
      form.querySelectorAll("input[name=fine_id]:checked").forEach(function (c) { sum += +c.dataset.amount; });
      if (total) total.textContent = fmt(sum);
    }
    form.addEventListener("change", update);
  });

  // Kiosk: visible countdown (BR9). The server enforces the timeout as well.
  var body = document.body;
  if (body.classList.contains("kiosk")) {
    var limit = +body.dataset.timeout || 60, left = limit, el = document.getElementById("countdown");
    var active = body.dataset.active === "1";
    function reset() { left = limit; if (el) el.textContent = left; }
    ["keydown", "click", "touchstart", "input"].forEach(function (e) { document.addEventListener(e, reset); });
    if (active) {
      setInterval(function () {
        left -= 1;
        if (el) el.textContent = Math.max(left, 0);
        if (left <= 0) window.location = body.dataset.timeoutUrl;
      }, 1000);
    }
    // On-screen PIN keypad
    var pin = document.getElementById("pin");
    document.querySelectorAll(".key").forEach(function (k) {
      k.addEventListener("click", function () {
        var v = k.dataset.key;
        if (v === "⌫") pin.value = pin.value.slice(0, -1);
        else if (v === "OK") document.getElementById("pinform").submit();
        else if (pin.value.length < 6) pin.value += v;
      });
    });
    // Back to the start screen after the slip is shown
    var done = document.getElementById("done-link");
    if (done) setTimeout(function () { window.location = done.href; }, (+done.dataset.auto || 10) * 1000);
  }
})();
