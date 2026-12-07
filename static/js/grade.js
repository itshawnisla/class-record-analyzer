import { api, load } from "./common.js";
import { renderBreakdown } from "./breakdown.js";

const box = document.getElementById("my-grade");
box.classList.add("panel", "stack");
load(box, async () => renderBreakdown(
  await api(`/classes/${box.dataset.classId}/students/${box.dataset.studentId}`)));
document.getElementById("print").addEventListener("click", () => window.print());
