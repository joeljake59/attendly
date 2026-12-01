// SIGNUP PAGE
// Teachers pick their name from the staff list; students type their full name.
// This shows only the field that is needed for the chosen role.
var roleSelect = document.getElementById("id_role");
var teacherField = document.getElementById("teacher-field");
var nameField = document.getElementById("name-field");

function updateRole() {
  var isTeacher = roleSelect.value === "teacher";
  teacherField.hidden = !isTeacher;
  nameField.hidden = isTeacher;
}

roleSelect.addEventListener("change", updateRole);
updateRole();   // run once when the page loads
