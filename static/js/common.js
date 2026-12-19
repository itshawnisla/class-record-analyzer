// Helpers shared by every page.

/** Call our REST API. Throws an Error with the server's message when it fails. */
export async function api(path, { method = "GET", body } = {}) {
  const options = { method, headers: {} };
  if (body instanceof FormData) {
    options.body = body;
  } else if (body !== undefined) {
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(body);
  }
  let response;
  try {
    response = await fetch(`/api${path}`, options);
  } catch {
    throw new Error("Cannot reach the server. Check your connection and try again.");
  }
  if (response.status === 204) return null;
  const data = await response.json().catch(() => ({ error: "The server sent an unreadable answer." }));
  if (!response.ok) {
    if (response.status === 401 && path !== "/session") location.href = "/";
    throw Object.assign(new Error(data.error), { data });
  }
  return data;
}

/** Build an element. Text is always added as text, never as HTML. */
export function h(tag, props = {}, ...children) {
  const element = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (value === undefined || value === null || value === false) continue;
    if (key.startsWith("on")) element.addEventListener(key.slice(2), value);
    else element.setAttribute(key, value === true ? "" : value);
  }
  element.append(...children.flat().filter((child) => child !== null && child !== undefined));
  return element;
}

/** Run a form: disables the button while saving and shows errors inside the form. */
export function onSubmit(form, handler) {
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const error = form.querySelector(".form-error");
    const button = form.querySelector("button.primary, button:not([type=button])");
    error.textContent = "";
    button.disabled = true;
    try {
      await handler(Object.fromEntries(new FormData(form)), form);
    } catch (problem) {
      error.textContent = problem.message;
      error.scrollIntoView({ block: "nearest" });
    } finally {
      button.disabled = false;
    }
  });
}

/** Replace a loading message with content, or with the error and a retry button. */
export async function load(container, render) {
  container.setAttribute("aria-busy", "true");
  try {
    container.replaceChildren(...[await render()].flat());
  } catch (problem) {
    container.replaceChildren(
      h("p", { class: "form-error", role: "alert" }, problem.message),
      h("button", { type: "button", onclick: () => load(container, render) }, "Try again"),
    );
  } finally {
    container.removeAttribute("aria-busy");
  }
}

let toastTimer;
export function toast(message) {
  const box = document.getElementById("toast");
  box.textContent = message;
  if (box.matches(":popover-open")) box.hidePopover();
  box.showPopover(); // a popover can appear above an open dialog
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { box.hidePopover(); box.textContent = ""; }, 4000);
}

export const point = (value) => (value === null ? "–" : value.toFixed(2));
// The tiny amount makes toFixed() round 0.005 up, the same as the server.
export const percent = (value) => (value === null ? "–" : `${(value + 1e-9).toFixed(2)}%`);
export const remarkClass = (remark) => ({ Passed: "pass", Failed: "fail", Incomplete: "inc" })[remark] ?? "muted";
/** The grade column: INC for an incomplete grade, otherwise the point grade. */
export const gradeText = (value, remark) => (remark === "Incomplete" ? "INC" : point(value));
export const remarkText = (remark) => (remark === "Incomplete" ? "INC (Incomplete)" : remark);

document.querySelectorAll("dialog [data-close]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});
document.getElementById("sign-out")?.addEventListener("click", async () => {
  try {
    await api("/session", { method: "DELETE" });
    location.href = "/";
  } catch (problem) {
    toast(problem.message);
  }
});
