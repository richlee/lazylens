from __future__ import annotations

from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError

import pytest

from lazylens.db import Index
from lazylens.indexing import refresh_source
from lazylens.indexers.confluence import (
    ConfluenceError,
    confluence_base_url,
    confluence_direct_children,
    confluence_hierarchy,
    confluence_page_to_item,
    fetch_confluence_json,
    html_links,
    html_snippet,
    html_to_text,
    iter_confluence_items,
    iter_confluence_refresh,
)
from lazylens.models import SearchResult, SourceConfig


def test_iter_confluence_items_resolves_space_and_maps_pages(monkeypatch: pytest.MonkeyPatch) -> None:
    source = SourceConfig(
        key="work",
        name="Work Confluence",
        type="confluence",
        settings={
            "space_keys": ["ARCH"],
        },
    )
    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://example.atlassian.net/wiki")
    monkeypatch.setenv("CONFLUENCE_EMAIL", "rich@example.com")
    monkeypatch.setenv("CONFLUENCE_API_TOKEN", "secret")
    calls: list[dict[str, Any]] = []

    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        calls.append(request)
        if request["path"] == "/api/v2/spaces":
            return {"results": [{"id": "123", "key": "ARCH", "name": "Architecture", "homepageId": "100"}]}
        if request["path"] == "/api/v2/pages":
            return {
                "results": [
                    {
                        "id": "100",
                        "title": "Architecture Home",
                        "parentId": None,
                        "_links": {"webui": "/spaces/ARCH/overview"},
                        "body": {"storage": {"value": "<p>Home page for architecture.</p>"}},
                        "version": {"createdAt": "2026-07-16T11:00:00.000Z"},
                    },
                    {
                        "id": "456",
                        "title": "API Decision",
                        "parentId": "100",
                        "_links": {"webui": "/spaces/ARCH/pages/456/API+Decision"},
                        "body": {
                            "storage": {
                                "value": (
                                    "<p>Document type</p><p>Decision record</p><p>Status</p><p>Candidate</p>"
                                    "<p>Use a managed gateway because the team needs consistent authentication, "
                                    "routing, and observability before service ownership becomes more distributed.</p>"
                                    '<p><a href="/wiki/spaces/ARCH/pages/789/HLD">HLD</a></p>'
                                )
                            }
                        },
                        "version": {"createdAt": "2026-07-16T12:00:00.000Z"},
                        "ownerId": "abc",
                    }
                ],
                "_links": {},
            }
        if request["path"].endswith("/direct-children"):
            return {"results": []}
        raise AssertionError(request)

    items = iter_confluence_items(source, fetch_json=fetch_json)

    assert calls[0]["params"]["keys"] == ["ARCH"]
    assert calls[1]["params"]["space-id"] == ["123"]
    assert len(items) == 2
    api_decision = next(item for item in items if item.title == "API Decision")
    assert api_decision.source_key == "work"
    assert api_decision.item_key == "456"
    assert api_decision.url == "https://example.atlassian.net/wiki/spaces/ARCH/pages/456/API+Decision"
    assert api_decision.category == "API Decision"
    assert api_decision.container == "Architecture"
    assert api_decision.parent_key == "100"
    assert api_decision.structure_type == "page"
    assert api_decision.snippet == (
        "Use a managed gateway because the team needs consistent authentication, routing, and observability before "
        "service ownership becomes more distributed."
    )
    assert api_decision.links == ("https://example.atlassian.net/wiki/spaces/ARCH/pages/789/HLD",)


def test_iter_confluence_items_uses_folder_nodes_for_page_hierarchy(monkeypatch: pytest.MonkeyPatch) -> None:
    source = SourceConfig(
        key="work",
        name="Work Confluence",
        type="confluence",
        settings={
            "space_keys": ["ARCH"],
        },
    )
    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://example.atlassian.net/wiki")
    monkeypatch.setenv("CONFLUENCE_EMAIL", "rich@example.com")
    monkeypatch.setenv("CONFLUENCE_API_TOKEN", "secret")

    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        if request["path"] == "/api/v2/spaces":
            return {"results": [{"id": "123", "key": "ARCH", "name": "Architecture", "homepageId": "100"}]}
        if request["path"] == "/api/v2/pages":
            return {
                "results": [
                    {
                        "id": "100",
                        "title": "Architecture Home",
                        "parentId": None,
                        "_links": {"webui": "/spaces/ARCH/overview"},
                        "body": {"storage": {"value": "<p>Home page for architecture.</p>"}},
                    },
                    {
                        "id": "200",
                        "title": "Product Architecture",
                        "parentId": "100",
                        "_links": {"webui": "/spaces/ARCH/pages/200/Product+Architecture"},
                        "body": {"storage": {"value": "<p>Product architecture root.</p>"}},
                    },
                    {
                        "id": "300",
                        "title": "Foldered Decision",
                        "parentId": "900",
                        "_links": {"webui": "/spaces/ARCH/pages/300/Foldered+Decision"},
                        "body": {
                            "storage": {
                                "value": (
                                    "<p>This foldered decision belongs under the product architecture root because "
                                    "the parent folder is beneath that page.</p>"
                                )
                            }
                        },
                    },
                ],
                "_links": {},
            }
        if request["path"] == "/api/v2/pages/200/direct-children":
            return {"results": [{"id": "900", "title": "Design Notes", "type": "folder", "parentId": "200"}]}
        if request["path"].endswith("/direct-children"):
            return {"results": []}
        raise AssertionError(request)

    items = iter_confluence_items(source, fetch_json=fetch_json)

    folder = next(item for item in items if item.title == "Design Notes")
    assert folder.structure_type == "folder"
    assert folder.category == "Product Architecture"
    assert folder.parent_key == "200"
    foldered = next(item for item in items if item.title == "Foldered Decision")
    assert foldered.category == "Product Architecture"
    assert foldered.parent_key == "900"
    assert foldered.structure_type == "page"


def test_iter_confluence_items_uses_homepage_child_walk_for_missing_folder_ancestors(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = SourceConfig(
        key="work",
        name="Work Confluence",
        type="confluence",
        settings={
            "space_keys": ["ARCH"],
        },
    )
    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://example.atlassian.net/wiki")
    monkeypatch.setenv("CONFLUENCE_EMAIL", "rich@example.com")
    monkeypatch.setenv("CONFLUENCE_API_TOKEN", "secret")

    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        if request["path"] == "/api/v2/spaces":
            return {"results": [{"id": "123", "key": "ARCH", "name": "Architecture", "homepageId": "100"}]}
        if request["path"] == "/api/v2/pages":
            return {
                "results": [
                    {
                        "id": "300",
                        "title": "Decision Record",
                        "parentId": "901",
                        "_links": {"webui": "/spaces/ARCH/pages/300/Decision+Record"},
                        "body": {"storage": {"value": "<p>Decision under nested folders.</p>"}},
                    },
                ],
                "_links": {},
            }
        if request["path"] == "/api/v2/pages/100/direct-children":
            return {"results": [{"id": "900", "title": "Architecture Root", "type": "folder", "parentId": "100"}]}
        if request["path"] == "/api/v2/folders/900/direct-children":
            return {"results": [{"id": "901", "title": "Decisions", "type": "folder", "parentId": "900"}]}
        if request["path"].endswith("/direct-children"):
            return {"results": []}
        raise AssertionError(request)

    items = iter_confluence_items(source, fetch_json=fetch_json)

    root = next(item for item in items if item.title == "Architecture Root")
    nested = next(item for item in items if item.title == "Decisions")
    page = next(item for item in items if item.title == "Decision Record")
    assert root.structure_type == "folder"
    assert root.category == "Architecture Root"
    assert nested.parent_key == "900"
    assert nested.category == "Architecture Root"
    assert page.parent_key == "901"
    assert page.category == "Architecture Root"


def test_iter_confluence_items_uses_ancestors_when_parent_page_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = SourceConfig(key="work", name="Work Confluence", type="confluence", settings={"space_keys": ["ARCH"]})
    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://example.atlassian.net/wiki")
    monkeypatch.setenv("CONFLUENCE_EMAIL", "rich@example.com")
    monkeypatch.setenv("CONFLUENCE_API_TOKEN", "secret")

    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        if request["path"] == "/api/v2/spaces":
            return {"results": [{"id": "123", "key": "ARCH", "name": "Architecture", "homepageId": "100"}]}
        if request["path"] == "/api/v2/pages":
            return {"results": [{"id": "300", "title": "Nested Decision", "parentId": "999", "body": {"storage": {"value": "<p>Decision</p>"}}}], "_links": {}}
        if request["path"] == "/api/v2/pages/100/direct-children":
            return {"results": [{"id": "200", "title": "Architecture Root", "type": "folder"}]}
        if request["path"].endswith("/direct-children"):
            return {"results": []}
        if request["path"] == "/api/v2/pages/300/ancestors":
            return {"results": [{"id": "100"}, {"id": "200"}, {"id": "999"}]}
        raise AssertionError(request)

    items = iter_confluence_items(source, fetch_json=fetch_json)

    page = next(item for item in items if item.item_key == "300")
    assert page.category == "Architecture Root"


def test_confluence_direct_children_retries_transient_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    attempts = 0

    def fetch_json(_base_url: str, _request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise ConfluenceError("temporary TLS failure")
        return {"results": [{"id": "200", "title": "Child"}]}

    monkeypatch.setattr("lazylens.indexers.confluence.time.sleep", lambda _delay: None)
    assert confluence_direct_children("https://example.test", {}, fetch_json, "100") == [{"id": "200", "title": "Child"}]
    assert attempts == 3


def test_iter_confluence_items_requires_default_token(monkeypatch: pytest.MonkeyPatch) -> None:
    source = SourceConfig(
        key="work",
        name="Work Confluence",
        type="confluence",
        settings={
            "space_keys": ["ARCH"],
        },
    )
    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://example.atlassian.net/wiki")
    monkeypatch.setenv("CONFLUENCE_EMAIL", "rich@example.com")
    monkeypatch.delenv("CONFLUENCE_API_TOKEN", raising=False)

    with pytest.raises(ConfluenceError, match="CONFLUENCE_API_TOKEN"):
        iter_confluence_items(source, fetch_json=lambda *_args: {})


def test_iter_confluence_items_supports_custom_token_env(monkeypatch: pytest.MonkeyPatch) -> None:
    source = SourceConfig(
        key="work",
        name="Work Confluence",
        type="confluence",
        settings={
            "base_url": "https://example.atlassian.net/wiki",
            "email": "rich@example.com",
            "api_token_env": "CUSTOM_CONFLUENCE_TOKEN",
            "space_ids": ["123"],
        },
    )
    monkeypatch.setenv("CUSTOM_CONFLUENCE_TOKEN", "secret")

    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        assert request["path"] == "/api/v2/pages"
        return {"results": []}

    assert iter_confluence_items(source, fetch_json=fetch_json) == []


def test_iter_confluence_refresh_skips_body_fetch_for_unchanged_page(monkeypatch: pytest.MonkeyPatch) -> None:
    source = SourceConfig(
        key="work",
        name="Work Confluence",
        type="confluence",
        settings={
            "space_keys": ["ARCH"],
        },
    )
    existing = SearchResult(
        id=1,
        source_key="work",
        item_key="456",
        title="API Decision",
        url="https://example.atlassian.net/wiki/spaces/ARCH/pages/456/API+Decision",
        path="ARCH/API Decision",
        content_type="text/html",
        modified_at="2026-07-16T12:00:00.000Z",
        owner="abc",
        category="API Decision",
        container="Architecture",
        snippet="Previously indexed context.",
        rank=0.0,
        parent_key="",
        structure_type="page",
    )
    monkeypatch.setenv("CONFLUENCE_BASE_URL", "https://example.atlassian.net/wiki")
    monkeypatch.setenv("CONFLUENCE_EMAIL", "rich@example.com")
    monkeypatch.setenv("CONFLUENCE_API_TOKEN", "secret")
    calls: list[dict[str, Any]] = []

    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        calls.append(request)
        if request["path"] == "/api/v2/spaces":
            return {"results": [{"id": "123", "key": "ARCH", "name": "Architecture", "homepageId": "100"}]}
        if request["path"] == "/api/v2/pages":
            assert "body-format" not in request["params"]
            return {
                "results": [
                    {
                        "id": "456",
                        "title": "API Decision",
                        "parentId": None,
                        "_links": {"webui": "/spaces/ARCH/pages/456/API+Decision"},
                        "version": {"createdAt": "2026-07-16T12:00:00.000Z"},
                        "ownerId": "abc",
                    }
                ],
                "_links": {},
            }
        if request["path"].endswith("/direct-children"):
            return {"results": []}
        raise AssertionError(f"Unexpected body fetch: {request}")

    items, seen_item_keys, unchanged, complete = iter_confluence_refresh(
        source,
        existing_items={"456": existing},
        fetch_json=fetch_json,
    )

    assert items == []
    assert seen_item_keys == {"456"}
    assert unchanged == 1
    assert complete is True
    assert all(request["path"] != "/api/v2/pages/456" for request in calls)


def test_html_to_text_compacts_storage_html() -> None:
    assert html_to_text("<h1>Title</h1><p> Useful <strong>context</strong>.</p>") == "Title Useful context ."


def test_html_links_normalises_confluence_urls() -> None:
    links = html_links(
        '<a href="/wiki/spaces/ARCH/pages/123/HLD">HLD</a>'
        '<a href="/spaces/ARCH/pages/456/LLD">LLD</a>'
        '<a href="/wiki/spaces/ARCH/pages/123/HLD">HLD again</a>',
        "https://example.atlassian.net/wiki",
    )

    assert links == [
        "https://example.atlassian.net/wiki/spaces/ARCH/pages/123/HLD",
        "https://example.atlassian.net/wiki/spaces/ARCH/pages/456/LLD",
    ]


def test_html_snippet_selects_useful_paragraph() -> None:
    html = (
        "<p>Document type</p><p>Product page</p><p>Status</p><p>Candidate</p>"
        "<h1>Product page</h1>"
        "<p>lazylens is a local-first document landscape explorer for work knowledge across Confluence, SharePoint, "
        "and local folders.</p>"
    )

    assert html_snippet(html) == (
        "lazylens is a local-first document landscape explorer for work knowledge across Confluence, SharePoint, "
        "and local folders."
    )


def test_confluence_base_url_accepts_site_root_or_wiki_url() -> None:
    assert confluence_base_url("https://example.atlassian.net") == "https://example.atlassian.net/wiki"
    assert confluence_base_url("https://example.atlassian.net/wiki") == "https://example.atlassian.net/wiki"


@pytest.mark.parametrize("content_type,resource", [
    ("page", "pages"),
    ("folder", "folders"),
    ("whiteboard", "whiteboards"),
    ("database", "databases"),
    ("embed", "embeds"),
])
def test_direct_children_uses_content_type_and_follows_pagination(content_type: str, resource: str) -> None:
    calls = []
    path = f"/api/v2/{resource}/100/direct-children"
    next_path = f"/wiki{path}?cursor=next"

    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        calls.append(request)
        if request["path"] == path:
            assert request["params"] == {"limit": 250}
            return {"results": [{"id": "200"}], "_links": {"next": next_path}}
        assert request == {"path": next_path, "params": {}}
        return {"results": [{"id": "300"}]}

    assert confluence_direct_children("https://example.test/wiki", {}, fetch_json, "100", content_type=content_type) == [
        {"id": "200"}, {"id": "300"},
    ]
    assert len(calls) == 2


@pytest.mark.parametrize("ancestor_result", ["known-root", "missing-root", "unavailable", "missing-homepage", "unreadable-root"])
def test_refresh_repairs_nested_categories_or_groups_unresolved_pages(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, ancestor_result: str,
) -> None:
    source = SourceConfig(key="work", name="Work", type="confluence", settings={
        "space_keys": ["ARCH"], "base_url": "https://example.test/wiki", "email": "test@example.test",
    })
    monkeypatch.setenv("CONFLUENCE_API_TOKEN", "secret")
    space = {"id": "123", "key": "ARCH", "name": "Architecture", "homepageId": "100"}
    page = {
        "id": "300", "title": "AWG meeting", "parentId": "900", "type": "page",
        "body": {"storage": {"value": "<p>Meeting notes</p>"}},
        "version": {"createdAt": "2026-07-16T12:00:00.000Z"},
    }
    calls = []

    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        path = request["path"]
        calls.append(path)
        if path == "/api/v2/spaces":
            return {"results": [space]}
        if path == "/api/v2/pages":
            return {"results": [page]}
        if path == "/api/v2/pages/100/direct-children":
            nodes = [{"id": "900", "type": "folder", "title": "October", "parentId": "999"}]
            if ancestor_result == "known-root":
                nodes.append({"id": "200", "type": "folder", "title": "Architecture", "parentId": "100"})
            return {"results": nodes}
        if path.endswith("/direct-children"):
            assert "/pages/900/" not in path
            return {"results": []}
        if path == "/api/v2/pages/300/ancestors":
            if ancestor_result == "unavailable":
                raise ConfluenceError("Forbidden")
            ancestors = [{"id": "200", "type": "folder"}, {"id": "999", "type": "folder"}, {"id": "900", "type": "folder"}]
            if ancestor_result != "missing-homepage":
                ancestors.insert(0, {"id": "100", "type": "page"})
            return {"results": ancestors}
        if path == "/api/v2/folders/200":
            if ancestor_result == "unreadable-root":
                raise ConfluenceError("Not found")
            return {"id": "200", "title": "Architecture", "type": "folder"}
        raise AssertionError(request)

    monkeypatch.setattr("lazylens.indexers.confluence.fetch_confluence_json", fetch_json)
    with Index(tmp_path / "index.sqlite3") as index:
        index.upsert_source(source)
        # Reproduce an old row whose source timestamp is unchanged but category is wrong.
        old = confluence_page_to_item(source, "https://example.test/wiki", page, space, {
            "300": {"top_title": "AWG meeting"},
        })
        index.upsert_items([old])
        report = refresh_source(index, source)
        stored = index.items_by_source("work")["300"]
        expected = "Architecture" if ancestor_result in {"known-root", "missing-root"} else "Unresolved hierarchy"
        assert stored.category == expected
        assert stored.parent_key == "900"
        assert stored.snippet == "Meeting notes"
        assert stored.modified_at == old.modified_at
        categories = index.categories(source_key="work")
        assert [category.name for category in categories] == [expected]
        assert categories[0].count == 1
        assert report.changed >= 1
        assert report.removed == 0
        assert index.search("Meeting", source_key="work")[0].item_key == "300"
    assert ("/api/v2/folders/200" in calls) == (ancestor_result in {"missing-root", "unreadable-root"})


def test_hierarchy_does_not_promote_pages_with_missing_or_cyclic_ancestors() -> None:
    pages = [
        {"id": "1", "title": "Orphan", "parentId": "missing"},
        {"id": "2", "title": "Nested orphan", "parentId": "1"},
        {"id": "3", "title": "Cycle A", "parentId": "4"},
        {"id": "4", "title": "Cycle B", "parentId": "3"},
        {"id": "5", "title": "Root", "parentId": "home"},
    ]
    hierarchy = confluence_hierarchy(pages, "home")
    for key in ("1", "2", "3", "4"):
        assert hierarchy[key] == {"top_id": "", "top_title": "Unresolved hierarchy"}
    assert hierarchy["5"] == {"top_id": "5", "top_title": "Root"}


def test_direct_children_rejects_repeated_pagination_url() -> None:
    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        return {"results": [], "_links": {"next": request["path"]}}

    with pytest.raises(ConfluenceError, match="Repeated Confluence children pagination"):
        confluence_direct_children("https://example.test", {}, fetch_json, "100")


def test_direct_children_preserves_failure_after_retries(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fetch_json(_base_url: str, request: dict[str, Any], _headers: dict[str, str]) -> dict[str, Any]:
        calls.append(request)
        raise ConfluenceError("HTTP 404")

    monkeypatch.setattr("lazylens.indexers.confluence.time.sleep", lambda _delay: None)
    with pytest.raises(ConfluenceError, match="children for folder 900: HTTP 404"):
        confluence_direct_children("https://example.test", {}, fetch_json, "900", content_type="folder")
    assert len(calls) == 3


@pytest.mark.parametrize("wrapped", [False, True])
@pytest.mark.parametrize("failure", [ConnectionResetError(54, "Connection reset by peer"), TimeoutError("timed out")])
def test_fetch_confluence_json_retries_transient_transport_failures(
    monkeypatch: pytest.MonkeyPatch, wrapped: bool, failure: OSError,
) -> None:
    calls = []
    delays = []

    def urlopen(request: Any, *, timeout: int) -> BytesIO:
        calls.append(request.full_url)
        assert timeout == 30
        if len(calls) < 3:
            raise URLError(failure) if wrapped else failure
        return BytesIO(b'{"id": "300"}')

    monkeypatch.setattr("lazylens.indexers.confluence.urlopen", urlopen)
    monkeypatch.setattr("lazylens.indexers.confluence.time.sleep", delays.append)
    result = fetch_confluence_json("https://example.test/wiki", {
        "path": "/api/v2/pages/300", "params": {"body-format": "storage"},
    }, {})
    assert result == {"id": "300"}
    assert calls == ["https://example.test/wiki/api/v2/pages/300?body-format=storage"] * 3
    assert delays == [0.25, 0.5]


def test_fetch_confluence_json_reports_exhausted_connection_resets(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def urlopen(request: Any, *, timeout: int) -> None:
        calls.append(request.full_url)
        raise URLError(ConnectionResetError(54, "Connection reset by peer"))

    monkeypatch.setattr("lazylens.indexers.confluence.urlopen", urlopen)
    monkeypatch.setattr("lazylens.indexers.confluence.time.sleep", lambda _delay: None)
    with pytest.raises(ConfluenceError, match="Confluence request failed.*Connection reset by peer"):
        fetch_confluence_json("https://example.test/wiki", {"path": "/api/v2/pages/300"}, {})
    assert len(calls) == 3


@pytest.mark.parametrize("failure", [
    HTTPError("https://example.test", 401, "Unauthorized", {}, None),
    HTTPError("https://example.test", 404, "Not found", {}, None),
    URLError("certificate verify failed"),
])
def test_fetch_confluence_json_does_not_retry_permanent_failures(
    monkeypatch: pytest.MonkeyPatch, failure: URLError,
) -> None:
    calls = []
    delays = []

    def urlopen(request: Any, *, timeout: int) -> None:
        calls.append(request.full_url)
        raise failure

    monkeypatch.setattr("lazylens.indexers.confluence.urlopen", urlopen)
    monkeypatch.setattr("lazylens.indexers.confluence.time.sleep", delays.append)
    with pytest.raises(ConfluenceError):
        fetch_confluence_json("https://example.test/wiki", {"path": "/api/v2/pages/300"}, {})
    assert len(calls) == 1
    assert delays == []


def test_fetch_confluence_json_retries_reset_while_reading_body(monkeypatch: pytest.MonkeyPatch) -> None:
    class ResetResponse(BytesIO):
        def read(self) -> bytes:
            raise ConnectionResetError(54, "Connection reset by peer")

    responses = iter([ResetResponse(), BytesIO(b'{"id": "300"}')])
    monkeypatch.setattr("lazylens.indexers.confluence.urlopen", lambda *_args, **_kwargs: next(responses))
    monkeypatch.setattr("lazylens.indexers.confluence.time.sleep", lambda _delay: None)
    assert fetch_confluence_json("https://example.test/wiki", {"path": "/api/v2/pages/300"}, {}) == {"id": "300"}
