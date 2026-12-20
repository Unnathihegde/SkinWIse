import { router } from "../router.js";
import * as auth from "../auth.js";
import { ApiError } from "../api.js";
import {
  bindErrorClear,
  clearFormAlert,
  clearFormErrors,
  errorMessage,
  getParam,
  initPasswordToggle,
  isValidEmail,
  passwordProblem,
  safeRedirect,
  setBusy,
  setFieldError,
  showFormAlert,
} from "../ui.js";

router.start(() => {
  const form = document.getElementById("login-form");
  const alertBox = document.getElementById("form-alert");
  const email = document.getElementById("email");
  const password = document.getElementById("password");
  const submit = document.getElementById("login-submit");

  initPasswordToggle(document.getElementById("toggle-password"), password);
  [email, password].forEach(bindErrorClear);

  if (getParam("registered") === "1") {
    showFormAlert(alertBox, "Your account was created. Sign in to continue.", "success");
  }

  function validate() {
    let firstInvalid = null;
    let valid = true;

    const emailValue = email.value.trim();
    if (!emailValue) {
      setFieldError(email, "Enter your email address.");
      valid = false;
      firstInvalid = firstInvalid || email;
    } else if (!isValidEmail(emailValue)) {
      setFieldError(email, "Enter a valid email address, like you@example.com.");
      valid = false;
      firstInvalid = firstInvalid || email;
    } else {
      setFieldError(email, "");
    }

    const problem = password.value ? passwordProblem(password.value, 10) : "Enter your password.";
    if (problem) {
      setFieldError(password, problem);
      valid = false;
      firstInvalid = firstInvalid || password;
    } else {
      setFieldError(password, "");
    }

    if (firstInvalid) firstInvalid.focus();
    return valid;
  }

  let submitting = false;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (submitting) return;
    clearFormAlert(alertBox);
    clearFormErrors(form);

    if (!validate()) return;

    submitting = true;
    setBusy(submit, true, "Signing in…");

    try {
      await auth.loginAccount(email.value.trim(), password.value);
      router.navigate(safeRedirect(getParam("redirect")));
    } catch (error) {
      let message = errorMessage(error);
      if (
        error instanceof ApiError &&
        error.status === 401 &&
        /^(Request failed|Server returned)/i.test(message)
      ) {
        message = "Incorrect email or password.";
      }
      showFormAlert(alertBox, message, "error");
      setBusy(submit, false);
      submitting = false;
    }
  });
});
