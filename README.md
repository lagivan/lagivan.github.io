# Ivan Lagunov's Personal Website

This repository contains the source code for [ivanlagunov.com](https://ivanlagunov.com), a personal website built with [Hugo](https://gohugo.io/).

## Development

To run the website locally for development:

1.  Clone this repository:
    ```bash
    git clone https://github.com/lagivan/lagivan.github.io.git
    cd lagivan.github.io
    ```
2.  Install Hugo and [Dart Sass](https://sass-lang.com/install/) (needed to compile the SCSS), e.g. on macOS:
    ```bash
    brew install hugo sass/sass/sass
    ```
    Refer to the [Hugo documentation](https://gohugo.io/getting-started/installing/) for other platforms.
3.  Run the development server:
    ```bash
    hugo server
    ```
    The site will be available at `http://localhost:1313`.

## Deployment

The website is deployed to GitHub Pages by a [GitHub Actions workflow](.github/workflows/hugo.yaml) on every push to the `source` branch. It can also be started manually from the Actions tab.

To add a LinkedIn post or article to the home page, open an issue with the **Add LinkedIn post** form and paste the link(s). A bot commits the item, deploys the site and closes the issue, or comments on what needs fixing. See [docs/architecture.md](docs/architecture.md) for details.
