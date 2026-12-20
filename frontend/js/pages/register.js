import { router } from "../router.js";
import * as auth from "../auth.js";
import {
  bindErrorClear,
  clearFormAlert,
  clearFormErrors,
  errorMessage,
  initPasswordToggle,
  isValidEmail,
  passwordProblem,
  setBusy,
  setFieldError,
  showFormAlert,
} from "../ui.js";

router.start(() => {
  const form = document.getElementById("register-form");
  const alertBox = document.getElementById("form-alert");
  const email = document.getElementById("email");
  const password = document.getElementById("password");
  const confirmPassword = document.getElementById("confirm-password");
  const acknowledge = document.getElementById("acknowledge");
  const submit = document.getElementById("register-submit");

  initPasswordToggle(document.getElementById("toggle-password"), password);
  initPasswordToggle(document.getElementById("toggle-confirm-password"), confirmPassword);
  [email, password, confirmPassword, acknowledge].forEach(bindErrorClear);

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

    const passwordValue = password.value;
    const problem = passwordValue ? passwordProblem(passwordValue, 10) : "Choose a password.";
    if (problem) {
      setFieldError(password, problem);
      valid = false;
      firstInvalid = firstInvalid || password;
    } else {
      setFieldError(password, "");
    }

    const confirmValue = confirmPassword.value;
    if (!confirmValue) {
      setFieldError(confirmPassword, "Repeat your password.");
      valid = false;
      firstInvalid = firstInvalid || confirmPassword;
    } else if (confirmValue !== passwordValue) {
      setFieldError(confirmPassword, "Passwords do not match.");
      valid = false;
      firstInvalid = firstInvalid || confirmPassword;
    } else {
      setFieldError(confirmPassword, "");
    }

    if (!acknowledge.checked) {
      setFieldError(acknowledge, "Please confirm you understand SkinWise is cosmetic information only.");
      valid = false;
      firstInvalid = firstInvalid || acknowledge;
    } else {
      setFieldError(acknowledge, "");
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
    setBusy(submit, true, "Creating account…");

    const emailValue = email.value.trim();
    const passwordValue = password.value;

    try {
      await auth.registerAccount(emailValue, passwordValue);
    } catch (error) {
      showFormAlert(alertBox, errorMessage(error), "error");
      setBusy(submit, false);
      submitting = false;
      return;
    }

    let signedIn = false;
    try {
      signedIn = Boolean(await auth.establishSession(emailValue, passwordValue));
    } catch {
      signedIn = false;
    }

    if (signedIn) {
      router.navigate("onboarding.html");
    } else {
      router.navigate("login.html?registered=1");
    }
  });
});
