import { api, gradeText, h, load, onSubmit, percent, remarkClass, remarkText } from "./common.js";

const list = document.getElementById("class-list");
const dialog = document.getElementById("class-dialog");

// On a phone the "cards" table shows each row as a card, using data-label as the heading of each cell.
const table = (headings, rows, label) =>
  h("div", { class: "table-wrap cards", tabindex: "0", role: "region", "aria-label": label },
    h("table", {},
      h("thead", {}, h("tr", {}, headings.map(([text, number]) => h("th", { scope: "col", class: number && "num" }, text)))),
      h("tbody", {}, rows)));

const cell = (label, className, text) => h("td", { class: className, "data-label": label }, text);

const courseCell = (item) =>
  h("td", { class: "course" }, h("a", { href: `/classes/${item.id}` }, `${item.course_code} ${item.title}`),
    h("br"), h("small", {}, `${item.section}, ${item.term}`));

function instructorTable(items) {
  if (!items.length) {
    return h("p", { class: "panel" }, "You have no classes yet. Choose New class to make one, then import your scores.");
  }
  return table([["Class"], ["Code"], ["Students", true], ["Average", true], ["Failing", true], ["INC", true]],
    items.map((item) => h("tr", {}, courseCell(item), cell("Code", undefined, item.join_code),
      cell("Students", "num", String(item.students)), cell("Average", "num", percent(item.average)),
      cell("Failing", item.failed ? "num fail" : "num", String(item.failed)),
      cell("INC", item.incomplete ? "num inc" : "num", String(item.incomplete)))), "Your classes");
}

function studentTable(items) {
  if (!items.length) {
    return h("p", { class: "panel" }, "You are not in a class yet. Ask your instructor for the class code and enter it above.");
  }
  // Finished grades and INC grades are counted; the rest are still in progress.
  const graded = items.filter((item) => item.point !== null && (item.complete || item.remark === "Incomplete"));
  const passed = graded.filter((item) => item.remark === "Passed").length;
  const incomplete = graded.filter((item) => item.remark === "Incomplete").length;
  const summary = h("dl", { class: "figures" },
    h("div", {}, h("dt", {}, "Classes"), h("dd", {}, String(items.length))),
    h("div", {}, h("dt", {}, "Passed"), h("dd", { class: "pass" }, String(passed))),
    h("div", {}, h("dt", {}, "Failed"), h("dd", { class: graded.length - passed - incomplete ? "fail" : undefined }, String(graded.length - passed - incomplete))),
    h("div", {}, h("dt", {}, "INC"), h("dd", { class: incomplete ? "inc" : undefined }, String(incomplete))),
    h("div", {}, h("dt", {}, "Still in progress"), h("dd", {}, String(items.length - graded.length))));
  return [summary, table([["Class"], ["Instructor"], ["Percentage", true], ["Grade", true], ["Remark"]],
    items.map((item) => h("tr", {}, courseCell(item), cell("Instructor", undefined, item.instructor),
      cell("Percentage", "num", percent(item.percent)), cell("Grade", "num", gradeText(item.point, item.remark)),
      cell("Remark", remarkClass(item.remark),
        remarkText(item.remark) + (item.percent !== null && !item.complete && item.remark !== "Incomplete" ? " so far" : "")))), "My grades")];
}

load(list, async () => (dialog ? instructorTable : studentTable)(await api("/classes")));

if (dialog) {
  document.getElementById("new-class").addEventListener("click", () => dialog.showModal());
  onSubmit(document.getElementById("class-form"), async (values) => {
    const created = await api("/classes", { method: "POST", body: values });
    location.href = `/classes/${created.id}#import`;
  });
} else {
  onSubmit(document.getElementById("join-form"), async (values) => {
    const joined = await api("/enrollments", { method: "POST", body: values });
    location.href = `/classes/${joined.class_id}`;
  });
}
