import { api, gradeText, h, load, onSubmit, percent, remarkClass, remarkText, toast } from "./common.js";
import { renderBreakdown } from "./breakdown.js";

const $ = (id) => document.getElementById(id);
const classId = $("class-page").dataset.classId;
const base = `/classes/${classId}`;
let detail = null;    // the class with its criteria tree
let students = [];
let criteria = [];    // the copy being edited in Setup
let editing = null;   // the assessment open in the dialog, or null for a new one

/** Every criterion that has no sub-criteria, with its full path as a label. */
function leaves(nodes, path = "") {
  return nodes.flatMap((node) => {
    const label = path ? `${path}, ${node.name}` : node.name;
    return node.children.length ? leaves(node.children, label) : [{ ...node, label }];
  });
}
const assessments = () => leaves(detail.criteria).flatMap((leaf) =>
  leaf.assessments.map((item) => ({ ...item, criterion_id: leaf.id, group: leaf.label })));

function confirmAction(text, action) {
  $("confirm-text").textContent = text;
  $("confirm-yes").textContent = action;
  const dialog = $("confirm-dialog");
  dialog.returnValue = "cancel";
  dialog.showModal();
  return new Promise((resolve) => {
    dialog.addEventListener("close", () => resolve(dialog.returnValue === "yes"), { once: true });
  });
}

// ---- Tabs ----
const tabs = [...document.querySelectorAll("[role=tab]")];
function showTab(name) {
  const chosen = tabs.find((tab) => tab.id === `tab-${name}`) ?? tabs[0];
  for (const tab of tabs) {
    const active = tab === chosen;
    tab.setAttribute("aria-selected", active);
    tab.tabIndex = active ? 0 : -1;
    $(tab.getAttribute("aria-controls")).hidden = !active;
  }
  history.replaceState(null, "", `#${chosen.id.slice(4)}`);
  if (chosen.id === "tab-stats") load($("stats"), renderStatistics);
}
tabs.forEach((tab, index) => {
  tab.addEventListener("click", () => showTab(tab.id.slice(4)));
  tab.addEventListener("keydown", (event) => {
    const move = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (!move) return;
    const next = tabs[(index + move + tabs.length) % tabs.length];
    showTab(next.id.slice(4));
    next.focus();
  });
});

// ---- Record ----
function renderRecord() {
  const items = assessments();
  if (!students.length) {
    return h("p", { class: "panel" }, "This class has no students yet. Import a scores file, add a student, or share the class code.");
  }
  const wanted = $("filter").value.trim().toLowerCase();
  const shown = students.filter((one) => `${one.name} ${one.student_no}`.toLowerCase().includes(wanted));
  if (!shown.length) return h("p", { class: "panel" }, "No student matches your search.");
  const taken = new Set(students.flatMap((one) => Object.keys(one.scores)));
  return h("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": "Class record" },
    h("table", { class: "record" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Student"),
        items.map((item) => h("th", { scope: "col", class: "num" }, item.name, h("span", { class: "max" }, `/ ${item.max_score}`))),
        h("th", { scope: "col", class: "num grade" }, "Percentage"), h("th", { scope: "col", class: "num" }, "Grade"),
        h("th", { scope: "col" }, "Remark"))),
      h("tbody", {}, shown.map((one) => h("tr", {},
        h("th", { scope: "row" }, h("button", { type: "button", class: "row-link", onclick: () => openStudent(one.id) },
          h("span", { class: "name" }, one.name), h("small", {}, one.student_no))),
        items.map((item) => {
          const score = one.scores[item.id];
          const missing = score === undefined && taken.has(String(item.id));
          return h("td", { class: missing ? "num missing" : "num", title: missing && "Missing, counted as 0" },
            score === undefined ? "–" : String(score));
        }),
        h("td", { class: "num grade" }, percent(one.percent)),
        h("td", { class: `num ${remarkClass(one.remark)}` }, gradeText(one.point, one.remark)),
        h("td", { class: remarkClass(one.remark) }, remarkText(one.remark)))))));
}

async function refresh() {
  await load($("record-table"), async () => {
    [detail, students] = await Promise.all([api(base), api(`${base}/students`)]);
    renderSetup();
    return renderRecord();
  });
}
$("filter").addEventListener("input", () => { if (detail) $("record-table").replaceChildren(renderRecord()); });

async function openStudent(id) {
  const box = $("student-detail");
  box.replaceChildren(h("p", { class: "muted" }, "Loading…"));
  if (!$("student-dialog").open) $("student-dialog").showModal();
  await load(box, async () => {
    const grade = await api(`${base}/students/${id}`);
    const saved = students.find((one) => one.id === id).scores;
    const form = h("form", { class: "stack", novalidate: true },
      h("div", { class: "score-grid" }, assessments().map((item) =>
        h("label", {}, `${item.name} / ${item.max_score}`,
          h("input", { name: item.id, type: "number", min: 0, max: item.max_score, step: "any", value: saved[item.id] })))),
      h("p", { class: "form-error", role: "alert" }),
      h("div", { class: "actions" },
        h("button", { type: "button", class: "danger", onclick: () => removeStudent(id, grade.student.name) }, "Remove from class"),
        h("button", { type: "button", onclick: () => $("student-dialog").close() }, "Close"),
        h("button", { class: "primary" }, "Save scores")));
    onSubmit(form, async (values) => {
      const scores = {};
      for (const [key, text] of Object.entries(values)) {
        // A number box reports letters as blank, which would delete the score.
        // namedItem() is needed because elements["11"] means position 11, not name "11".
        if (form.elements.namedItem(key).validity.badInput) throw new Error("Scores must be numbers.");
        scores[key] = text === "" ? null : Number(text);
      }
      await api(`${base}/students/${id}`, { method: "PUT", body: { scores } });
      await refresh();
      await openStudent(id);
      toast("Scores saved and grades recomputed");
    });
    return [h("div", {}, h("h2", {}, grade.student.name), h("p", { class: "muted" }, grade.student.student_no)),
      ...renderBreakdown(grade), h("h2", {}, "Edit scores"), form];
  });
}

async function removeStudent(id, name) {
  if (!await confirmAction(`Remove ${name} from this class? Their scores in this class will be deleted.`, "Remove student")) return;
  try {
    await api(`${base}/students/${id}`, { method: "DELETE" });
    $("student-dialog").close();
    await refresh();
    toast(`${name} was removed`);
  } catch (problem) {
    toast(problem.message);
  }
}

$("add-student").addEventListener("click", () => $("add-dialog").showModal());
onSubmit($("add-form"), async (values, form) => {
  const added = await api(`${base}/students`, { method: "POST", body: values });
  form.reset();
  $("add-dialog").close();
  await refresh();
  toast(`${added.student.name} was added`);
});

// ---- Import ----
function renderRun(run) {
  return [
    h("h2", {}, run.status === "done" ? "Import finished" : "Import stopped"),
    run.error ? h("p", { class: "form-error" }, run.error) : null,
    h("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": "Import stages" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Stage"), h("th", { scope: "col" }, "Status"),
        h("th", { scope: "col", class: "num" }, "In"), h("th", { scope: "col", class: "num" }, "Out"))),
      h("tbody", {}, run.stages.map((stage) => h("tr", {}, h("th", { scope: "row" }, stage.name),
        h("td", { class: stage.status === "failed" ? "fail" : "" }, stage.status),
        h("td", { class: "num" }, String(stage.records_in)), h("td", { class: "num" }, String(stage.records_out))))))),
    run.rejected.length ? h("div", {}, h("h3", {}, `Skipped rows: ${run.rejected.length}`),
      h("ul", {}, run.rejected.map((row) => h("li", {}, `Line ${row.row_number}, ${row.student_no || "no number"}: ${row.reason}`)))) : null,
    h("p", {}, h("a", { href: "/pipeline" }, "See this run on the Pipeline page")),
  ].filter(Boolean);
}
onSubmit($("import-form"), async (_values, form) => {
  if (!form.elements.file.files.length) throw new Error("Choose a CSV or Excel file first.");
  $("import-result").replaceChildren(h("h2", {}, "Importing…"));
  try {
    const run = await api(`${base}/imports`, { method: "POST", body: new FormData(form) });
    $("import-result").replaceChildren(...renderRun(run));
    await refresh();
  } catch (problem) {
    $("import-result").replaceChildren(...(problem.data?.run ? renderRun(problem.data.run) : [h("h2", {}, "Nothing was imported")]));
    throw problem;
  }
});

// ---- Statistics ----
async function renderStatistics() {
  const stats = await api(`${base}/statistics`);
  if (!stats.graded) return h("p", { class: "panel" }, "Statistics appear after scores are imported.");
  const figure = (label, value) => h("div", {}, h("dt", {}, label), h("dd", {}, value));
  const status = h("p", { class: "muted" }, "Loading chart…");
  const image = h("img", { src: `/api${base}/chart?${Date.now()}`, width: 640, height: 300,
    alt: "Bar chart of the number of students per final grade. The same numbers are in the table below." });
  image.addEventListener("load", () => status.remove());
  image.addEventListener("error", () => {
    image.remove();
    status.textContent = "The chart service is not available right now. The table below has the same numbers.";
  });
  return [
    h("dl", { class: "figures" }, figure("Class average", percent(stats.mean)), figure("Median", percent(stats.median)),
      figure("Standard deviation", stats.std_dev.toFixed(2)), figure("Highest", percent(stats.highest)),
      figure("Lowest", percent(stats.lowest)), figure("Passing", `${stats.passed} of ${stats.graded}`), figure("Incomplete (INC)", String(stats.incomplete))),
    h("figure", { class: "chart" }, h("h2", {}, "Students per final grade"), status, image),
    h("div", { class: "table-wrap", tabindex: "0", role: "region", "aria-label": "Students per final grade" }, h("table", {},
      h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Grade"), stats.distribution.map((row) => h("th", { scope: "col", class: "num" }, row.point)))),
      h("tbody", {}, h("tr", {}, h("th", { scope: "row" }, "Students"), stats.distribution.map((row) => h("td", { class: "num" }, String(row.count))))))),
  ];
}

// ---- Setup ----
const sum = (nodes) => Math.round(nodes.reduce((total, node) => total + (Number(node.weight) || 0), 0) * 1000) / 1000;

function criteriaGroup(nodes, depth) {
  const total = h("p", { class: "total" });
  const showTotal = () => {
    total.textContent = `Total: ${sum(nodes)}%`;
    total.classList.toggle("fail", sum(nodes) !== 100);
  };
  showTotal();
  return h("div", { class: depth > 1 ? "criterion-children" : "" }, nodes.map((node, index) => h("div", {},
    h("div", { class: "criterion" },
      h("input", { "aria-label": "Criterion name", value: node.name, maxlength: 40, oninput: (event) => { node.name = event.target.value; } }),
      h("input", { "aria-label": `Weight of ${node.name || "criterion"} in percent`, type: "number", min: 0, max: 100, step: "any", value: node.weight,
        oninput: (event) => { node.weight = event.target.value; showTotal(); } }),
      h("div", { class: "criterion-tools" },
        depth < 3 && !node.assessments.length
          ? h("button", { type: "button", class: "quiet", "aria-label": `Add a sub-criterion under ${node.name}`,
            onclick: () => { node.children.push({ name: "", weight: "", children: [], assessments: [] }); drawCriteria(); } }, "Add sub") : null,
        h("button", { type: "button", class: "quiet", "aria-label": `Remove ${node.name || "criterion"}`,
          onclick: () => { nodes.splice(index, 1); drawCriteria(); } }, "Remove"))),
    node.children.length ? criteriaGroup(node.children, depth + 1) : null)), total);
}
const drawCriteria = () => $("criteria").replaceChildren(criteriaGroup(criteria, 1));

function renderSetup() {
  criteria = structuredClone(detail.criteria);
  drawCriteria();
  const items = assessments();
  $("assessments").replaceChildren(...(items.length ? items.map((item) => h("div", { class: "assessment" },
    h("div", {}, `${item.name} / ${item.max_score}`, h("small", {}, item.group)),
    h("div", {}, h("button", { type: "button", class: "quiet", "aria-label": `Edit ${item.name}`, onclick: () => openAssessment(item) }, "Edit"),
      h("button", { type: "button", class: "quiet", "aria-label": `Delete ${item.name}`, onclick: () => deleteAssessment(item) }, "Delete"))))
    : [h("p", { class: "muted" }, "No assessments yet. Add one before importing scores.")]));
  const form = $("class-form");
  for (const name of ["course_code", "section", "title", "term", "transmutation"]) form.elements[name].value = detail[name];
  $("class-title").textContent = `${detail.course_code} ${detail.title}`;
  $("class-sub").textContent = `${detail.section}, ${detail.term}`;
}

$("add-criterion").addEventListener("click", () => {
  criteria.push({ name: "", weight: "", children: [], assessments: [] });
  drawCriteria();
});
const toPayload = (nodes) => nodes.map((node) => ({
  id: node.id, name: node.name, weight: Number(node.weight), children: toPayload(node.children),
}));
onSubmit($("criteria-form"), async () => {
  await api(`${base}/criteria`, { method: "PUT", body: { criteria: toPayload(criteria) } });
  await refresh();
  toast("Criteria saved and grades recomputed");
});

function openAssessment(item) {
  editing = item;
  const form = $("assessment-form");
  form.elements.criterion_id.replaceChildren(...leaves(detail.criteria).map((leaf) => h("option", { value: leaf.id }, leaf.label)));
  form.reset();
  form.querySelector(".form-error").textContent = "";
  $("assessment-title").textContent = item ? `Edit ${item.name}` : "Add assessment";
  if (item) for (const name of ["name", "max_score", "criterion_id"]) form.elements[name].value = item[name];
  $("assessment-dialog").showModal();
}
$("add-assessment").addEventListener("click", () => openAssessment(null));
onSubmit($("assessment-form"), async (values) => {
  const body = { name: values.name, max_score: Number(values.max_score), criterion_id: Number(values.criterion_id) };
  if (editing) await api(`/assessments/${editing.id}`, { method: "PUT", body });
  else await api(`${base}/assessments`, { method: "POST", body });
  $("assessment-dialog").close();
  await refresh();
  toast("Assessment saved");
});
async function deleteAssessment(item) {
  if (!await confirmAction(`Delete ${item.name}? Every score in it will be deleted.`, "Delete assessment")) return;
  try {
    await api(`/assessments/${item.id}`, { method: "DELETE" });
    await refresh();
    toast(`${item.name} was deleted`);
  } catch (problem) {
    toast(problem.message);
  }
}

onSubmit($("class-form"), async (values) => {
  await api(base, { method: "PUT", body: values });
  await refresh();
  toast("Class details saved");
});
$("delete-class").addEventListener("click", async () => {
  if (!await confirmAction(`Delete ${detail.course_code} ${detail.section}? Its scores, grades and import history will be deleted.`, "Delete class")) return;
  try {
    await api(base, { method: "DELETE" });
    location.href = "/classes";
  } catch (problem) {
    toast(problem.message);
  }
});

await refresh();
showTab(location.hash.slice(1) || "record");
