// MARK ATTENDANCE PAGE
// The "Mark everyone present" button ticks the Present radio button on every row.
var allPresent = document.getElementById("all-present");

if (allPresent) {
  allPresent.addEventListener("click", function () {
    var radios = document.querySelectorAll('input[type="radio"][value="Present"]');
    for (var i = 0; i < radios.length; i++) {
      radios[i].checked = true;
    }
  });
}
