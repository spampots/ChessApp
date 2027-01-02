// Starts the site, or says so if this browser can't run it.
const message = document.querySelector("#loading");
try {
  const { start } = await import("./site.js");
  start();
  message.remove();
} catch (error) {
  console.error(error);
  message.classList.add("error");
  message.textContent = typeof WebAssembly === "object"
    ? `The page could not start (${error.message}). Reloading it may help.`
    : "This browser can't run the chess engine, because it has no WebAssembly. Any current browser can.";
}
