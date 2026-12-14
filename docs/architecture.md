# Architecture

Personal website of Ivan Lagunov at <https://ivanlagunov.com>: a static site
built with [Hugo](https://gohugo.io/) and served by GitHub Pages.

## Repository layout

| Path | Purpose |
|---|---|
| `hugo.yaml` | Site configuration: Markdown rendering, RSS output, Hugo security policy |
| `content/linkedin/` | One leaf bundle per LinkedIn item (`YYYY-MM-DD-<id>/index.md`, optional `cover.*`), written by the intake bot; listed on the home page, never rendered as pages |
| `content/` | Pages in Markdown: `about.md`, `contact.md`, `assistant/` (family assistant page and privacy policy, `noindex`) |
| `layouts/` | Templates: `_default/baseof.html` (page shell), `index.html` (home), `single.html` / `list.html`, `404.html`, `_default/rss.xml`, `partials/` (head, header, vCard sidebar, footer, inline SVG icons) |
| `tests/site/` | Build tests (`python3 -m unittest discover -s tests/site`) that run `hugo` against fixture content in `tests/site/fixtures/` |
| `assets/scss/` | Styles compiled by Dart Sass: `_variables.scss`, `_mixins.scss`, `base/`, `layout/`, `template/`, `vendor/` |
| `assets/icons/` | SVG icons inlined through `partials/svg.html` |
| `static/` | Copied as is: fonts, favicons, images (incl. `assets/images/logo-white.svg`, the placeholder logo), `CNAME` |
| `design/` | Source artwork (logo, background). Not published |
| `docs/` | General architecture and design notes (this file) |
| `.github/workflows/hugo.yaml` | Build and deploy to GitHub Pages |

Per-feature specs, plans and design discussions live in GitHub issues, not in
the repository.

## Page structure

`baseof.html` renders, in order: `head.html`; a white inner container with
`header.html` (logo and navigation: Home, Archive, About) and the primary
column (`main` block); `vcard.html` (photo, short bio, LinkedIn / GitHub / X
links) as the secondary column; and `footer.html`. On screens of 960 px and
wider the primary column takes 70% of the width and the sidebar 30%. On
narrower screens they stack.

The home page (`layouts/index.html`) is a paginated feed (5 per page, `/`,
`/page/2/`, ...) of the items in `content/linkedin/`, newest first, rendered by
`partials/feed-item.html`. Each item links out to LinkedIn (`external_url`) and
shows its title, kind (post or article), date and optional `summary`. Pagination
uses plain "Older posts" / "Newer posts" links; `assets/js/load-more.js`
(fingerprinted, allowed by `script-src 'self'`) progressively swaps "Older
posts" for a "Show 5 more" button. With no items it shows a "Follow my posts on
LinkedIn" link. A line below the feed links to the blog
archive. The "Archive" nav item points to `blog.ivanlagunov.com`.

Each bundle's front matter has `title`, `date`, `external_url`, `kind`
(`post` or `article`), optional `summary`, `linkedin_id` and `source_issue`.
The section's `_index.md` cascades `build` options so bundles are listed but
never rendered as pages and their images are not published as is. If a bundle
has a `cover.*` image, Hugo crops it at build time to 184x138 and 368x276 WebP
thumbnails (`srcset` 1x/2x). A missing or unprocessable cover falls back to a
green-blue gradient placeholder with the white solar-symbol logo. Items also
feed `feed.xml` (RSS), which uses `summary` as the description. Everything is
rendered at build time; no data is fetched in the browser.

## Visual design

- **Look:** white content panel over a full-page green-to-blue gradient
  (`$green` `#2ecc71` → `$blue` `#3498db`) overlaid with thin white wave
  lines (an inline SVG data URI, `$wave-white` in `_variables.scss`, also used by the feed placeholder). The logo is the
  multicoloured "solar symbol" (`design/solar_symbols/`).
- **Colour:** palette and semantic colours are defined in `_variables.scss`.
  Body text is a muted blue-gray, headings are darker, links are `$blue`
  (hover `$blue-dark`) and meta text is gray.
- **Type:** Open Sans (regular, semibold, italic), self-hosted in
  `static/assets/fonts/`. Vertical rhythm and the modular scale come from
  `vendor/_typesettings.scss` (18 px base, ratio 1.414).
- **Breakpoints:** `mixins.breakpoint(s|m|l|xl|xxl)` = 480, 768, 960, 1600,
  1800 px (min-width).

## Security model

- **Content Security Policy** (meta tag in `partials/head.html`):
  `default-src 'none'`, and scripts, styles, images, fonts and connections
  are allowed from `'self'` only (`data:` is also allowed for images). There
  are no inline scripts or styles and no third-party scripts, fonts, iframes
  or trackers. Referrer policy is `strict-origin-when-cross-origin`.
- **Hugo security** (`hugo.yaml`): inline shortcodes are disabled, raw HTML
  in Markdown is not rendered (`unsafe: false`), and
  `security.http.urls: [none]` blocks all remote fetches (`resources.GetRemote`
  and friends).
- **External data:** nothing is fetched remotely at build time. Item text comes
  from committed bundles and is escaped by Hugo templates. Pages never run code
  or load data from other hosts.

## Build and deployment

- **Local:** `hugo server` (needs Hugo and Dart Sass).
- **CI** (`.github/workflows/hugo.yaml`, started manually from the `source`
  branch):
  - Installs pinned Hugo and Dart Sass releases and checks their SHA-256
    checksums.
  - Runs `hugo --gc --minify`, uploads `public/` and deploys it with
    `actions/deploy-pages`.
  - Actions are pinned by commit SHA, the default permissions are empty and
    each job requests only what it needs.
  - One deploy runs at a time (concurrency group `pages`).
- **Hosting:** GitHub Pages from GitHub Actions, with the custom domain set
  in `static/CNAME`.
