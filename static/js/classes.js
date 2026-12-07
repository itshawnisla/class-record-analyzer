import { api, h, load, onSubmit, percent, point, remarkClass } from "./common.js";

const list = document.getElementById("class-list");
const dialog = document.getElementById("class-dialog");

const table = (headings, rows, label) =>
  h("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": label },
    h("table", {},
      h("thead", {}, h("tr", {}, headings.map(([text, number]) => h("th", { scope: "col", class: number && "num" }, text)))),
      h("tbody", {}, rows)));

const courseCell = (item) =>
  h("td", {}, h("a", { href: `/classes/${item.id}` }, `${item.course_code} ${item.title}`),
    h("br"), h("small", {}, `${item.section}, ${item.term}`));

function instructorTable(items) {
  if (!items.length) {
    return h("p", { class: "panel" }, "You have no classes yet. Choose New class to make one, then import your scores.");
  }
  return table([["Class"], ["Code"], ["Students", true], ["Average", true], ["Failing", true]],
    items.map((item) => h("tr", {}, courseCell(item), h("td", {}, item.join_code),
      h("td", { class: "num" }, String(item.students)), h("td", { class: "num" }, percent(item.average)),
      h("td", { class: item.failed ? "num fail" : "num" }, String(item.failed)))), "Your classes");
}

function studentTable(items) {
  if (!items.length) {
    return h("p", { class: "panel" }, "You are not in a class yet. Ask your instructor for the class code and enter it above.");
  }
  return table([["Class"], ["Instructor"], ["Percentage", true], ["Grade", true], ["Remark"]],
    items.map((item) => h("tr", {}, courseCell(item), h("td", {}, item.instructor),
      h("td", { class: "num" }, percent(item.percent)), h("td", { class: "num" }, point(item.point)),
      h("td", { class: remarkClass(item.remark) },
        item.remark + (item.percent !== null && !item.complete ? " so far" : "")))), "My grades");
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
