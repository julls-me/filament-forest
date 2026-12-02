// shows the value of the bar under the pointer, finger or keyboard focus
for (const col of document.querySelectorAll(".col")) {
  const show = () => { document.getElementById("tip").textContent = col.dataset.tip; };
  col.addEventListener("pointerenter", show);
  col.addEventListener("focus", show);
  col.addEventListener("click", show);
}
