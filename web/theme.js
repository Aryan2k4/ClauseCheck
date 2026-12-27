// Apply a saved preference before the first paint.
try {
  if (localStorage.getItem("cc-appearance") === "dark")
    document.documentElement.dataset.theme = "dark";
} catch {
  /* Use the default if storage is unavailable. */
}
