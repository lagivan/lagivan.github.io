// Progressive enhancement: replaces the "Older posts" link with a
// "Show 5 more" button that loads the next page's items in place.
// Any failure falls back to plain navigation to the next page.
(function () {
  "use strict";

  document.addEventListener("DOMContentLoaded", function () {
    var feed = document.getElementById("feed");
    var pager = document.querySelector(".feed-pager");
    var older = pager && pager.querySelector("a[rel=next]");
    if (!feed || !older) return;

    // Keep "Newer posts" (if any) visible; hide only what the button replaces.
    older.hidden = true;
    if (!pager.querySelector("a:not([hidden])")) pager.hidden = true;

    var nextUrl = older.href;
    var wrap = document.createElement("div");
    wrap.className = "feed-more";
    var button = document.createElement("button");
    button.type = "button";
    button.textContent = "Show 5 more";
    wrap.appendChild(button);
    feed.after(wrap);

    function fail() {
      location.href = nextUrl;
    }

    button.addEventListener("click", function () {
      button.disabled = true;
      fetch(nextUrl, { credentials: "same-origin" })
        .then(function (res) {
          if (!res.ok || new URL(res.url).origin !== location.origin) {
            throw new Error("unexpected response");
          }
          return res.text().then(function (text) {
            return { text: text, url: res.url };
          });
        })
        .then(function (page) {
          var doc = new DOMParser().parseFromString(page.text, "text/html");
          var nodes = doc.querySelectorAll("#feed > .feed-item");
          if (!nodes.length) throw new Error("no items");
          nodes.forEach(function (node) {
            feed.appendChild(document.importNode(node, true));
          });
          var link = feed.children[feed.children.length - nodes.length]
            .querySelector(".feed-title a");
          if (link) link.focus();

          var next = doc.querySelector(".feed-pager a[rel=next]");
          if (next) {
            nextUrl = new URL(next.getAttribute("href"), page.url).href;
            button.disabled = false;
          } else {
            wrap.remove();
          }
        })
        .catch(fail);
    });
  });
})();
