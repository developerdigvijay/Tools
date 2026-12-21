"use strict";

function stamp(ms) {
  const pad = (value, digits = 2) => String(Math.floor(value)).padStart(digits, "0");
  return [pad(ms / 3600000), pad((ms / 60000) % 60), pad((ms / 1000) % 60)].join(":")
    + "," + pad(ms % 1000, 3);
}

function exportText(result, text, format) {
  if (!text.trim()) throw new Error("Enter some transcript text first.");
  if (format === "txt") return text;
  const lines = text.trim().split(/\r?\n/);
  if (lines.length !== result.segments.length || lines.some(line => !line.trim())) {
    throw new Error("Restore one nonempty line per original segment or download TXT.");
  }
  const segments = result.segments.map((s, i) => ({ ...s, text: lines[i].trim() }));
  if (format === "json") {
    return JSON.stringify({language: result.language, model: result.model, text, segments}, null, 2);
  }
  return segments.map((s, i) =>
    [i + 1, stamp(s.start_ms) + " --> " + stamp(s.end_ms), s.text].join("\n")
  ).join("\n\n") + "\n";
}

if (typeof module !== "undefined") module.exports = { stamp, exportText };
