# Architecture

Personal website of Ivan Lagunov at <https://ivanlagunov.com>: a static site
built with [Hugo](https://gohugo.io/) and served by GitHub Pages.

## Repository layout

| Path | Purpose |
|---|---|
| `hugo.yaml` | Site configuration: Markdown rendering, RSS output, Hugo security policy |
| `content/linkedin/` | One leaf bundle per LinkedIn item (`YYYY-MM-DD-<id>/index.md` with JSON front matter, optional `cover.*`), written by the intake bot; listed on the home page, never rendered as pages |
| `content/` | Pages in Markdown: `about.md`, `contact.md`, `assistant/` (family assistant page and privacy policy, `noindex`) |
| `layouts/` | Templates: `_default/baseof.html` (page shell), `index.html` (home), `single.html` / `list.html`, `404.html`, `_default/rss.xml`, `partials/` (head, header, vCard sidebar, footer, inline SVG icons) |
| `assets/scss/` | Styles compiled by Dart Sass into a fingerprinted `styles.<hash>.css` with SRI (browsers and Cloudflare cache static files for days, so a fixed name would serve stale CSS): `_variables.scss`, `_mixins.scss`, `base/`, `layout/`, `template/`, `vendor/` |
| `assets/icons/` | SVG icons inlined through `partials/svg.html` |
| `static/` | Copied as is: fonts, favicons, images (incl. `assets/images/logo-white.svg`, the placeholder logo), `CNAME` |
| `design/` | Source artwork (logo, background). Not published |
| `docs/` | General architecture and design notes (this file) |
| `.github/workflows/` | `hugo.yaml` (build and deploy to GitHub Pages), `linkedin-intake.yml` (intake bot), `pages-retry.yml` (deploy retry watchdog) |
| `.github/ISSUE_TEMPLATE/linkedin.yml` | "Add LinkedIn post" issue form |
| `.github/scripts/` | `linkedin_intake.py` (intake bot, Python standard library only) and its tests (`python3 -m unittest discover -s .github/scripts`) |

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
(fingerprinted, allowed by `script-src 'self'`) swaps "Older posts" for a
"Show 5 more" button that appends the next page in place. With no items it shows a "Follow my posts on
LinkedIn" link. A line below the feed links to the blog
archive. The "Archive" nav item points to `blog.ivanlagunov.com`.

Each bundle's front matter has `title`, `date`, `external_url`, `kind`
(`post` or `article`) and optional `summary`; the directory name ends with
the LinkedIn id, which the bot uses to skip items already on the site.
The section's `_index.md` cascades `build` options so bundles are listed but
never rendered as pages and their images are not published as is. If a bundle
has a `cover.*` image, Hugo crops it at build time to a 368x276 WebP thumbnail
(shown at 184x138, sharp on high-density screens). A missing or unprocessable
cover falls back to a green-blue gradient placeholder with the white
solar-symbol logo. Items also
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
- **Deploy** (`.github/workflows/hugo.yaml`): runs on every push to `main`,
  on demand, and as a reusable workflow called by the intake bot with the
  commit to build (`ref`).
  - Installs pinned Hugo extended (needed for WebP) and Dart Sass releases,
    with download retries, and checks their SHA-256 checksums.
  - Runs `hugo --gc --minify`, uploads `public/` and
    deploys it with `actions/deploy-pages`.
  - One deploy runs at a time (concurrency group `pages`); both jobs have
    timeouts.
- **Retry watchdog** (`pages-retry.yml`): when a deploy or intake run fails
  on its first attempt, it waits 60 s and re-runs the failed jobs once. If
  that fails too, GitHub emails the owner.
- **Intake bot** (`linkedin-intake.yml`): the owner opens an "Add LinkedIn
  post" issue (label `linkedin`), one link per line with optional
  `| title | summary | date` overrides; many links per issue are fine.
  - `intake` job: runs `.github/scripts/linkedin_intake.py`, which reads each
    link's public page: the Open Graph preview (title, post text, image,
    canonical link), plus an article's body start and JSON-LD publish date.
    A post's date comes from its id. Items are keyed by LinkedIn's canonical
    link, so `-share-` and `-activity-` links to one post don't duplicate.
    With a title given, a post's summary is its text from the start;
    otherwise the first sentence is the title. It writes a bundle per
    new item and a comment listing what was added, what was already on the
    site and what needs attention (a bad link, a hidden preview without a
    title override, an article without a date). It commits and pushes new
    bundles to `main` as `github-actions[bot]` (rebasing on a race) and
    posts the comment; with nothing added and nothing to fix it closes the
    issue. Fetches are 1 s apart so a large backfill isn't throttled, and a
    failed fetch is retried once.
  - `deploy` job: calls `hugo.yaml` with the new commit (a push made with
    `GITHUB_TOKEN` does not trigger `push` workflows).
  - `report` job: once deployed, comments "Live on ivanlagunov.com" and
    closes the issue unless something needs fixing.
  - Editing or reopening the issue re-runs it; items already on the site
    are skipped. A failed run notifies the owner by GitHub email.
- **CI security:**
  - Actions are pinned by commit SHA, downloaded tools are checksum-verified,
    the default permissions are empty and each job requests only what it
    needs (only the intake job can write contents and keep push credentials).
  - The intake bot processes only open issues by the repository owner with
    the `linkedin` label; others are ignored without a reaction.
  - Issue text and values derived from it reach the shell only through
    `env:`, never inline in `run:`. The bot fetches only LinkedIn pages
    rebuilt from validated URL paths and images from `media.licdn.com`,
    follows redirects only within the same host and never to the login wall,
    and accepts at most 5 MB and only JPEG/PNG/WebP (by magic bytes).
- **Hosting:** GitHub Pages from GitHub Actions, with the custom domain set
  in `static/CNAME`.
