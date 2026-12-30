// HTMX conserva el #draft anterior en la configuración de esta petición.
// Los identificadores de parámetros incluyen la operación, no su posición.
document.addEventListener("htmx:afterSwap", (event) => {
  const draft = event.target;
  const request = event.detail.requestConfig;
  if (draft.id !== "draft" || request?.target.id !== "draft") return;

  const fields = ".proceso-grid :is(input:not([type=hidden]), textarea, select)[id]";
  for (const previous of request.target.querySelectorAll(fields)) {
    if (previous.form === request.elt) continue;
    const field = document.getElementById(previous.id);
    if (!field || !draft.contains(field) || field.form.action !== previous.form.action) continue;

    if (field.type === "checkbox") field.checked = previous.checked;
    else field.value = previous.value;
    if (previous.closest("details")?.open) field.closest("details").open = true;
  }
});

document.addEventListener("htmx:afterSettle", (event) => {
  const draft = event.target;
  if (draft.id !== "draft") return;
  const error = draft.querySelector('[aria-invalid="true"]');
  const added = event.detail.requestConfig?.elt?.id === "nuevo-paso";
  const field = error || (added && draft.querySelector("#id_descripcion"));
  if (!field) return;
  field.focus({ preventScroll: true });
  if (error) {
    field.scrollIntoView({ block: "center" });
    return;
  }

  // Dejar la idea sobre el recuadro; en pantallas muy bajas priorizar el cursor.
  const ideas = draft.querySelectorAll(".operacion .idea");
  const idea = ideas[ideas.length - 1];
  idea?.scrollIntoView({ block: "start" });
  field.scrollIntoView({ block: "nearest" });
});
