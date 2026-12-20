// Shows how a grade was computed. Used by the student page and the instructor dialog.
import { gradeText, h, percent, remarkClass, remarkText } from "./common.js";

function step(part) {
  const value = part.percent === null ? "Not graded yet" : percent(part.percent);
  return h("div", { class: "step" },
    h("div", { class: "step-head" },
      h("span", {}, part.name, h("span", {}, ` ${part.weight}%`)), h("span", {}, value)),
    part.items.length
      ? h("ul", { class: "items" }, part.items.map((item) => h("li", {}, `${item.name}: `,
        item.score === null
          ? h("strong", { class: "fail" }, `missing, counted as 0 / ${item.max_score}`)
          : h("strong", {}, `${item.score} / ${item.max_score}`))))
      : null,
    part.formula ? h("p", { class: "formula" }, `${part.formula} = ${percent(part.percent)}`) : null,
    part.children.map(step)); // a criterion can contain criteria
}

export function renderBreakdown(grade) {
  const root = grade.breakdown;
  const summary = h("div", { class: "result" },
    h("span", { class: `point ${grade.remark === "Incomplete" ? "inc" : ""}` }, gradeText(grade.point, grade.remark)),
    h("span", {}, percent(grade.percent)),
    h("span", { class: remarkClass(grade.remark) }, remarkText(grade.remark)));
  if (grade.percent === null) {
    return [summary, h("p", { class: "note" }, "No scores have been recorded in this class yet.")];
  }
  return [
    summary,
    grade.remark === "Incomplete" && grade.missing.length ? h("p", { class: "note inc-note" },
      `Incomplete (INC). Missing: ${grade.missing.join(", ")}. The work submitted so far is passing (class standing ${percent(grade.standing)}). `
      + `If the missing work is never submitted it counts as 0, which gives ${percent(grade.percent)}.`) : null,
    grade.remark === "Incomplete" && !grade.missing.length ? h("p", { class: "note inc-note" },
      `Incomplete (INC). Not yet given: ${(grade.pending ?? []).join(", ")}. The work so far is passing; `
      + "the final grade is given once every requirement is done.") : null,
    grade.complete ? null : h("p", { class: "note" },
      "This is a partial grade. Assessments that nobody has taken yet are left out, and the remaining weights are scaled up."),
    h("div", { class: "steps" }, root.children.map(step),
      h("div", { class: "step" },
        h("div", { class: "step-head" }, h("span", {}, "Final percentage"), h("span", {}, percent(grade.percent))),
        h("p", { class: "formula" }, `${root.formula} = ${percent(grade.percent)}`))),
  ].filter(Boolean);
}
