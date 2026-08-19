// Wishlist "Add a set" is a plain form POST + full page reload, so there
// was no feedback between clicking and the page actually navigating -
// looked like a freeze while Rebrickable/DB work happened server-side.
document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("wish-add-form");
  const button = document.getElementById("wish-add-button");
  const input = document.getElementById("set");

  if (!form || !button || !input) {
    return;
  }

  form.addEventListener("submit", () => {
    if (input.value.trim() === "") {
      return;
    }

    button.disabled = true;
    button.innerHTML = '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span> Adding...';
  });
});
