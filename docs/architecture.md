# Architecture

Personal website of Ivan Lagunov at <https://ivanlagunov.com>: a static site
built with [Hugo](https://gohugo.io/) and served by GitHub Pages.

## Repository layout

| Path | Purpose |
|---|---|
| `hugo.yaml` | Site configuration: Markdown rendering, RSS output, Hugo security policy |
| `content/` | Pages in Markdown: `about.md`, `contact.md`, `assistant/` (family assistant page and privacy policy, `noindex`) |
| `layouts/` | Templates: `_default/baseof.html` (page shell), `index.html` (home), `single.html` / `list.html`, `404.html`, `_default/rss.xml`, `partials/` (head, header, vCard sidebar, footer, inline SVG icons) |
| `assets/scss/` | Styles compiled by Dart Sass: `_variables.scss`, `_mixins.scss`, `base/`, `layout/`, `template/`, `vendor/` |
| `assets/icons/` | SVG icons inlined through `partials/svg.html` |
| `static/` | Copied as is: fonts, favicons, images, `CNAME` |
| `design/` | Source artwork (logo, background). Not published |
| `docs/` | General architecture and design notes (this file) |
| `.github/workflows/hugo.yaml` | Build and deploy to GitHub Pages |

Per-feature specs, plans and design discussions live in GitHub issues, not in
the repository.

## Page structure

`baseof.html` renders, in order: `head.html`; a white inner container with
`header.html` (logo and navigation: Home, Blog, About) and the primary
column (`main` block); `vcard.html` (photo, short bio, LinkedIn / GitHub / X
links) as the secondary column; and `footer.html`. On screens of 960 px and
wider the primary column takes 70% of the width and the sidebar 30%. On
narrower screens they stack.

The home page (`layouts/index.html`) fetches the five latest Blogger posts
from `blog.ivanlagunov.com` at build time with `resources.GetRemote`. It
renders them as escaped HTML and links to the blog if the feed is
unavailable. No feed data is fetched in the browser.

## Visual design

- **Look:** white content panel over a full-page green-to-blue gradient
  (`$green` `#2ecc71` → `$blue` `#3498db`) overlaid with thin white wave
  lines (an inline SVG data URI in `base/_scaffolding.scss`). The logo is the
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
  in Markdown is not rendered (`unsafe: false`), and `resources.GetRemote`
  may only use GET on URLs matching the allowlist.
- **Remote data:** fetched only at build time and escaped by Hugo templates.
  Pages never run code or load data from other hosts.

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
