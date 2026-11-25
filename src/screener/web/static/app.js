"use strict";

const root = document.documentElement;
const theme = document.querySelector("#theme");
let preference;
try { preference = localStorage.getItem("folio.theme"); } catch {}
function applyTheme(dark) {
  root.dataset.theme = dark ? "dark" : "light";
  theme.setAttribute("aria-pressed", String(dark));
}
applyTheme(preference ? preference === "dark" : matchMedia("(prefers-color-scheme: dark)").matches);
theme.hidden = false;
theme.addEventListener("click", () => {
  applyTheme(root.dataset.theme !== "dark");
  try { localStorage.setItem("folio.theme", root.dataset.theme); } catch {}
});

const form = document.querySelector("#screen");
if (form) {
  const types = {
    Person: ["Nationality", "Passport number"],
    Organization: ["Jurisdiction", "Registration number"],
    Vessel: ["Flag state", "IMO number"],
  };
  function updateForm() {
    const kind = form.elements.kind.value;
    if (!types[kind]) return;
    for (const [id, visible] of [
      ["dob", kind === "Person"], ["gender", kind === "Person"], ["issuer", kind !== "Vessel" && Boolean(form.elements.id_value.value || form.elements.issuer.value)],
    ]) {
      const field = form.elements[id];
      const show = visible || field.getAttribute("aria-invalid") === "true";
      document.getElementById("group-" + id).hidden = !show;
      field.disabled = !show;
    }
    const [country, number] = types[kind];
    document.querySelector("#country-label").textContent = country;
    document.querySelector("#id_value-label").textContent = number;
    document.querySelector("#id_value-hint").textContent = kind === "Vessel"
      ? "Enter all seven digits, including the check digit."
      : "Use the number on the document.";
  }
  form.elements.id_value.addEventListener("input", updateForm);
  form.querySelectorAll("input[name=kind]").forEach(radio => radio.addEventListener("change", () => {
    form.elements.id_value.value = "";
    form.elements.issuer.value = "";
    updateForm();
  }));
  updateForm();
}
document.querySelector("#error-summary")?.focus();

const progress = document.querySelector("#batch-progress");
if (progress) {
  async function updateProgress() {
    try {
      const response = await fetch("/api/v1/batches/" + progress.dataset.job);
      if (response.ok) {
        const state = await response.json();
        progress.value = state.done;
        document.querySelector("#job-state").textContent = state.status[0].toUpperCase() + state.status.slice(1);
        document.querySelector("#processed").textContent = state.done;
        if (state.status === "completed" || state.status === "failed") {
          location.reload();
          return;
        }
      }
    } catch { /* A temporary disconnect can recover on the next poll. */ }
    window.setTimeout(updateProgress, 1000);
  }
  updateProgress();
}

const policyAppetite = document.querySelector("#policy-appetite");
policyAppetite?.addEventListener("change", () => {
  const thresholds = policyAppetite.selectedOptions[0].dataset;
  for (const kind of ["Person", "Organization", "Vessel"]) {
    document.querySelector("#policy-"+kind).value = thresholds[kind.toLowerCase()];
  }
});
