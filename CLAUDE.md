# auto-resume

A Hugo-based resume/CV site for David Pacold, hosted on Cloudflare Pages, with PDFs rendered automatically in GitHub Actions.

**Live site:** https://resume.davidpacold.dev

## Architecture

- **Static site generator:** Hugo extended plus Dart Sass (Hugo dropped its built-in LibSass); versions pinned in `.github/tool-versions.env`
- **Hosting:** Cloudflare Pages, deployed from GitHub Actions with `wrangler pages deploy` (Cloudflare's own git builds are off)
- **CI/CD:** GitHub Actions, `.github/workflows/deploy.yml`
- **PDF generation:** Playwright headless Chromium (`get_pdf.py`), rendered from the workflow's own local Hugo build served on 127.0.0.1, not from a deployed URL
- **Styling:** no framework. `assets/scss/_base.scss` is a small base layer (reset, grid, utilities, form switch) that keeps Bootstrap 5 class names and values. `assets/scss/devresume.scss` holds the theme.
- **Fonts:** IBM Plex Sans, self-hosted in `static/fonts/`
- **Icons:** inline SVG via `partial "icon.html"` (Font Awesome Free files in `assets/icons/`)
- **Theme colors:** Primary `#291e95` (dark purple), Accent `#E8A000` (amber)

## Resume content

All content lives in `data/resume.toml` (`hugo.Data.resume` in templates): profile, contact, social, summary, skills, experience, education, awards, talks, projects, interests. `config.toml` holds only site settings (`params.noindex`, output formats).

- `profile.photo` (`assets/images/headshot.jpg`) is the single source for the avatar, favicons, manifest icons and the generated 1200x630 link-preview card (`layouts/partials/og-image.html`).
- `print_compact = true` on an experience entry trims it in both PDFs to its heading plus the first `print_bullets` bullets (default 2). The web page shows everything.
- `params.noindex = true` blocks search engines but allows link-preview bots (see `layouts/robots.txt`, `layouts/index.headers`).

## Generated files

Rendered from templates on the home page (see `[outputs]` in `config.toml`):

| Template | Output |
|---|---|
| `layouts/robots.txt` | `/robots.txt` |
| `layouts/index.headers` | `/_headers` (CSP, X-Robots-Tag, caching) |
| `layouts/index.redirects` | `/_redirects` (old PDF names, favicon.ico) |
| `layouts/index.webmanifest` | `/site.webmanifest` |
| `layouts/index.resumejson.json` | `/resume.json` (JSON Resume v1.0.0; dates parsed by `partials/jr-date.html`) |

## PDF outputs

Rendered by CI into `public/pdf/` and deployed with the site; never committed. Names derive from `profile.name`:

| File | Purpose |
|---|---|
| `David-Pacold-Resume.pdf` | Visual layout. This is the site's `@media print` CSS, the single source of print layout. |
| `David-Pacold-Resume-ATS.pdf` | Plain single-column from `/ats/` (`layouts/ats/single.html`) |

`get_pdf.py` blocks third-party requests, fails on a non-200 page, and verifies each PDF: page limit (3 visual / 4 ATS), name and email in the text layer, and at least 98% of page words extractable (this catches ligature or letter-spacing damage). It also sets title, author, subject and keywords, and tags the PDF.

## Workflow (`.github/workflows/deploy.yml`)

Runs on pushes that touch site inputs and on `workflow_dispatch`. One run per push; that run is the deploy.

1. `build` job: `hugo --minify --panicOnWarning`, lychee link check on `public/`, `python get_pdf.py --site-dir public --out public/pdf`, upload `resume-pdfs` and `site` artifacts. This is the required status check on `main`.
2. `deploy` job: `wrangler pages deploy public --branch <branch>`. `main` goes to production, other branches to `<branch>.auto-resume.pages.dev`. Then smoke-tests the page, `/ats/`, `/resume.json` and both PDFs. Skipped for Dependabot (no secrets).
3. `release` job (pushes to `main` only): publishes the PDFs as a GitHub Release tagged `pdfs-<date>-<sha>`.

Other workflows:

- `maintenance.yml` (Mondays): checks every link on the live site, verifies the Cloudflare token is active and not expiring within 30 days, and opens a `bot/tool-versions` PR when Hugo, wrangler or Dart Sass has a new release.
- `automerge.yml`: when `build` passes on a Dependabot or `bot/tool-versions` branch, rebase-merges the PR and dispatches a production deploy. Dependabot runs weekly.

Secrets: `CLOUDFLARE_API_TOKEN` (Account > Cloudflare Pages > Edit) and `CLOUDFLARE_ACCOUNT_ID`. Hugo and wrangler versions live in `.github/tool-versions.env` (not in the workflow, so the bot can bump them).

## Local development

Requirements: Hugo extended and Dart Sass (versions in `.github/tool-versions.env`), or Docker with `hugomods/hugo:exts` on Apple Silicon (**not** `klakegg/hugo`, which is amd64-only). Python 3.11+ for PDFs.

```bash
hugo server                                   # http://localhost:1313
hugo --minify                                 # production build into public/

pip install -r requirements.txt && python -m playwright install chromium
python get_pdf.py                             # renders public/ into static/pdf/ (git-ignored)
python get_pdf.py --base-url http://localhost:1313
python get_pdf.py --channel chrome            # use installed Google Chrome instead
```

Docker equivalents:

```bash
docker run --rm -it -v "$(pwd)":/src -p 1313:1313 hugomods/hugo:exts hugo server --bind 0.0.0.0
docker run --rm -v "$(pwd)":/src hugomods/hugo:exts hugo --minify
```

## Key files

| File | Purpose |
|---|---|
| `data/resume.toml` | All resume content |
| `config.toml` | Site config, output formats, `params.noindex` |
| `assets/scss/devresume.scss` | Styles: theme, dark mode (screen only), print layout |
| `assets/js/darkmode.js` | Dark mode toggle (initial theme set by an inline script in `head.html`) |
| `layouts/index.html` | Resume page (`main` block of `_default/baseof.html`) |
| `layouts/partials/` | Sections, `head.html`, `jsonld.html`, `og-image.html`, `icons-raster.html`, `pdf-names.html` |
| `layouts/ats/single.html` | ATS-optimised resume at `/ats/` |
| `get_pdf.py` | PDF rendering and verification |

## Coding standards

- Hugo templates: read content from `hugo.Data.resume` (`site.Data` was removed in Hugo 0.156), site settings from `site.Params`. The build runs with `--panicOnWarning`, so deprecations fail CI.
- SCSS uses Sass modules (`@use`, `color.adjust`); `@import` and global colour functions are deprecated in Dart Sass.
- Analytics: Cloudflare Web Analytics, injected at the edge by Pages. There is no analytics code in the templates.
- External links in templates: always include `rel="noopener noreferrer"` with `target="_blank"`.
- SCSS: all theme colors are variables at the top of `devresume.scss`. Print rules go in the `@media print` block there, never in `get_pdf.py`.
- Utility classes follow Bootstrap 5 names (`me-*`, `text-start`, `fw-bold`, ...). Only the ones in `_base.scss` exist; add any new one there.
- When adding third-party scripts, styles or fonts, update the CSP in `layouts/index.headers`.
