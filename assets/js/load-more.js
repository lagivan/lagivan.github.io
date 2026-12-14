// Progressive enhancement: swap the "Older posts" link for a "Show 5 more"
// button that appends the next page's items in place. On any failure it
// falls back to opening the next page.
(function () {
  "use strict";
  var feed = document.getElementById("feed");
  var older = document.querySelector(".feed-pager a[rel=next]");
  if (!feed || !older) return;

  var next = older.href;
  var button = document.createElement("button");
  button.type = "button";
  button.textContent = "Show 5 more";
  older.replaceWith(button);

  button.addEventListener("click", function () {
    button.disabled = true;
    fetch(next)
      .then(function (res) {
        if (!res.ok) throw new Error(res.status);
        return res.text();
      })
      .then(function (html) {
        var page = new DOMParser().parseFromString(html, "text/html");
        var items = page.querySelectorAll("#feed > li");
        if (!items.length) throw new Error("no items");
        items.forEach(function (li) { feed.appendChild(document.adoptNode(li)); });
        items[0].querySelector("h2 a").focus();
        var more = page.querySelector(".feed-pager a[rel=next]");
        if (more) {
          next = new URL(more.getAttribute("href"), next).href;
          button.disabled = false;
        } else {
          button.remove();
        }
      })
      .catch(function () { location.href = next; });
  });
})();
