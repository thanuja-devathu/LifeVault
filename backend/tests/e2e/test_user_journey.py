"""A user's journey through the real UI: upload, search, manage files, collections, settings."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.e2e.conftest import Stack, skip_without_browser

pytestmark = [pytest.mark.e2e, skip_without_browser]

PDF = "Georgia_State_University_Graduate_Admissions.pdf"
UPLOADED = ["travel_notes.txt", "universities.csv", "budget.xlsx", PDF]


def go(page: Page, stack: Stack, path: str) -> None:
    page.goto(f"{stack.web_url}{path}")


def nav_labels(page: Page) -> list[str]:
    return page.get_by_role("navigation", name="Main").get_by_role("link").all_inner_texts()


def test_01_empty_home_and_navigation(page: Page, stack: Stack) -> None:
    go(page, stack, "/")
    expect(page.get_by_role("heading", name=re.compile("Welcome to LifeVault"))).to_be_visible()
    assert nav_labels(page) == [
        "Home",
        "Search",
        "My Files",
        "Collections",
        "Analytics",
        "Settings",
    ]
    expect(
        page.get_by_text(re.compile("upload", re.I)).first
    ).to_be_visible()  # empty-state guidance
    for label, heading in [
        ("Search", "Search"),
        ("My Files", "My Files"),
        ("Collections", "Collections"),
        ("Analytics", "Retrieval Evaluation"),
        ("Settings", "Settings"),
    ]:
        page.get_by_role("navigation", name="Main").get_by_role("link", name=label).click()
        expect(page.get_by_role("heading", name=heading, exact=True).first).to_be_visible()


def test_02_upload_with_browse_then_drag_and_drop(
    page: Page, stack: Stack, sample_files: dict[str, Path]
) -> None:
    go(page, stack, "/files/upload")
    page.set_input_files(
        "input[type=file]",
        [str(sample_files[sample_key]) for sample_key in ("txt", "csv", "xlsx", "pdf")],
    )
    for name in UPLOADED:
        expect(page.get_by_text(name).first).to_be_visible()
    # An unsupported file is rejected client-side with a reason and is not uploaded.
    page.set_input_files(
        "input[type=file]",
        files=[{"name": "tool.exe", "mimeType": "application/octet-stream", "buffer": b"MZ"}],
    )
    expect(page.get_by_text(re.compile("not supported", re.I)).first).to_be_visible()

    page.get_by_role("button", name=re.compile("upload.*index", re.I)).click()
    expect(page.get_by_text("Indexed", exact=True)).to_have_count(4, timeout=120_000)

    # Drag and drop: dispatch a real drop event carrying a File.
    page.get_by_text(re.compile("drag and drop files here", re.I)).evaluate(
        """(zone) => {
            const data = new DataTransfer();
            data.items.add(new File(['rainbows and unicorns are discussed here'], 'dropped_note.txt', {type: 'text/plain'}));
            for (const type of ['dragenter', 'dragover', 'drop']) {
              zone.dispatchEvent(new DragEvent(type, {dataTransfer: data, bubbles: true, cancelable: true}));
            }
        }"""
    )
    expect(page.get_by_text("dropped_note.txt").first).to_be_visible()
    page.get_by_role("button", name=re.compile("upload.*index", re.I)).click()
    expect(page.get_by_text("Indexed", exact=True).first).to_be_visible(timeout=120_000)


def test_03_duplicate_upload_offers_skip_or_replace(
    page: Page, stack: Stack, sample_files: dict[str, Path]
) -> None:
    go(page, stack, "/files/upload")
    page.set_input_files("input[type=file]", str(sample_files["txt"]))
    page.get_by_role("button", name=re.compile("upload.*index", re.I)).click()
    expect(page.get_by_text(re.compile("already indexed", re.I)).first).to_be_visible()
    expect(page.get_by_role("button", name="Skip")).to_be_visible()
    expect(page.get_by_role("button", name="Replace")).to_be_visible()
    page.get_by_role("button", name="Skip").click()


def test_04_my_files_filter_rename_reindex_download_delete(page: Page, stack: Stack) -> None:
    go(page, stack, "/files")
    rows = page.locator("tbody tr")
    expect(rows).to_have_count(5)
    page.get_by_role("searchbox", name="Search files by name").fill("budget")
    expect(rows).to_have_count(1)
    page.get_by_role("searchbox", name="Search files by name").fill("")
    expect(rows).to_have_count(5)

    page.get_by_role("button", name="Actions for dropped_note.txt").click()
    page.get_by_role("menuitem", name="Rename").click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("textbox").fill("rainbows.pdf")  # wrong extension -> rejected
    dialog.get_by_role("button", name=re.compile("rename|save", re.I)).click()
    expect(dialog.get_by_text(re.compile("extension", re.I)).first).to_be_visible()
    dialog.get_by_role("textbox").fill("rainbows.txt")
    dialog.get_by_role("button", name=re.compile("rename|save", re.I)).click()
    expect(page.get_by_role("link", name="rainbows.txt")).to_be_visible()

    page.get_by_role("button", name="Actions for rainbows.txt").click()
    page.get_by_role("menuitem", name="Re-index").click()
    expect(page.get_by_text("Indexed", exact=True)).to_have_count(5, timeout=60_000)

    with page.expect_download() as download:
        page.get_by_role("button", name="Actions for rainbows.txt").click()
        page.get_by_role("menuitem", name="Download").click()
    assert download.value.suggested_filename == "rainbows.txt"

    page.get_by_role("button", name="Actions for rainbows.txt").click()
    page.get_by_role("menuitem", name="Delete").click()
    page.get_by_role("dialog").get_by_role("button", name="Delete").click()
    expect(rows).to_have_count(4)


def test_05_search_highlights_and_opens_the_source_location(page: Page, stack: Stack) -> None:
    go(page, stack, "/search?q=IELTS+requirement")
    first = page.get_by_role("link", name=re.compile("Georgia_State")).first
    expect(first).to_be_visible()
    expect(page.locator("mark").first).to_be_visible()
    expect(page.get_by_text(re.compile(r"ranking score", re.I)).first).to_be_visible()
    first.click()
    expect(page).to_have_url(re.compile(r"/documents/.+page=1"))
    expect(page.locator("iframe, object").first).to_be_visible()
    expect(page.get_by_role("tab", name="Matches")).to_be_visible()

    # PDF controls drive the embedded viewer (page fragment and zoom) without claiming more.
    toolbar = page.get_by_role("toolbar", name="PDF controls")
    toolbar.get_by_role("button", name="Next page").click()
    expect(page.locator("iframe[src*='page=2'], object[data*='page=2']")).to_have_count(1)
    toolbar.get_by_role("button", name="Previous page").click()
    expect(page.locator("iframe[src*='page=1'], object[data*='page=1']")).to_have_count(1)
    toolbar.get_by_role("button", name="Zoom in").click()
    expect(toolbar.get_by_text(re.compile(r"1[2-9]\d%|[2-9]\d\d%"))).to_be_visible()

    # Keyword mode is strict; semantic/hybrid always return the nearest chunks.
    go(page, stack, "/search?q=zzzqqq+nonexistent&mode=keyword")
    expect(page.get_by_text(re.compile("no (results|files)", re.I)).first).to_be_visible()


def test_06_ai_answer_reports_a_clear_message_when_ollama_is_down(page: Page, stack: Stack) -> None:
    go(page, stack, "/search?q=What+IELTS+score+is+required")
    page.get_by_role("button", name="Ask question").click()
    expect(
        page.get_by_text(re.compile("ollama|local (ai )?service|unavailable", re.I)).first
    ).to_be_visible()
    expect(page.get_by_role("link", name=re.compile("settings|about", re.I)).first).to_be_visible()
    expect(
        page.get_by_role("link", name=re.compile("Georgia_State")).first
    ).to_be_visible()  # search still works


def test_07_collections_create_add_files_and_delete_keeps_files(page: Page, stack: Stack) -> None:
    go(page, stack, "/collections")
    page.get_by_role("button", name="University").click()  # suggestion only prefills
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_role("textbox").first).to_have_value("University")
    dialog.get_by_role("button", name=re.compile("^create", re.I)).click()
    expect(page.get_by_role("heading", name="University")).to_be_visible()
    expect(page.get_by_text("0 files")).to_be_visible()

    page.get_by_role("button", name="Actions for University").click()
    page.get_by_role("menuitem", name=re.compile("add files", re.I)).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_role("checkbox", name=re.compile("Georgia_State")).check()
    dialog.get_by_role("button", name=re.compile("^add", re.I)).click()
    expect(page.get_by_text("1 file", exact=True)).to_be_visible()

    go(page, stack, "/search?q=IELTS")
    page.get_by_label("Collection").select_option(label="University")
    expect(page.get_by_role("link", name=re.compile("Georgia_State")).first).to_be_visible()

    go(page, stack, "/collections")
    page.get_by_role("button", name="Actions for University").click()
    page.get_by_role("menuitem", name="Delete").click()
    expect(
        page.get_by_text(re.compile("not (be )?deleted|will not delete|files are not", re.I)).first
    ).to_be_visible()
    page.get_by_role("dialog").get_by_role("button", name="Delete").click()
    expect(page.get_by_role("heading", name="University")).to_have_count(0)
    go(page, stack, "/files")
    expect(page.get_by_role("link", name=PDF)).to_be_visible()


def test_08_analytics_dataset_import_and_run(page: Page, stack: Stack) -> None:
    go(page, stack, "/analytics")
    expect(page.get_by_text(re.compile("no evaluation dataset", re.I))).to_be_visible()
    page.get_by_role("button", name="+ New dataset").click()
    dataset = (
        '{"name":"e2e","queries":['
        f'{{"query":"IELTS requirement","relevant_filenames":["{PDF}"]}},'
        '{"query":"hotel confirmation number","relevant_filenames":["travel_notes.txt"]}]}'
    )
    page.get_by_role("dialog").get_by_label("Dataset JSON").fill(dataset)
    page.get_by_role("dialog").get_by_role("button", name="Create dataset").click()
    page.get_by_role("button", name="Run evaluation").first.click()
    expect(page.get_by_text("Method comparison")).to_be_visible(timeout=60_000)
    expect(page.locator("svg.recharts-surface").first).to_be_visible()
    expect(page.get_by_text(re.compile(r"Precision@5"))).not_to_have_count(0)


def test_09_settings_persist_and_warn_before_reindexing(page: Page, stack: Stack) -> None:
    go(page, stack, "/settings/general")
    toggle = page.get_by_role("switch", name="Keep search history")
    before = toggle.get_attribute("aria-checked")
    toggle.click()
    page.reload()
    assert (
        page.get_by_role("switch", name="Keep search history").get_attribute("aria-checked")
        != before
    )
    page.get_by_role("switch", name="Keep search history").click()  # restore

    page.get_by_label("Theme").select_option("dark")
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.reload()
    expect(page.locator("html")).to_have_attribute("data-theme", "dark")
    page.get_by_label("Theme").select_option("light")

    go(page, stack, "/settings/indexing")
    page.get_by_label("Chunk target size (tokens)").fill("300")
    page.get_by_role("button", name="Save changes").click()
    dialog = page.get_by_role("dialog")
    expect(dialog.get_by_text(re.compile("re-index", re.I)).first).to_be_visible()
    for name in ("Save & re-index all", "Save only", "Cancel"):
        expect(dialog.get_by_role("button", name=name)).to_be_visible()
    dialog.get_by_role("button", name="Cancel").click()
    page.reload()
    expect(page.get_by_label("Chunk target size (tokens)")).to_have_value("500")

    go(page, stack, "/settings/storage")
    expect(page.get_by_text(re.compile("backup", re.I)).first).to_be_visible()
    go(page, stack, "/settings/about")
    expect(page.get_by_text(re.compile("ollama", re.I)).first).to_be_visible()


@pytest.mark.parametrize("width", [390, 820])
def test_10_layout_works_on_narrow_screens(page: Page, stack: Stack, width: int) -> None:
    page.set_viewport_size({"width": width, "height": 900})
    document_id = page.request.get(f"{stack.api_url}/api/v1/documents?q=universities").json()[
        "items"
    ][0]["id"]
    paths = [
        "/",
        "/search?q=IELTS",
        "/files",
        "/collections",
        "/analytics",
        "/settings/general",
        "/settings/indexing",
        "/settings/storage",
        "/settings/about",
        "/files/upload",
        f"/documents/{document_id}",
    ]
    overflowing = []
    for path in paths:
        go(page, stack, path)
        page.wait_for_load_state("networkidle")
        overflow = page.evaluate(
            "document.documentElement.scrollWidth - document.documentElement.clientWidth"
        )
        if overflow > 1:
            overflowing.append(f"{path} (+{overflow}px)")
        expect(page.get_by_role("navigation", name="Main")).to_be_visible()
    assert not overflowing, f"horizontal overflow at {width}px: {overflowing}"


def test_11_keyboard_focus_is_visible(page: Page, stack: Stack) -> None:
    go(page, stack, "/")
    expect(page.get_by_role("navigation", name="Main")).to_be_visible()
    seen = set()
    for _ in range(6):  # tab through the first controls: each must show a focus indicator
        page.keyboard.press("Tab")
        focused = page.evaluate(
            """() => { const el = document.activeElement;
                       const style = getComputedStyle(el);
                       return {tag: el.tagName, outline: style.outlineStyle, width: style.outlineWidth}; }"""
        )
        assert focused["tag"] != "BODY"
        assert focused["outline"] != "none" and focused["width"] != "0px", focused
        seen.add(focused["tag"])
    assert "A" in seen
