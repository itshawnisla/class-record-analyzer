import { api, onSubmit } from "./common.js";

const login = document.getElementById("login-form");
const register = document.getElementById("register-form");

if (login) {
  onSubmit(login, async (values) => {
    await api("/session", { method: "POST", body: values });
    location.href = "/classes";
  });
}

if (register) {
  const showRole = () => {
    const role = register.elements.role.value;
    register.querySelectorAll("[data-role]").forEach((part) => { part.hidden = part.dataset.role !== role; });
  };
  register.querySelectorAll("[name=role]").forEach((radio) => radio.addEventListener("change", showRole));
  showRole();
  onSubmit(register, async (values) => {
    await api("/users", { method: "POST", body: values });
    location.href = "/classes";
  });
}
