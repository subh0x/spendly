// main.js — global JavaScript loaded on every page.

// Stop double submits: a double-click or Enter+click on a POST form would
// otherwise send it twice (e.g. adding the same expense twice). The `submit`
// event only fires once the browser's own validation passes, so a form with
// errors stays usable.
document.addEventListener("submit", function (event) {
  var form = event.target;
  if (form.method.toLowerCase() !== "post") return;
  if (form.dataset.submitting) {
    event.preventDefault();
    return;
  }
  form.dataset.submitting = "true";
  form.querySelectorAll("button[type=submit]").forEach(function (button) {
    button.disabled = true;
  });
});

// Coming back with the Back button can restore the page from cache with the
// buttons still disabled, so unlock the forms again.
window.addEventListener("pageshow", function (event) {
  if (!event.persisted) return;
  document.querySelectorAll("form[data-submitting]").forEach(function (form) {
    delete form.dataset.submitting;
    form.querySelectorAll("button[type=submit]").forEach(function (button) {
      button.disabled = false;
    });
  });
});
