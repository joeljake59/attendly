// REPORT AN ISSUE PAGE
// Validation: check the form in the browser BEFORE it is sent (the server checks again).

// 1. Get the form and the place where errors are shown
var form = document.getElementById("support-form");
var errorText = document.getElementById("error");

// 2. When the form is submitted, run this function
form.addEventListener("submit", function (event) {

  // 3. Read what the user typed
  var date = document.getElementById("id_date_concerned").value;
  var details = document.getElementById("id_details").value;

  // 4. Validate: if something is wrong, show a message and stop the form from being sent
  if (date === "") {
    errorText.textContent = "Please choose a date.";
    event.preventDefault();
    return;
  }
  if (details.trim().length < 10) {
    errorText.textContent = "Please write at least 10 characters in Details.";
    event.preventDefault();
    return;
  }

  // 5. All good: clear the error and let the form go to the server
  errorText.textContent = "";
});
