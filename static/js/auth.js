import { api, onSubmit, toast } from "./common.js";

const login = document.getElementById("login-form");
const register = document.getElementById("register-form");
const password = document.getElementById("password-form");

const showPassword = document.getElementById("show-password");
if (showPassword) {
  showPassword.addEventListener("change", () => {
    showPassword.form.querySelectorAll("input[name=password]").forEach((input) => {
      input.type = showPassword.checked ? "text" : "password";
    });
  });
}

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

if (password) {
  onSubmit(password, async (values, form) => {
    if (values.new_password !== values.repeat_password) throw new Error("The two new passwords are not the same.");
    await api("/users/me/password", {
      method: "PUT",
      body: { current_password: values.current_password, new_password: values.new_password },
    });
    form.reset();
    toast("Password changed");
  });
}
