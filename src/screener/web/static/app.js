"use strict";
const root = document.documentElement;

function setTheme(value) {
    root.dataset.theme = value;
    document.querySelector("#theme").setAttribute("aria-pressed", String(value === "dark"));
}
let savedTheme;
try {
    savedTheme = localStorage.getItem("folio.theme");
} catch {}
setTheme(savedTheme || (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light"));
document.querySelector("#theme").addEventListener("click", () => {
    setTheme(root.dataset.theme === "dark" ? "light" : "dark");
    try {
        localStorage.setItem("folio.theme", root.dataset.theme);
    } catch {}
});
const form = document.querySelector("#screen");
if (form) {
    const fields = form.elements;

    function updateFields() {
        const kind = fields.kind.value;
        for (const [id, name, show] of [
                ["dob-field", "dob", kind === "Person"],
                ["gender-field", "gender", kind === "Person"],
                ["issuer-field", "issuer", kind !== "Vessel"],
            ]) {
            document.getElementById(id).hidden = !show;
            fields[name].disabled = !show;
        }
        const allowed = {
            Person: "passport",
            Organization: "registration",
            Vessel: "imo"
        } [kind];
        for (const option of fields.id_kind.options) {
            option.disabled = Boolean(option.value && option.value !== allowed);
        }
        if (fields.id_kind.selectedOptions[0]?.disabled) {
            fields.id_kind.value = "";
            fields.id_value.value = "";
        }
        document.getElementById("country-label").textContent = {
            Person: "Nationality / country",
            Vessel: "Flag state",
            Organization: "Jurisdiction / country"
        } [kind];
    }
    form.querySelectorAll("[name=kind]").forEach(el => el.addEventListener("change", updateFields));
    document.querySelectorAll(".sample").forEach(button => button.addEventListener("click", () => {
        form.reset();
        for (const field of ["dob", "gender", "country", "id_value", "id_kind", "issuer"]) fields[field].value = "";
        fields.kind.value = button.dataset.kind;
        fields.namedItem("name").value = button.dataset.name;
        updateFields();
        fields.namedItem("name").focus();
    }));
    updateFields();
}
