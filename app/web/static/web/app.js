// trace: NFR-US-09, NFR-US-10, NFR-US-05, NFR-SC-09
// Minimal script: confirmation before irreversible operations (MSG-01) and blocking repeated submission of the
// same form while it is being processed (UI-15). The server also rejects a second submission of a form.
// The warning before the screen login state ends (NFR-US-05, JIS X 8341-3 2.2.1) is the second part below.
(function () {
  "use strict";
  document.addEventListener("submit", function (event) {
    var form = event.target;
    if (form.hasAttribute("data-session-extend")) {
      return;
    }
    var message = form.getAttribute("data-confirm");
    if (message && !window.confirm(message)) {
      event.preventDefault();
      return;
    }
    if ((form.getAttribute("method") || "get").toLowerCase() !== "post") {
      return;
    }
    if (form.getAttribute("data-submitted") === "1") {
      event.preventDefault();
      return;
    }
    form.setAttribute("data-submitted", "1");
    window.setTimeout(function () {
      var buttons = form.querySelectorAll("button[type=submit]");
      for (var i = 0; i < buttons.length; i += 1) { buttons[i].disabled = true; }
    }, 0);
  });
  window.addEventListener("pageshow", function () {
    var forms = document.querySelectorAll("form[data-submitted]");
    for (var i = 0; i < forms.length; i += 1) {
      forms[i].removeAttribute("data-submitted");
      var buttons = forms[i].querySelectorAll("button[type=submit]");
      for (var j = 0; j < buttons.length; j += 1) { buttons[j].disabled = false; }
    }
  });
})();

// trace: NFR-US-05, NFR-SC-09
// Warning before the screen login state ends after 30 minutes without operation (CMN-10, NFR-SC-09) with an
// explicit extension (JIS X 8341-3 2.2.1): shown 2 minutes before the limit. The login state is extended only when
// the user presses 「ログインを延長する」; nothing is sent automatically. A login state that has already ended is not
// revived: the form is then submitted normally and the server leads to SCR-004 (CMN-10).
(function () {
  "use strict";
  var box = document.getElementById("mc-session-warning");
  if (!box || !window.fetch || !window.FormData) {
    return;
  }
  var limit = Number(box.getAttribute("data-limit-seconds")) * 1000;
  var lead = Number(box.getAttribute("data-warning-seconds")) * 1000;
  var form = box.querySelector("form[data-session-extend]");
  var message = document.getElementById("mc-session-warning-message");
  var status = document.getElementById("mc-session-status");
  if (!(limit > 0) || !(lead > 0) || !form || !message || !status) {
    return;
  }
  var minutes = Math.round(limit / 60000);
  var deadline = Date.now() + limit;
  var shown = false;
  var expired = false;
  var sending = false;
  var returnFocus = null;

  function clockText(ms) {
    var at = new Date(ms);
    var m = at.getMinutes();
    return at.getHours() + "時" + (m < 10 ? "0" : "") + m + "分";
  }

  function show() {
    shown = true;
    returnFocus = document.activeElement;
    status.textContent = "";
    box.hidden = false;
    message.textContent = "このまま操作がないと、" + clockText(deadline) + "ごろにログインが切れます（" + minutes +
      "分間操作がないとログインが切れます）。続けて利用する場合は「ログインを延長する」を押してください。";
    box.focus();
  }

  function expire() {
    expired = true;
    shown = true;
    form.hidden = true;
    box.hidden = false;
    message.textContent = minutes + "分間操作がなかったため、ログインが切れました。ログインが必要な操作をすると、" +
      "ログイン画面へ移動します。";
  }

  function extended() {
    deadline = Date.now() + limit;
    shown = false;
    box.hidden = true;
    status.textContent = "ログインを延長しました。";
    if (returnFocus && returnFocus !== document.body && document.body.contains(returnFocus)) {
      returnFocus.focus();
    }
    returnFocus = null;
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    if (sending || expired) {
      return;
    }
    sending = true;
    window.fetch(form.action, {
      method: "POST",
      body: new window.FormData(form),
      credentials: "same-origin",
      redirect: "manual",
      headers: { "X-MC-Session-Extend": "1" }
    }).then(function (response) {
      sending = false;
      if (response.status === 204) {
        extended();
        return;
      }
      // the login state has ended or the request was rejected: the usual answer of the server (SCR-004 etc.)
      form.submit();
    }, function () {
      sending = false;
      message.textContent = "通信できなかったため、延長できませんでした。もう一度「ログインを延長する」を押してください。";
    });
  });

  window.setInterval(function () {
    var now = Date.now();
    if (now >= deadline) {
      if (!expired) {
        expire();
      }
    } else if (!shown && now >= deadline - lead) {
      show();
    }
  }, 1000);
})();
