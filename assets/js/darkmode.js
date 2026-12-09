// The initial theme is applied by an inline script in <head> (before first paint).
// This file wires up the toggle and follows OS changes when no choice is saved.
const toggle = document.getElementById("btnSwitch");
const root = document.documentElement.classList;
const query = window.matchMedia("(prefers-color-scheme: dark)");

const savedTheme = () => {
  try {
    return localStorage.getItem("theme");
  } catch (e) {
    return null;
  }
};

const setDarkMode = (active) => {
  root.toggle("dark", active);
  if (toggle) toggle.checked = active;
};

if (toggle) {
  setDarkMode(root.contains("dark"));
  toggle.addEventListener("change", () => {
    setDarkMode(toggle.checked);
    try {
      localStorage.setItem("theme", toggle.checked ? "dark" : "light");
    } catch (e) {}
  });
}

// Follow the OS setting only while the visitor hasn't picked a theme themselves.
query.addEventListener("change", (e) => {
  if (!savedTheme()) setDarkMode(e.matches);
});
