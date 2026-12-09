# auto-resume

A resume site that keeps two shareable PDFs in sync with it automatically.

Built with Hugo, hosted on Cloudflare Pages, with the PDFs rendered by Playwright (headless Chromium) in GitHub Actions.

## Live site

[resume.davidpacold.dev](https://resume.davidpacold.dev)

| Output | URL |
|---|---|
| Web resume | `/` |
| Visual PDF (two-column, for people) | `/pdf/David-Pacold-Resume.pdf` |
| ATS PDF (plain single-column, for applicant tracking systems) | `/pdf/David-Pacold-Resume-ATS.pdf` |
| [JSON Resume](https://jsonresume.org) export | `/resume.json` |

The PDF names come from `profile.name` in `data/resume.toml`. The old `/pdf/resume.letter.pdf` and `/pdf/resume.ats.pdf` URLs redirect to them.

## How it works

1. Edit `data/resume.toml`, which holds all resume content. `config.toml` holds site settings only.
2. Push a branch. GitHub Actions builds the site, checks links, renders both PDFs from that build, checks them (page count, text layer), and uploads them as a `resume-pdfs` artifact on the workflow run. Cloudflare Pages deploys a preview of the site.
3. Merge to `main`. The workflow builds the site, renders and checks the PDFs into the build, and deploys that build to production. PDFs are never committed.

The visual PDF is the site's own `@media print` stylesheet, so **Cmd+P in a browser gives the same layout**.

### Keeping the PDF short

Set `print_compact = true` on an `[[experience.list]]` entry to show only its heading and first `print_bullets` bullets (default 2) in the PDFs. The web page still shows everything.

### Analytics

Cloudflare Web Analytics: no cookies, and nothing in the templates. Enable it on the Pages project under **Metrics → Web Analytics** and Cloudflare injects the beacon at the edge. The CSP in `layouts/index.headers` allows it.

### Search engines

`params.noindex = true` keeps the site out of search engines (`robots.txt`, `<meta name="robots">`, `X-Robots-Tag`) while still allowing link-preview bots (LinkedIn, Slack, etc.), so shared links unfurl with the generated preview card. Set it to `false` to allow indexing.

## Local development

Requirements: Hugo extended and [Dart Sass](https://sass-lang.com/install/) (versions in `.github/tool-versions.env`), and Python 3.11+ for PDFs.

```bash
hugo server                      # http://localhost:1313, live reload

# PDFs (one-time setup)
pip install -r requirements.txt
python -m playwright install chromium

hugo --minify && python get_pdf.py               # renders public/ into static/pdf/ (git-ignored)
python get_pdf.py --base-url http://localhost:1313   # or render a running hugo server
```

## Setup requirements

- A [Cloudflare Pages](https://pages.cloudflare.com) project named `auto-resume` with **automatic git deployments turned off** (Settings → Builds → Branch control). GitHub Actions deploys it.
- GitHub Actions secrets `CLOUDFLARE_API_TOKEN` (permission: Account → Cloudflare Pages → Edit) and `CLOUDFLARE_ACCOUNT_ID`.

## Credits

- [Xiaoying Riley](https://themes.3rdwavemedia.com) for the DevResume Bootstrap theme
- [Cowboysmall](https://github.com/cowboysmall-tools/hugo-devresume-theme) for the Hugo port
- [Bas Steins](https://bas.codes/posts/github-actions-resume) for the original automation concept
- [Hugo](https://github.com/gohugoio/hugo), [Playwright](https://playwright.dev), [IBM Plex](https://github.com/IBM/plex), [Font Awesome](https://fontawesome.com)

See `NOTICE` for third-party licenses.
