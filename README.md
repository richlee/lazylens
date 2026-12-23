# lazylens

[![Tests](https://github.com/richlee/lazylens/actions/workflows/tests.yml/badge.svg)](https://github.com/richlee/lazylens/actions/workflows/tests.yml)

A fast terminal lens over work knowledge.

`lazylens` builds a local SQLite/FTS index over work knowledge, then gives you
a keyboard-first Textual TUI for search, source structure, previews, and
cross-linked document relationships.

The intended first use case is an Atlassian project: Confluence pages provide
the design/document structure, Jira issues provide delivery detail, and
relationships let you navigate between them without losing the source context.
Local folders are also supported for notes, demos, and non-cloud documents.
SharePoint is planned next.

## Screenshot

Earlier layout, before the separate Projects/Sources rows and current keyboard
navigation. See [TUI Keys](#tui-keys) for current behaviour.

![lazylens TUI showing sources, structure, page navigation, outgoing links, and incoming links](https://raw.githubusercontent.com/richlee/lazylens/main/docs/assets/lazylens-tui.jpg)

## Features

- Local SQLite index with FTS5 search.
- Confluence Cloud indexing with page hierarchy, folders, snippets, and links.
- Jira Cloud indexing with issues, hierarchy, snippets, and linked issues.
- Cross-source relationship navigation: Confluence pages can lead into Jira
  Epics/Stories/Bugs and Jira issues can lead back to Confluence LLDs/KDDs.
- Local folder indexing for Markdown, text, and other readable project files.
- TUI project/source navigation with scoped `All` views, Confluence/page
  structure, Jira roots, Epics, and Unparented tickets.
- Browser/file opening from the selected page.
- About popup with version, commit, credit, and tech stack.
- Optional Nerd Font icon mode for richer terminal presentation.

## Install

From PyPI:

```sh
pipx install lazylens
lazylens --help
```

Upgrade an existing pipx installation:

```sh
pipx upgrade lazylens
```

Restart the TUI after upgrading. If a newly published version is not picked up,
retry with `pipx upgrade lazylens --pip-args=--no-cache-dir`.
The pipx installation is separate from a development checkout; editing the
checkout does not update the global `lazylens` command.

From a checkout (Python 3.11 or newer):

```sh
git clone https://github.com/richlee/lazylens.git
cd lazylens
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/lazylens --help
```

From a checkout on Windows PowerShell:

```powershell
git clone https://github.com/richlee/lazylens.git
cd lazylens
py -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\lazylens --help
```

## Quick Start

For a real Atlassian project, configure Confluence and Jira as separate sources
that share the same Atlassian env file:

```sh
lazylens init confluence \
  --base-url "https://example.atlassian.net" \
  --email "you@example.com" \
  --space-key ARCH

lazylens init jira \
  --base-url "https://example.atlassian.net" \
  --email "you@example.com" \
  --project-key ARCH
```

Edit the generated env file and paste your Atlassian API token:

```sh
${EDITOR:-vi} ~/.config/lazylens/atlassian.env
source ~/.config/lazylens/atlassian.env
lazylens doctor
lazylens index
lazylens
```

The application does not load `atlassian.env` automatically. Export credentials
in each launching shell before indexing or using TUI refresh. Browsing an
existing index does not require credentials.

Inside the TUI, projects and sources are selected separately. A project selection
shows the combined project structure: `All`, Confluence/local document
structure, Jira roots, Jira Epics, and Unparented Jira tickets. A source
selection scopes both Structure and Pages to that source. The outgoing/incoming
relationship panes can still cross between Confluence and Jira inside the
selected project.

For a no-credentials demo:

```sh
lazylens demo
lazylens
```

If your config has explicit `[projects]`, `lazylens demo` also adds a small
`Demo` project so the demo source is visible in the TUI.

Useful commands:

| Command | Action |
|---|---|
| `lazylens` / `lazylens tui` | Browse the local index |
| `lazylens doctor` | Check configuration, exported credentials and local index state; does not test remote connectivity |
| `lazylens index` | Refresh all configured sources |
| `lazylens index personal-confluence` | Refresh one named source |
| `lazylens search "architecture decision" --limit 20` | Search across the local index |
| `lazylens --help` / `lazylens init --help` | Show commands and setup options |

Global options go before the subcommand, for example:

```sh
lazylens --config ./config.toml --db ./index.sqlite3 search architecture
```

Search matches words by prefix in titles, snippets, categories and paths; it is
not a full-document search or a raw FTS query interface. The TUI shows up to 200
results per search or overview; the CLI defaults to 20 and accepts `--limit`.

## Atlassian Setup

`lazylens` uses Atlassian API-token basic auth for Confluence Cloud and Jira
Cloud. Remote APIs are used only to refresh the local SQLite index; TUI search
and navigation read from local data.

Credentials belong in:

```sh
~/.config/lazylens/atlassian.env
```

Source scope belongs in:

```sh
~/.config/lazylens/config.toml
```

Token values should stay out of `config.toml` and out of source control.
Atlassian site URLs and account emails can live on each source in
`config.toml`; this lets one LazyLens config index multiple Atlassian sites or
accounts in the same run.

For personal or non-client testing, create a small Atlassian Cloud site, add a
Confluence space and Jira project, create an API token from your Atlassian
account security settings, then run `lazylens doctor` before indexing.

### Confluence Source

Generate or append a Confluence source:

```sh
lazylens init confluence \
  --base-url "https://example.atlassian.net" \
  --email "you@example.com" \
  --space-key ARCH
```

Then:

```sh
source ~/.config/lazylens/atlassian.env
lazylens index personal-confluence
```

### Jira Source

Generate or append a Jira source:

```sh
lazylens init jira \
  --base-url "https://example.atlassian.net" \
  --email "you@example.com" \
  --project-key LAZY
```

Then:

```sh
source ~/.config/lazylens/atlassian.env
lazylens index personal-jira
```

By default, Jira config uses `project_keys` to build a JQL query. You can use a
custom `jql` value in `config.toml` when you need a narrower scope.

Jira snippets and embedded links come from the first configured description
field that contains content. This supports projects that use custom fields such
as `Description (DSP)` instead of the standard Jira `description` field.

### Local Folder Source

Local folders are useful for notes, exported documents, or demos:

```sh
lazylens init --root ~/Documents/notes --name Notes --key notes
lazylens index notes
```

Local `init` creates a new config and refuses to overwrite an existing one.
To add local folders to an existing config, add another `[sources]` entry
manually. If explicit `[projects]` are configured, include the source key in the
relevant project's `sources` list. Without explicit projects, all sources appear
in an `All Sources` project.

Local files are grouped by their first folder below the source root; the local
adapter does not currently create nested folder rows or extract Markdown links.
Supported text formats get a title and snippet; PDF, Office and other binary
files get file metadata without extracted text.

## Configuration

Default config path:

- macOS/Linux: `~/.config/lazylens/config.toml`
- Windows: `%APPDATA%\lazylens\config.toml`

Default database path:

- macOS/Linux: `~/.local/share/lazylens/index.sqlite3`
- Windows: `%LOCALAPPDATA%\lazylens\index.sqlite3`

On macOS/Linux, `XDG_CONFIG_HOME` and `XDG_DATA_HOME` override the base folders.
`LAZYLENS_CONFIG` overrides the default config file; `LAZYLENS_DB` overrides the
default database when no `database` is set in TOML. Explicit `--config` and `--db`
options take precedence for indexing, search and the TUI; `doctor` currently
reports the configured database and ignores `--db`. `LAZYLENS_CONFLUENCE_ENV`
changes the env-file path used
by the setup commands; it still needs to be loaded into the launching shell.

Example:

```toml
database = "~/.local/share/lazylens/index.sqlite3"

[ui]
icon_style = "ascii" # ascii, unicode, or nerd

[sources."notes"]
name = "Notes"
type = "local"
root = "~/Documents/notes"

[sources."personal-confluence"]
name = "Personal Confluence"
type = "confluence"
base_url = "https://example.atlassian.net"
email = "you@example.com"
space_keys = ["ARCH"]
page_limit = 100
max_pages = 5
structure_node_limit = 2000

[sources."personal-jira"]
name = "Personal Jira"
type = "jira"
base_url = "https://example.atlassian.net"
email = "you@example.com"
project_keys = ["LAZY"]
description_fields = ["description"]
issue_limit = 100
max_pages = 5

[projects.arch]
name = "Architecture"
sources = ["personal-confluence", "personal-jira"]
```

Projects group separately named sources into one working context. Selecting a
project with `1`-`9` shows the whole project: `All` means all project sources,
Structure includes Confluence/local document categories plus Jira roots, Epics,
and Unparented entries, and relationship navigation can cross source boundaries.

Confluence Structure entries group pages beneath their top-level page or folder.
Refresh follows folders and other content types using their own children
endpoints, including paginated child lists. If an ancestor is missing from the
local hierarchy, LazyLens tries the page's ancestors API to recover its root.
Pages whose roots remain unavailable appear under `Unresolved hierarchy`.
A refresh recalculates these groups even when the page's own timestamp has not
changed.

Selecting a source with `a`, `b`, `d`, etc. switches to source mode: `All` means
that source only, Structure is limited to that source, and Pages resets to that
source's overview. Selecting the project again returns to the full project view.

For Confluence, `space_keys` is usually the friendliest scope to configure. You
can also configure `space_ids` if you already know them. `page_limit` controls
API page size, and `max_pages` limits how many API result pages are fetched per
space. `structure_node_limit` separately bounds hierarchy discovery (default
2,000 nodes); increase it for larger spaces where folder discovery is incomplete.
It does not increase the page-body scan limit.

For Jira, `project_keys` is the simplest scope. You can set `jql` instead when
you want to index a board, issue type, component, label, or other controlled
slice. `description_fields` is an ordered list of Jira field IDs or names to
use for snippets and embedded links. The first field with content wins, so a
project using a custom field can use:

```toml
description_fields = ["description", "Description (DSP)"]
```

For Atlassian sources, prefer setting `base_url`, `email`, and `api_token_env`
on each source. Token values should stay out of TOML and should be exported
from `~/.config/lazylens/atlassian.env`. `CONFLUENCE_BASE_URL`,
`CONFLUENCE_EMAIL`, `JIRA_BASE_URL`, and `JIRA_EMAIL` are still supported as
fallbacks for simple one-account setups. `CONFLUENCE_BASE_URL` may be either
the Atlassian site root or the `/wiki` URL; `JIRA_BASE_URL` should be the
Atlassian site root.

For multiple Atlassian accounts or tenants, give each source its own token
environment variable:

```toml
[sources."client-a-confluence"]
name = "Client A Confluence"
type = "confluence"
base_url = "https://client-a.atlassian.net"
email = "a@example.com"
api_token_env = "CLIENT_A_CONFLUENCE_TOKEN"
space_keys = ["ARCH"]

[sources."client-b-jira"]
name = "Client B Jira"
type = "jira"
base_url = "https://client-b.atlassian.net"
email = "b@example.com"
api_token_env = "CLIENT_B_JIRA_TOKEN"
project_keys = ["DEL"]
```

Then export only the secrets:

```sh
export CLIENT_A_CONFLUENCE_TOKEN="..."
export CLIENT_B_JIRA_TOKEN="..."
lazylens index
```

## Refresh and Scan Limits

Each refresh starts at the beginning of the configured scope. It compares
modified times and relevant metadata with the local index, skips unchanged
items, and updates changed items. It does not resume a saved cursor or request
only items changed since the last run.

- Confluence: `page_limit` defaults to 100 and `max_pages` to 5 per space.
- Jira: `issue_limit` defaults to 100. Generated configs set `max_pages = 5`;
  if omitted in a hand-written config, the Jira adapter defaults to 10.
- For example, `max_pages = 100` with a page/issue size of 100 permits a scan of
  up to 10,000 pages per Confluence space or 10,000 issues per Jira source,
  subject to the API's returned page size.

Repeating a capped refresh does not advance to later pages. Increase the limits
in `config.toml` when the configured scope is larger than the scan.
Missing items are removed only after a complete page/issue scan; capped scans
report `prune skipped` and retain older indexed items. Existing totals can
therefore exceed the current scan cap. Confluence's hierarchy-discovery limit
is separate from page-scan completion.

TUI `r` refreshes all configured sources, regardless of the selected project or
source. Use `lazylens index SOURCE_KEY` for a single-source refresh. The CLI
reports individual source failures; the TUI gives an aggregate skipped-source
count. Refresh currently runs synchronously and can pause interaction.
Confluence retries transient connection/timeouts up to three attempts; there is
no general HTTP rate-limit/server-error retry policy.

## Corporate Network TLS

Some corporate networks inspect HTTPS traffic and re-sign certificates with an
internal root certificate. If `lazylens index` can read local/demo sources but
Confluence or Jira fail with:

```text
[SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate
```

configure Python to trust a complete CA bundle. `lazylens` uses Python's
standard `urllib` for Atlassian requests, so the important runtime variable is
`SSL_CERT_FILE`. `REQUESTS_CA_BUNDLE` is useful for tools that use the
`requests` library, but it is not enough by itself for LazyLens.

Do not point `SSL_CERT_FILE` at only the corporate root certificate. That
replaces Python's public CA bundle and can break normal public HTTPS trust.
Instead, create a combined PEM bundle containing the normal public roots plus
the corporate root/intermediate certificate, then export both variables:

```sh
export SSL_CERT_FILE="$HOME/.certs/python-public-plus-company.pem"
export REQUESTS_CA_BUNDLE="$SSL_CERT_FILE"
source ~/.config/lazylens/atlassian.env
lazylens index
```

To confirm which Python executable `pipx` is using for LazyLens:

```sh
command -v lazylens
head -1 "$(command -v lazylens)"
```

Use that interpreter when testing TLS, because it is the one that runs
LazyLens:

```sh
/path/from/shebang/python -c "import ssl, urllib.request; print(ssl.get_default_verify_paths()); print(urllib.request.urlopen('https://example.atlassian.net', timeout=10).status)"
```

## TUI Keys

The app starts with Pages focused. Projects and Sources are shortcut rows;
Preview updates with the highlighted page and does not take keyboard focus.

| Key | Action |
|---|---|
| `Tab` | Cycle focus: Search → Structure → Pages → Outgoing → Incoming → Search |
| `Shift+Tab` | Cycle focus in reverse |
| `Up` / `Down` | Highlight the previous/next row in the focused list |
| `/` | Focus Search from a list |
| `1`–`9` | Select the numbered project |
| `a`, `b`, `d`, `e`, `f`, `g`, `h`, `i`, `j` | Select the labelled source in the current project |
| `c` | Clear the query and return focus to Pages |
| `r` | Refresh all configured sources |
| `?` | About; any key closes it |
| `q` | Quit |

While Search is focused, typing edits the query and normal text-editing keys
apply. Press `Enter` to apply the query and focus Pages. Search does not update
as you type. Project/source switches retain the current query. There is no
explicit Escape action to leave Search; use Tab or Enter.

| Focus | Key | Action |
|---|---|---|
| Structure | `Enter` | Apply the highlighted category or show its children, then focus Pages |
| Pages | `Enter` | Expand folders and non-Jira parent pages; open leaf pages and Jira issues externally |
| Pages | `Right` | Expand indexed children first; otherwise focus outgoing links, then incoming links |
| Pages | `Space` | Focus outgoing links, otherwise incoming links; try children when neither has indexed links |
| Outgoing / Incoming | `Enter`, `Right` or `Space` | Follow the selected indexed link inside LazyLens and focus Pages |
| Any list | `Left` / `Backspace` | Restore the previous drilled list/selection or followed-page context, when available |

Moving the Structure highlight does not apply the filter until Enter. Right
on Structure does not select it. Left invokes navigation history; use Shift+Tab
to move focus to another pane.

Parent pages use the parent-page icon (`[P+]` in ASCII, an open folder in Nerd
mode); actual folders retain their folder icon. Enter on a parent page expands
its indexed children; its source URL remains visible in Preview. There is no
separate shortcut to open that parent externally. Jira issue-type icons remain
visible, and Right can expand their indexed children.

Unindexed/external relationship rows are displayed but disabled; their URLs
cannot currently be opened from the relationship panes.

## Icons

The TUI defaults to portable ASCII labels. For richer icons:

```toml
[ui]
icon_style = "nerd" # ascii, unicode, or nerd
```

`nerd` mode expects a Nerd Font in your terminal, for example FiraCode Nerd Font.
On macOS with Homebrew:

```sh
brew install --cask font-fira-code-nerd-font
```

## Development

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -e ".[dev]"
.venv/bin/python -m pytest
```

The project is intentionally local-first: remote APIs refresh the index, while
interactive search/navigation reads from SQLite.

See [docs/plan.md](docs/plan.md) for the broader direction.

## References

- [Confluence Cloud REST API v2 pages](https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-page/)
- [Confluence Cloud REST API v2 spaces](https://developer.atlassian.com/cloud/confluence/rest/v2/api-group-space/)
- [Jira Cloud REST API issue search](https://developer.atlassian.com/cloud/jira/platform/rest/v3/api-group-issue-search/)
- [Atlassian basic auth for REST APIs](https://developer.atlassian.com/cloud/confluence/basic-auth-for-rest-apis/)
