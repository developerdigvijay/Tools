"use strict";
const id = name => document.getElementById(name);
const buttons = document.querySelectorAll("[data-format]");
const form = id("form");
const file = id("file");
const editor = id("editor");
let result;
let busy = false;

function statusText(message, error = false) {
  id("status").textContent = message;
  id("status").classList.toggle("error", error);
}

function selection() {
  const chosen = file.files[0];
  id("chosen").textContent = chosen ? chosen.name : "Drop a file or browse";
  statusText(chosen ? "Ready to transcribe." : "Choose a recording to begin.");
}
file.onchange = selection;
id("drop").ondragover = event => {
  event.preventDefault();
  if (!busy) id("drop").classList.add("over");
};
id("drop").ondragleave = () => id("drop").classList.remove("over");
id("drop").ondrop = event => {
  event.preventDefault();
  id("drop").classList.remove("over");
  if (busy) return;
  if (event.dataTransfer.files.length !== 1) return statusText("Drop one recording at a time.", true);
  file.files = event.dataTransfer.files;
  selection();
};

id("model").onchange = () => {
  const model = id("model").value;
  id("advice").classList.toggle("warning", model === "medium");
  id("advice").textContent = {
    tiny: "Fastest option for a rough draft.",
    base: "Recommended for a 4 GB graphics card.",
    small: "Uses more memory and may improve accuracy.",
    medium: "May exceed 4 GB of VRAM. Auto mode uses the slower CPU."
  }[model];
};
id("model").onchange();

form.onsubmit = async event => {
  event.preventDefault();
  if (busy) return;
  if (result && editor.value !== result.transcript &&
      !confirm("Replace your unsaved edits when the new transcript is ready?")) return;
  const body = new FormData(form);
  busy = true;
  id("submit").textContent = "Processing…";
  for (const field of form.elements) field.disabled = true;
  editor.disabled = true;
  id("progress").hidden = false;
  statusText("Processing locally. Model loading and transcription may take several minutes.");
  try {
    const response = await fetch(form.action, { method: "POST", body });
    if (!response.headers.get("content-type")?.includes("application/json")) {
      throw new Error("The server could not process this request. Check the local terminal.");
    }
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Transcription failed.");
    result = data;
    editor.value = data.transcript;
    id("count").textContent = data.segments.length === 1 ? "1 segment" : data.segments.length + " segments";
    statusText("Ready to edit · " + data.language + " · " + data.device.toUpperCase());
    for (const button of buttons) button.disabled = false;
  } catch (error) {
    statusText(error.message, true);
  } finally {
    busy = false;
    id("submit").textContent = "Transcribe";
    for (const field of form.elements) field.disabled = false;
    editor.disabled = !result;
    id("progress").hidden = true;
  }
};

for (const button of buttons) {
  button.onclick = () => {
    const format = button.dataset.format;
    try {
      const content = exportText(result, editor.value, format);
      const blob = new Blob([content], { type: "application/octet-stream" });
      const link = document.createElement("a");
      link.download = result.filename.replace(/\.txt$/, "." + format);
      link.href = URL.createObjectURL(blob);
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 10000);
      statusText(format.toUpperCase() + " download requested.");
    } catch (error) {
      statusText(error.message, true);
    }
  };
}
