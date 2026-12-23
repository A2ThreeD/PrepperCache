# PrepperCache
# Copyright (c) 2026 Aaron Morris / A2ThreeD.
# Browser smoke checks using local pages and deterministic fixtures.

from datetime import datetime, timedelta, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import re
import threading
import unittest

from playwright.sync_api import expect, sync_playwright


ROOT = Path(__file__).resolve().parents[1]


class PortalFiles(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        if path.startswith("/images/"):
            return super().translate_path(path).replace("/web/images/", "/images/", 1)
        return super().translate_path(path)

    def log_message(self, *args):
        pass


class BrowserSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        server = ThreadingHTTPServer(("127.0.0.1", 0), partial(PortalFiles, directory=ROOT / "web"))
        cls.addClassCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.shutdown)
        cls.origin = f"http://127.0.0.1:{server.server_port}"
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        cls.browser = playwright.chromium.launch()
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.context = self.browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        self.addCleanup(self.context.close)
        self.page = self.context.new_page()
        self.page.set_default_timeout(6000)
        self.jobs = {"status": "idle"}
        self.completed_setup = True
        self.posts = []
        self.content_profile = "essential"
        self.page.route("**/api/**", self.api_fixture)

    def api_fixture(self, route):
        path = route.request.url.split("?", 1)[0].removeprefix(self.origin)
        if route.request.method != "GET":
            self.posts.append(path)
            route.fulfill(status=405, json={"error": "Smoke tests cannot change settings."})
            return

        disk = {"total_bytes": 16_000_000_000, "used_bytes": 4_000_000_000, "free_bytes": 12_000_000_000}
        fixture = {
            "/api/admin/session": {"enabled": False, "authenticated": True},
            "/api/state": {"setup_complete": self.completed_setup, "profile": {}, "storage": {"disk": disk}},
            "/api/connections": {
                "hostname": "cabin.local",
                "lan": [{"interface": "eth0", "address": "192.168.4.28"}],
                "hotspot": {"enabled": True, "ssid": "Cabin Wi-Fi", "address": "10.7.0.1", "configured": "10.7.0.1"},
            },
            "/api/apply": self.jobs,
            "/api/maps/sync": {"status": "idle"},
            "/api/content": {"mode": "full", "profile": self.content_profile, "installed_count": 4, "automatic_updates": {"enabled": False}},
            "/api/content/catalog": {
                "items": [{
                    "path": "test/handbook.zim", "name": "handbook.zim", "category": "test",
                    "size_bytes": 1_000_000_000, "installed": False
                }],
                "source": {"label": "Test catalog"}, "cache_available": True, "fetched_at": 1760000000
            },
        }
        route.fulfill(json=fixture.get(path, {}))

    def test_setup_opens_on_an_unconfigured_device(self):
        self.completed_setup = False
        self.page.goto(self.origin)
        expect(self.page.get_by_role("heading", name="PrepperCache Setup")).to_be_visible()
        expect(self.page.locator("#dashboard-view")).to_be_hidden()
        self.page.locator("#next-step-button").click()
        expect(self.page.locator(".step-panel.active")).to_contain_text("Wikipedia")

    def test_optional_admin_password_can_be_enabled_unlocked_and_disabled(self):
        session = {"enabled": False, "authenticated": True}

        def admin(route):
            action = route.request.url.split("/")[-1]
            if action == "password":
                session.update(enabled=route.request.post_data_json["enabled"], authenticated=True)
            elif action == "logout":
                session["authenticated"] = False
            elif action == "login":
                if route.request.post_data_json != {"password": "test password"}:
                    route.fulfill(status=403, json={"error": "Incorrect admin password."})
                    return
                session["authenticated"] = True
            route.fulfill(json=session)

        self.page.route("**/api/admin/*", admin)
        self.page.goto(self.origin + "/admin/#system")
        checkbox = self.page.get_by_label("Require an admin password")
        indicator = self.page.locator("#admin-protection-status")
        save = self.page.get_by_role("button", name="Save Admin Access")
        expect(indicator).to_have_attribute("data-tone", "error")
        expect(save).not_to_have_class(re.compile(r"\bprimary\b"))
        expect(checkbox).not_to_be_checked()
        checkbox.check()
        expect(save).to_have_class(re.compile(r"\bprimary\b"))
        expect(indicator).to_have_attribute("data-tone", "error")
        self.page.get_by_label("New admin password").fill("test password")
        self.page.get_by_label("Confirm admin password").fill("different password")
        self.page.get_by_role("button", name="Save Admin Access").click()
        expect(self.page.locator("#admin-password-status")).to_have_text("The new passwords do not match.")
        self.page.get_by_label("Confirm admin password").fill("test password")
        self.page.get_by_role("button", name="Save Admin Access").click()
        expect(self.page.locator("#admin-password-status")).to_have_text("Admin password saved.")
        expect(indicator).to_have_attribute("data-tone", "good")
        expect(save).not_to_have_class(re.compile(r"\bprimary\b"))
        self.page.get_by_label("New admin password").fill("new test password")
        expect(save).to_have_class(re.compile(r"\bprimary\b"))
        self.page.get_by_label("New admin password").clear()
        expect(save).not_to_have_class(re.compile(r"\bprimary\b"))

        self.page.get_by_role("button", name="Sign Out").click()
        expect(self.page.locator("#admin-settings")).to_be_hidden()
        expect(self.page.locator("#admin-login-form input")).to_have_count(1)
        self.page.get_by_label("Admin password", exact=True).fill("wrong password")
        self.page.get_by_role("button", name="Login").click()
        expect(self.page.locator("#admin-gate-status")).to_have_text("Incorrect admin password.")
        self.page.get_by_label("Admin password", exact=True).fill("test password")
        self.page.get_by_role("button", name="Login").click()
        expect(checkbox).to_be_checked()

        checkbox.uncheck()
        expect(save).to_have_class(re.compile(r"\bprimary\b"))
        expect(indicator).to_have_attribute("data-tone", "good")
        self.page.get_by_label("Current admin password").fill("test password")
        self.page.get_by_role("button", name="Save Admin Access").click()
        expect(self.page.locator("#admin-password-status")).to_have_text("Admin password protection is off.")
        expect(indicator).to_have_attribute("data-tone", "error")
        expect(save).not_to_have_class(re.compile(r"\bprimary\b"))
        self.page.reload()
        expect(self.page.get_by_role("heading", name="Admin Access")).to_be_visible()

    def test_locked_admin_leaves_home_dashboard_available(self):
        self.page.route("**/api/state", lambda route: route.fulfill(json={"admin_locked": True}))
        self.page.route("**/api/apply", lambda route: route.fulfill(status=401, json={}))
        self.page.goto(self.origin)
        expect(self.page.locator("#dashboard-view")).to_be_visible()
        expect(self.page.get_by_role("button", name="Search", exact=True)).to_be_visible()
        self.page.goto(self.origin + "/?mode=setup")
        expect(self.page).to_have_url(self.origin + "/admin/")

    def test_settings_links_back_refresh_and_download_review(self):
        self.page.goto(self.origin + "/admin/#about")
        expect(self.page.get_by_role("heading", name="About PrepperCache")).to_be_visible()
        menu = self.page.get_by_role("button", name="Menu")
        nav = self.page.get_by_role("navigation", name="Settings sections")
        menu.click()
        expect(nav).to_be_visible()
        # The CSS-generated navigation icon is part of Chromium’s accessible name.
        nav.locator('a[href="#content"]').click()
        expect(self.page).to_have_url(self.origin + "/admin/#content")
        expect(nav).to_be_hidden()
        expect(self.page.get_by_role("heading", name="Installed Content")).to_be_visible()
        self.page.go_back()
        expect(self.page).to_have_url(self.origin + "/admin/#about")
        expect(self.page.get_by_role("heading", name="About PrepperCache")).to_be_visible()
        expect(menu).to_have_attribute("aria-expanded", "false")
        self.page.go_forward()
        expect(self.page).to_have_url(self.origin + "/admin/#content")
        expect(self.page.get_by_role("heading", name="Installed Content")).to_be_visible()
        expect(nav).to_be_hidden()
        self.page.reload()
        expect(self.page.get_by_role("heading", name="Installed Content")).to_be_visible()
        expect(self.page.locator("#content-progress-shell")).to_be_hidden()
        expect(self.page.locator("#content-local-list")).to_be_visible()
        self.page.locator("#toggle-add-content-button").click()
        expect(self.page.locator("#content-local-list")).to_be_hidden()
        expect(self.page.locator("#zim-catalog-list input[type=checkbox]")).to_be_visible()
        self.page.locator("#zim-catalog-list input[type=checkbox]").check()
        self.page.locator("#download-selected-zims-button").click()
        review = self.page.get_by_role("dialog")
        expect(review).to_be_visible()
        expect(review).to_contain_text("handbook.zim")
        expect(review).to_contain_text("free afterward")
        review.get_by_role("button", name="Back").click()
        expect(review).to_be_hidden()
        self.assertEqual(self.posts, [])

    def test_catalog_saved_browsing_and_manual_refresh(self):
        requests = []
        cached = {"items": [
            {"name": "guide_en_2026-01.zim", "path": "guides/guide_en_2026-01.zim", "category": "guides", "size_bytes": 100}
        ], "source": {"label": "Test"}, "fetched_at": 1760000000, "cache_available": True, "stale": True}
        def catalog(route):
            requests.append(route.request.url)
            result = dict(cached)
            if "?refresh=1" in route.request.url:
                result["error"] = "Mirror unavailable"
            route.fulfill(json=result)
        self.page.route(re.compile(r"/api/content/catalog(?:\?refresh=1)?$"), catalog)
        self.page.goto(self.origin + "/admin/#content-add")
        expect(self.page.locator(".zim-catalog-checkbox")).to_have_count(1)
        expect(self.page.locator("#zim-category-filter option")).to_have_count(2)
        expect(self.page.locator("#zim-catalog-source")).to_contain_text("Last successful check:")
        self.assertTrue(requests and all("refresh=1" not in url for url in requests))
        self.page.locator("#zim-catalog-filter").fill("unmatched")
        expect(self.page.locator("#zim-catalog-list")).to_contain_text("match the selected filters")
        self.page.locator("#zim-catalog-filter").fill("")
        self.page.locator(".zim-catalog-checkbox").check()
        self.page.locator("#refresh-zim-catalog-button").click()
        expect(self.page.locator("#zim-catalog-feedback")).to_contain_text("Mirror unavailable")
        expect(self.page.locator("#zim-catalog-feedback")).to_contain_text("Saved results are still available")
        expect(self.page.locator("#zim-catalog-note")).to_contain_text("Mirror unavailable")
        expect(self.page.locator(".zim-catalog-checkbox")).to_be_checked()
        self.assertEqual(sum("?refresh=1" in url for url in requests), 1)
        self.page.reload()
        expect(self.page.locator(".zim-catalog-checkbox")).to_have_count(1)
        self.assertEqual(sum("?refresh=1" in url for url in requests), 1)

    def test_online_catalog_button_stays_checking_until_refresh_finishes(self):
        cached = {"items": [{"name": "guide_en_2026-01.zim", "path": "guides/guide_en_2026-01.zim",
                             "category": "guides", "size_bytes": 100}],
                  "source": {"label": "Test"}, "cache_available": True, "fetched_at": 1760000000}
        state = {"checking": False, "polls": 0}
        def catalog(route):
            payload = dict(cached)
            if "?refresh=1" in route.request.url:
                state["checking"] = True
            elif state["checking"]:
                state["polls"] += 1
                if state["polls"] >= 2:
                    state["checking"] = False
                    cached["fetched_at"] += 1000
                    payload = dict(cached)
            route.fulfill(json={**payload, "refreshing": state["checking"]})
        self.page.route(re.compile(r"/api/content/catalog(?:\?refresh=1)?$"), catalog)
        self.page.goto(self.origin + "/admin/#content-add")
        expect(self.page.locator(".zim-catalog-checkbox")).to_have_count(1)
        button = self.page.locator("#refresh-zim-catalog-button")
        expect(button).to_be_enabled()
        self.page.evaluate("""() => {
          const button = document.getElementById("refresh-zim-catalog-button");
          window.catalogLabels = [];
          new MutationObserver(() => window.catalogLabels.push(button.textContent))
            .observe(button, {childList: true, characterData: true, subtree: true});
        }""")
        button.click()
        expect(button).to_have_text("Checking…")
        expect(self.page.locator("#zim-catalog-feedback")).to_contain_text("Checking the online catalog")
        expect(self.page.locator("#zim-catalog-feedback")).to_contain_text("Online catalog check complete", timeout=12000)
        expect(button).to_have_text("Check Online Catalog")
        expect(button).to_be_enabled()
        self.assertNotIn("Loading saved catalog…", self.page.evaluate("window.catalogLabels"))
        self.assertEqual(state["polls"], 2)

    def test_catalog_first_visit_requires_explicit_online_check(self):
        requests = []
        def catalog(route):
            requests.append(route.request.url)
            route.fulfill(json={"items": [], "cache_available": False, "fetched_at": None})
        self.page.route(re.compile(r"/api/content/catalog(?:\?refresh=1)?$"), catalog)
        self.page.goto(self.origin + "/admin/#content-add")
        expect(self.page.locator("#zim-catalog-list")).to_contain_text("No saved catalog yet")
        self.assertTrue(requests and all("refresh=1" not in url for url in requests))
        self.page.locator("#refresh-zim-catalog-button").click()
        expect(self.page.locator("#refresh-zim-catalog-button")).to_be_enabled()
        self.assertEqual(sum("?refresh=1" in url for url in requests), 1)

    def test_library_filters_drive_capacity_and_update_preview(self):
        gb = 1024**3
        content = {
            "mode": "full", "profile": "standard", "automatic_updates": {"enabled": False},
            "installed_count": 2, "installed_size_bytes": 3 * gb, "install_dir": "/media/SSD/library",
            "install_destinations": [
                {"path": "/library", "location": "internal", "label": "Internal",
                 "size_bytes": 16 * gb, "used_bytes": 6 * gb, "free_bytes": 10 * gb},
                {"path": "/media/SSD/library", "location": "external", "label": "USB SSD",
                 "size_bytes": 64 * gb, "used_bytes": 4 * gb, "free_bytes": 60 * gb},
            ],
            "installed_items": [
                {"name": "guide_en_2026-01.zim", "location": "internal", "size_bytes": gb},
                {"name": "wikimed_en_2026-01.zim", "location": "external", "size_bytes": 2 * gb,
                 "resolved_path": "/media/SSD/library/wikimed_en_2026-01.zim"},
            ],
        }
        self.page.route("**/api/content", lambda route: route.fulfill(json=content))
        self.page.route(re.compile(r"/api/content/catalog(?:\?refresh=1)?$"), lambda route: route.fulfill(json={
            "source": {"label": "Test"}, "items": [
                {"name": name, "path": "test/" + name, "category": "test", "size_bytes": gb}
                for name in ["guide_en_2026-02.zim", "guide_en_2026-04.zim", "wikimed_en_2025-04.zim"]
            ]
        }))
        self.page.goto(self.origin + "/admin/#content")
        expect(self.page.locator("#content-metrics")).to_contain_text("60.0 GB")
        expect(self.page.locator("#content-drives > div")).to_contain_text(["1.0 GB content", "2.0 GB content"])
        self.page.locator("#local-search").fill("wikimed")
        expect(self.page.locator(".zim-installed-entry")).to_have_count(1)
        self.page.locator(".local-zim-checkbox").check()
        self.page.locator("#local-search").fill("")
        self.page.locator("#local-drive").select_option(label="Internal")
        expect(self.page.locator("#content-local-list")).not_to_contain_text("wikimed")
        expect(self.page.locator("#local-total")).to_contain_text("1 selected")
        self.page.locator("#clear-local-zims-button").click()
        expect(self.page.locator("#local-selection")).to_be_hidden()
        self.page.locator("#check-editions").click()
        review = self.page.get_by_role("dialog")
        expect(review).to_contain_text("guide_en_2026-04.zim")
        expect(review).not_to_contain_text("guide_en_2026-02.zim")
        review.get_by_role("button", name="Back").click()
        self.page.locator("#toggle-add-content-button").click()
        self.page.locator("#select-all-zims-button").click()
        expect(self.page.locator("#download-total")).to_contain_text("2 selected · 1 to download · 1.0 GB")
        self.page.locator("#toggle-add-content-button").click()
        expect(self.page.locator("#installed-zim-files")).to_be_visible()
        for width in (390, 1280):
            self.page.set_viewport_size({"width": width, "height": 844})
            self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        expect(self.page.locator('.section-tabs a[href="#content"]')).to_have_attribute("aria-current", "page")
        self.assertEqual(self.posts, [])

    def test_usb_import_from_content_requires_explicit_confirmation(self):
        self.page.route("**/api/files/zim-import", lambda route: route.fulfill(json={
            "drives": [{"display_name": "Backup", "path": "/dev/sda1"}],
            "libraries": [{"label": "Internal", "path": "/library", "selected": True}],
        }))
        self.page.goto(self.origin + "/admin/#content")
        self.page.locator("#toggle-add-content-button").click()
        self.page.get_by_role("button", name="Import from USB").click()
        self.page.get_by_role("button", name="Choose USB Drive").click()
        expect(self.page.locator("#zim-import-dialog")).to_be_visible()
        expect(self.page.locator("#zim-import-library")).to_have_value("/library")
        self.page.locator("#zim-import-cancel").click()
        expect(self.page.locator("#zim-import-dialog")).to_be_hidden()
        self.assertEqual(self.posts, [])

    def test_content_set_review_blocks_oversized_download_and_requires_downgrade_confirmation(self):
        self.content_profile = "standard"

        def content_set(route):
            too_large = route.request.url.endswith("comprehensive")
            route.fulfill(json={
                "download_count": int(too_large), "required_bytes": 2 * 1024**3, "unknown_sizes": 0,
                "problem": "Not enough free space." if too_large else None,
                "disks": [{"destinations": ["/library"], "required_bytes": 2 * 1024**3, "free_bytes": 1024**3}] if too_large else [],
                "downgrade": not too_large, "review_id": "preview-123",
                "added_titles": ["Repair Manual"] if too_large else [],
                "remove_files": [{"path": "/library/extra.zim"}], "remove_bytes": 1024**3,
            })

        self.page.route("**/api/content/set?profile=*", content_set)
        self.jobs = {
            "status": "succeeded", "action": "refresh-content", "download_failed": 1,
            "failed_download_names": ["handbook.zim"], "finished_at": datetime.now(timezone.utc).isoformat(),
        }
        self.page.goto(self.origin + "/admin/#content")
        expect(self.page.locator("#content-failed-files")).to_contain_text("handbook.zim")
        expect(self.page.get_by_role("button", name="Standard", exact=True)).to_have_attribute("aria-pressed", "true")
        self.page.get_by_role("button", name="Comprehensive", exact=True).click()
        review = self.page.get_by_role("dialog")
        expect(review).to_contain_text("Not enough free space")
        expect(review.get_by_role("button", name="Apply Content Set")).to_be_disabled()
        review.get_by_text("What’s included in addition to your current set").click()
        expect(review.get_by_text("Repair Manual")).to_be_visible()
        review.get_by_role("button", name="Cancel").click()
        self.page.get_by_role("button", name="Essential", exact=True).click()
        confirm = review.get_by_role("button", name="Confirm Downgrade")
        expect(confirm).to_be_disabled()
        review.get_by_text("Files to remove", exact=False).click()
        expect(review.get_by_text("/library/extra.zim")).to_be_visible()
        review.get_by_role("checkbox").check()
        expect(confirm).to_be_enabled()
        self.assertEqual(self.posts, [])

    def test_download_and_indexing_failures_have_separate_recovery_steps(self):
        self.jobs = {
            "status": "succeeded", "action": "refresh-content", "can_retry_download": True,
            "failed_download_names": ["interrupted.zim"],
            "rejected_zim_names": ["broken.zim", "old.zim"],
        }
        self.page.goto(self.origin + "/admin/#content")
        downloads = self.page.get_by_role("list", name="Failed downloads")
        rejected = self.page.get_by_role("list", name="Files Kiwix could not index")
        expect(downloads.get_by_role("listitem")).to_have_text(["interrupted.zim"])
        expect(rejected.get_by_role("listitem")).to_have_text(["broken.zim", "old.zim"])
        expect(self.page.get_by_role("button", name="Resume Content Download")).to_be_visible()
        expect(self.page.locator("#content-index-issues")).to_contain_text("Rebuild Kiwix Library")

    def test_interrupted_content_can_be_resumed_from_settings(self):
        self.jobs = {
            "status": "running", "action": "change-content-set", "can_retry_download": True,
        }

        def resume(route):
            self.assertEqual(route.request.method, "POST")
            self.jobs = {"status": "running", "action": "change-content-set", "can_retry_download": False}
            route.fulfill(status=202, json=self.jobs)

        self.page.route("**/api/content/resume-download", resume)
        self.page.goto(self.origin + "/admin/#content")
        expect(self.page.locator("#content-action-status")).to_contain_text("Content download interrupted")
        button = self.page.get_by_role("button", name="Resume Content Download")
        button.click()
        expect(button).to_be_hidden()
        expect(self.page.locator("#content-action-status")).to_contain_text("Working on your content")

    def test_files_search_selection_and_folder_navigation(self):
        roots = [{"id": "media", "label": "Media", "path": "/media"}]
        def entry(name, folder=False):
            return {"name": name, "path": "/media/" + name, "is_dir": folder,
                    "size_bytes": 0 if folder else 1024, "size_label": "1 KB", "modified_at": "2026-12-22"}
        def listing(route):
            child = "photos" in route.request.url
            route.fulfill(json={"path": "/media/photos" if child else "/media",
                                "parent_path": "/media" if child else None,
                                "entries": [] if child else [entry("photos", True), entry("notes.txt"), entry("guide.zim")],
                                "roots": roots, "usb_connected": False, "unmounted_usb": []})
        self.page.route(re.compile(r"/api/files(?:\?.*)?$"), listing)
        self.page.route("**/api/content", lambda route: route.fulfill(json={
            "install_dir": "/library/zims", "install_destinations": [{"path": "/library/zims", "label": "Internal Library", "free_bytes": 1000000}]
        }))
        self.page.goto(self.origin + "/admin/#files")
        toolbar = self.page.locator("#files-selection-toolbar")
        expect(self.page.locator("#files-results")).to_have_text("1 folder · 2 files")
        self.assertGreaterEqual(self.page.locator("#files-search").bounding_box()["height"], 44)
        expect(toolbar).to_be_hidden()
        self.page.get_by_role("radio", name="Select guide.zim").check()
        expect(toolbar).to_contain_text("guide.zim")
        expect(self.page.locator("#import-selected-zim")).to_be_visible()
        self.page.once("dialog", lambda dialog: dialog.dismiss())
        self.page.locator("#import-selected-zim").click()
        expect(self.page.locator("#files-action-status")).to_have_text("Import canceled.")
        self.page.locator("#files-search").fill("notes")
        expect(toolbar).to_be_hidden()
        expect(self.page.locator("#files-list")).not_to_contain_text("guide.zim")
        self.page.get_by_role("radio", name="Select notes.txt").check()
        expect(toolbar).to_be_visible()
        expect(self.page.locator("#import-selected-zim")).to_be_hidden()
        self.page.locator("#clear-file-selection").click()
        expect(toolbar).to_be_hidden()
        self.page.locator("#files-search").clear()
        self.page.locator("#files-list").get_by_role("button", name=re.compile("photos")).click()
        expect(self.page.locator("#files-path")).to_contain_text("photos")
        expect(self.page.locator("#files-list")).to_have_text("This folder is empty.")
        self.page.locator("#files-path").get_by_role("button", name="Media").click()
        expect(self.page.locator("#files-list")).to_contain_text("guide.zim")
        self.assertEqual(self.posts, [])

    def test_storage_groups_partitions_and_reviews_preparation(self):
        disk = {"total_bytes": 16_000_000_000, "used_bytes": 4_000_000_000, "free_bytes": 12_000_000_000}
        drive = {"path": "/dev/sda", "model": "Test USB", "transport": "usb",
                 "size_bytes": 64_000_000_000, "can_prepare": True, "disk_sequence": "42"}
        def volume(number, label):
            return {"path": f"/dev/sda{number}", "parent_path": "/dev/sda", "transport": "usb",
                    "is_partition": True, "mounted": True, "can_unmount": True, "filesystem": "ext4",
                    "label": label, "mountpoint": f"/media/{label}", "location": "external",
                    "size_bytes": 32_000_000_000, "used_bytes": 8_000_000_000, "free_bytes": 24_000_000_000}
        library = volume(1, "Library")
        maps = volume(2, "Maps")
        storage = {"disk": disk, "preppercache_bytes": 1_000_000_000,
                   "volumes": [drive, library, maps], "targets": []}
        self.page.route("**/api/system/health", lambda route: route.fulfill(json={"storage": storage}))
        def destination_fixture(target):
            path = target["mountpoint"] + "/data"
            payload = {"install_dir": path, "install_destinations": [{"path": path, "label": target["label"]}]}
            # Playwright supplies the request as a second argument to two-argument
            # callbacks; use a closure with exactly one route parameter.
            return lambda route: route.fulfill(json=payload)

        for name, target in (("content", library), ("maps", maps)):
            self.page.route(f"**/api/{name}", destination_fixture(target))
        self.page.goto(self.origin + "/admin/#storage")
        card = self.page.locator('[data-storage-device="/dev/sda"]')
        expect(card).to_have_count(1)
        expect(card.locator(".storage-volume")).to_have_count(2)
        expect(card.locator('[data-volume-path="/dev/sda1"]')).to_have_text("Library downloads")
        expect(card.locator('[data-volume-path="/dev/sda2"]')).to_have_text("Map downloads")
        expect(self.page.locator('#storage-download-destinations a[href="#content"]')).to_have_attribute("data-icon", "⌘")
        expect(self.page.locator('#storage-download-destinations a[href="#maps"]')).to_have_attribute("data-icon", "⌖")
        expect(self.page.locator("#storage-browse-internal")).to_have_attribute("data-icon", "🗂")
        expect(card.locator('[data-storage-action="browse"]').first).to_have_attribute("data-icon", "🗂")
        prepare = card.get_by_role("button", name=re.compile("Prepare for PrepperCache"))
        expect(prepare).to_be_hidden()
        card.get_by_text("Manage Drive", exact=True).click()
        prepare.click()
        dialog = self.page.locator("#usb-prepare-dialog")
        expect(dialog).to_be_visible()
        expect(dialog).to_contain_text("/dev/sda")
        expect(dialog).to_contain_text("permanently erases all partitions")
        expect(self.page.locator("#usb-prepare-confirm")).not_to_be_checked()
        self.page.locator("#usb-prepare-cancel").click()
        expect(dialog).to_be_hidden()
        self.assertEqual(self.posts, [])

    def test_file_management_rebuilds_kiwix_without_leaving_the_panel(self):
        actions = []

        def apply(route):
            if route.request.method == "POST":
                actions.append(route.request.post_data_json)
                self.jobs = {"status": "running", "action": "rebuild-library"}
                route.fulfill(status=202, json=self.jobs)
            else:
                route.fulfill(json=self.jobs)

        self.page.route("**/api/apply", apply)
        self.page.goto(self.origin + "/admin/#files")
        self.page.locator("#files-maintenance > summary").click()
        button = self.page.get_by_role("button", name="Rebuild Kiwix Library")
        expect(button).to_be_enabled()
        button.click()
        status = self.page.locator("#files-rebuild-status")
        expect(status).to_have_text("Rebuilding Kiwix library…")
        expect(button).to_be_disabled()
        self.jobs = {"status": "succeeded", "action": "rebuild-library", "rejected_zim_names": []}
        expect(status).to_have_text("Kiwix library rebuilt.", timeout=10000)
        expect(button).to_be_enabled()
        expect(self.page).to_have_url(self.origin + "/admin/#files")
        self.assertEqual(actions, [{"action": "rebuild-library"}])

    def test_upload_zim_from_content_and_file_management(self):
        uploaded = []

        def upload(route):
            uploaded.append(route.request.post_data_buffer)
            route.fulfill(status=201, json={"name": "local.zim"})

        self.page.route("**/api/content/upload?*", upload)
        self.page.route("**/api/apply", lambda route: route.fulfill(
            status=202 if route.request.method == "POST" else 200,
            json={"status": "running", "action": "rebuild-library"} if route.request.method == "POST" else self.jobs,
        ))
        for panel in ("content", "files"):
            self.page.goto(self.origin + f"/admin/#{panel}")
            if panel == "content":
                self.page.locator("#toggle-add-content-button").click()
                self.page.get_by_role("button", name="Upload Files").click()
            else:
                self.page.locator("#files-upload-button").click()
            section = self.page.locator(".panel-group.active [data-zim-upload]")
            expect(section.get_by_role("button", name="Choose ZIM Files")).to_be_enabled()
            if panel == "content":
                section.locator('input[type="file"]').set_input_files({
                    "name": "local.zim", "mimeType": "application/octet-stream", "buffer": b"example archive",
                })
            else:
                transfer = self.page.evaluate_handle("""() => {
                    const transfer = new DataTransfer();
                    transfer.items.add(new File(["example archive"], "local.zim", {type: "application/octet-stream"}));
                    return transfer;
                }""")
                section.locator(".zim-upload-drop").dispatch_event("drop", {"dataTransfer": transfer})
                transfer.dispose()
            review = self.page.locator("#download-review")
            expect(review).to_be_visible()
            expect(review).to_contain_text("local.zim")
            self.assertEqual(len(uploaded), 0 if panel == "content" else 1)
            review.get_by_role("button", name="Start Upload").click()
            status = section.get_by_role("status") if panel == "content" else self.page.locator("#files-upload-message")
            expect(status).to_contain_text("Kiwix library rebuild started")
        self.assertEqual(uploaded, [b"example archive", b"example archive"])

    def test_software_check_review_install_and_reconnect(self):
        state = {"installed": "v1.0.2", "job": {}, "automatic": False}
        actions = []
        def software(route):
            action = route.request.url.rsplit("/", 1)[-1]
            if route.request.method == "POST":
                body = route.request.post_data_json
                actions.append((action, body))
                if action == "check":
                    state.update(available=True, latest="v1.0.3", checked=1800000000, notes="New feature <script>text</script>")
                elif action == "schedule":
                    state.update(automatic=body["automatic"])
                elif action == "install":
                    state.update(job={"target": "v1.0.3", "status": "running", "percent": 42, "message": "Backing up…"})
            elif state["job"].get("status") == "running":
                state["job"]["status"] = "restarting"
                route.fulfill(status=502, body="Portal restarting")
                return
            elif state["job"].get("status") == "restarting":
                state.update(installed="v1.0.3", available=False,
                             job={"status": "succeeded", "updated": 1800000020, "message": "Installed."})
            route.fulfill(json=state)
        self.page.route(re.compile(r"/api/software-update(?:/[^/]+)?$"), software)
        self.page.goto(self.origin + "/admin/#system")
        panel = self.page.locator("#software-updates")
        expect(panel.locator("#software-installed")).to_have_text("v1.0.2")
        expect(panel.locator("#software-install")).to_be_disabled()
        panel.get_by_role("checkbox").check()
        expect(panel.get_by_role("checkbox")).to_be_checked()
        panel.get_by_role("button", name="Check for Updates").click()
        expect(panel.locator("#software-status")).to_have_text("Update available")
        panel.get_by_role("button", name="View Release Notes").click()
        expect(panel.locator("#software-notes")).to_contain_text("<script>text</script>")
        expect(panel.locator("#software-confirm")).to_be_hidden()
        panel.get_by_role("button", name="Close").click()
        panel.get_by_role("button", name="Install Update").click()
        panel.get_by_role("button", name="Cancel").click()
        self.assertEqual([a for a, _ in actions], ["schedule", "check"])
        panel.get_by_role("button", name="Install Update").click()
        panel.get_by_role("button", name="Install v1.0.3").click()
        expect(panel.get_by_role("progressbar")).to_have_attribute("value", "42")
        expect(panel.locator("#software-message")).to_contain_text("Reconnecting")
        expect(panel.locator("#software-installed")).to_have_text("v1.0.3", timeout=10000)
        expect(panel.locator("#software-status")).to_have_text("Up to date")
        self.assertEqual(actions[-1], ("install", {"version": "v1.0.3", "confirmed": True}))
        self.assertTrue(panel.evaluate("el => el.scrollWidth <= el.clientWidth"))

    def test_software_offline_and_busy(self):
        state = {"installed": "v1.0.2", "latest": "v1.0.3", "available": True, "busy": True}
        self.page.route(re.compile(r"/api/software-update(?:/[^/]+)?$"), lambda route: route.fulfill(json=state))
        self.page.goto(self.origin + "/admin/#system")
        expect(self.page.locator("#software-message")).to_contain_text("active jobs")
        expect(self.page.locator("#software-install")).to_be_disabled()
        state.update(busy=False, error="Cannot reach GitHub. Check the Pi’s internet connection.")
        self.page.locator("#software-check").click()
        expect(self.page.locator("#software-message")).to_contain_text("internet connection")
        expect(self.page.locator("#software-install")).to_be_disabled()

    def test_settings_opens_dashboard_and_phone_menu_navigates(self):
        self.page.goto(self.origin + "/admin/")
        expect(self.page.get_by_role("heading", name="Welcome to PrepperCache")).to_be_visible()
        expect(self.page.locator("#dashboard-library")).to_have_text("4")
        expect(self.page.locator("#dashboard-storage")).to_be_visible()
        expect(self.page.locator("#settings-dashboard").get_by_role("heading", name="Storage", exact=True)).to_have_count(0)
        self.assertEqual(self.page.locator('.settings-panels a[href^="#"]').evaluate_all("""links => links
          .map(link => ({href: link.getAttribute("href"), icon: link.dataset.icon || link.querySelector(".dashboard-icon-mark, .settings-link-icon")?.textContent}))
          .filter(item => item.icon !== settingsPanelIcon(item.href))"""), [])
        expect(self.page.get_by_label("Settings Layout")).to_have_count(0)
        navigation = self.page.get_by_role("navigation", name="Settings sections")
        expect(navigation).to_be_hidden()
        menu = self.page.get_by_role("button", name="Menu")
        menu.click()
        expect(navigation).to_be_visible()
        expect(menu).to_have_attribute("aria-expanded", "true")
        navigation.get_by_role("link", name="About").focus()
        self.page.keyboard.press("Escape")
        expect(navigation).to_be_hidden()
        expect(menu).to_be_focused()
        menu.click()
        navigation.get_by_role("link", name="About").click()
        expect(navigation).to_be_hidden()
        heading = self.page.get_by_role("heading", name="About PrepperCache")
        expect(heading).to_be_visible()
        expect(heading).to_be_focused()
        skip = self.page.get_by_role("link", name="Skip to settings content")
        skip.focus()
        self.page.keyboard.press("Enter")
        expect(heading).to_be_focused()
        self.assertTrue(self.page.url.endswith("#about"))

    def test_phase_six_responsive_settings(self):
        for width in (320, 390, 768, 1280):
            self.page.set_viewport_size({"width": width, "height": 844})
            for route, panel in (("dashboard", "dashboard"), ("system", "system"), ("wifi", "wifi"),
                                 ("content", "content"), ("content-add", "content"), ("maps", "maps"),
                                 ("maps-add", "maps"), ("files", "files"), ("storage", "storage"), ("about", "about")):
                with self.subTest(width=width, route=route):
                    self.page.goto(self.origin + "/admin/#" + route)
                    active = self.page.locator(f'[data-panel-group="{panel}"].active')
                    expect(active).to_be_visible()
                    self.assertTrue(active.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
                    self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"))
                    if width <= 768:
                        menu = self.page.get_by_role("button", name="Menu")
                        self.assertGreaterEqual(menu.bounding_box()["height"], 44)
                        menu.click()
                        nav = self.page.get_by_role("navigation", name="Settings sections")
                        self.assertTrue(nav.locator(".tab-button").evaluate_all("links => links.every(link => link.getBoundingClientRect().height >= 44)"))
                        self.page.keyboard.press("Escape")
                        expect(nav).to_be_hidden()

    def test_dashboard_readiness_alerts_and_recovery(self):
        health = {"disk": {"total_bytes": 100000000000, "used_bytes": 95000000000, "free_bytes": 5000000000},
                  "services": [{"id": service, "exists": True, "label": service, "active_state": "active"}
                               for service in ("portal", "kiwix", "nginx")]}
        health["services"][1]["active_state"] = "failed"
        content = {"installed_count": 0, "installed_items": [], "install_dir": "/media/library/zims",
                   "install_destinations": []}
        maps = {"available_files": [], "invalid_files": [], "active_valid": False}
        apply = {"status": "failed", "failed_download_names": ["guide.zim"]}
        map_job = {"status": "running"}
        self.page.route("**/api/system/health", lambda route: route.fulfill(json=health))
        self.page.route("**/api/content", lambda route: route.fulfill(json=content))
        self.page.route("**/api/maps", lambda route: route.fulfill(json=maps))
        self.page.route("**/api/apply", lambda route: route.fulfill(json=apply))
        self.page.route("**/api/maps/sync", lambda route: route.fulfill(json=map_job))
        self.page.goto(self.origin + "/admin/#dashboard")
        expect(self.page.locator("#dashboard-readiness-status")).to_have_text("Needs attention")
        expect(self.page.locator("#dashboard-readiness-status")).to_have_attribute("data-readiness", "attention")
        alerts = self.page.locator("#dashboard-alerts")
        expect(alerts).to_contain_text("Kiwix library is not running")
        expect(alerts).to_contain_text("critically low space")
        expect(alerts).to_contain_text("Library download destination unavailable")
        expect(alerts).to_contain_text("Content operation needs attention")
        expect(alerts).to_contain_text("Map operation in progress")
        expect(alerts.get_by_role("link", name="Add Content")).to_have_attribute("href", "#content-add")
        expect(alerts.get_by_role("link", name="Add Maps")).to_have_attribute("href", "#maps-add")
        expect(alerts.get_by_role("link", name="Open System")).to_have_attribute("href", "#system")
        expect(alerts.get_by_role("link", name="Add Content")).to_have_attribute("data-icon", "⌘")
        expect(alerts.get_by_role("link", name="Add Maps")).to_have_attribute("data-icon", "⌖")
        expect(alerts.get_by_role("link", name="Open System")).to_have_attribute("data-icon", "⚙")
        self.assertEqual(alerts.locator("li").first.get_attribute("data-tone"), "error")
        for width in (390, 1280):
            self.page.set_viewport_size({"width": width, "height": 844})
            self.assertTrue(self.page.locator("#settings-dashboard").evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
        health["disk"].update(used_bytes=75000000000, free_bytes=25000000000)
        health["services"][1]["active_state"] = "active"
        content.update(installed_count=4, install_dir="/library/zims", install_destinations=[
            {"path": "/library/zims", "location": "internal", "mounted": True}])
        maps.update(available_files=["oregon.pmtiles"], active_valid=True)
        apply.update(status="succeeded", failed_download_names=[])
        map_job["status"] = "succeeded"
        self.page.locator("#dashboard-refresh-button").click()
        expect(self.page.locator("#dashboard-readiness-status")).to_have_text("Ready for offline use")
        expect(self.page.locator("#dashboard-readiness-status")).to_have_attribute("data-readiness", "ready")
        expect(alerts.locator("li")).to_have_count(0)
        self.assertEqual(self.posts, [])
        self.page.route("**/api/system/health", lambda route: route.fulfill(status=503, json={"error": "Unknown"}))
        self.page.locator("#dashboard-refresh-button").click()
        expect(self.page.locator("#dashboard-readiness-status")).to_have_text("Checks incomplete")
        expect(self.page.locator("#dashboard-readiness-status")).to_have_attribute("data-readiness", "incomplete")
        expect(alerts).to_contain_text("Some checks are unavailable")

    def test_content_and_maps_workspace_navigation(self):
        self.page.goto(self.origin + "/admin/#content")
        add = self.page.locator("#toggle-add-content-button")
        add.click()
        expect(self.page).to_have_url(self.origin + "/admin/#content-add")
        expect(self.page.locator("#add-more-content-card")).to_be_visible()
        expect(self.page.locator('[data-panel="content"]')).to_have_attribute("aria-current", "page")
        self.page.locator('[data-add-source="upload"]').click()
        self.page.go_back()
        expect(self.page.locator("#installed-zim-files")).to_be_visible()
        self.page.go_forward()
        expect(self.page.locator("#add-upload")).to_be_visible()
        self.page.reload()
        expect(self.page.locator("#add-more-content-card")).to_be_visible()
        add.click()
        expect(self.page).to_have_url(self.origin + "/admin/#content")

        self.page.goto(self.origin + "/admin/#maps")
        self.page.locator("#toggle-add-maps-button").click()
        expect(self.page).to_have_url(self.origin + "/admin/#maps-add")
        expect(self.page.locator("#add-maps-card")).to_be_visible()
        self.page.go_back()
        expect(self.page.locator("#add-maps-card")).to_be_hidden()
        self.page.go_forward()
        expect(self.page.locator("#add-maps-card")).to_be_visible()
        self.page.goto(self.origin + "/admin/#maps-add")
        self.page.locator("#back-button").click()
        expect(self.page).to_have_url(self.origin + "/admin/#maps")

    def test_hotspot_operating_state_and_http_errors(self):
        ap = {"enabled": True, "running": False, "ssid": "Cabin Wi-Fi",
              "services": {"hostapd": "failed"}}
        self.page.route("**/api/system/access-point", lambda route: route.fulfill(json=ap))
        self.page.route("**/api/system/health", lambda route: route.fulfill(status=503, json={"error": "Unavailable"}))
        self.page.goto(self.origin + "/admin/#wifi")
        expect(self.page.locator("#ap-status")).to_have_text("Failed")
        expect(self.page.locator("#toggle-ap-button")).to_have_text("Retry Hotspot")
        expect(self.page.locator("#disable-ap-button")).to_be_visible()
        ap.update(running=True, services={"hostapd": "active"})
        self.page.evaluate("loadSystemPanelData()")
        expect(self.page.locator("#ap-status")).to_have_text("Running")
        expect(self.page.locator("#toggle-ap-button")).to_have_text("Disable Hotspot")
        expect(self.page.locator("#disable-ap-button")).to_be_hidden()
        self.page.route("**/api/system/access-point", lambda route: route.fulfill(status=503, json={"error": "Unavailable"}))
        self.page.evaluate("loadSystemPanelData()")
        expect(self.page.locator("#ap-status")).to_have_text("Hotspot status unavailable")
        expect(self.page.locator("#toggle-ap-button")).to_be_disabled()
        self.assertEqual(self.posts, [])

    def test_clock_sync_and_ntp_toggle(self):
        clock = {"supported": True, "epoch_seconds": 1800000000, "timezone": "UTC", "rtc_detected": False,
                 "ntp_available": True, "ntp_enabled": True, "ntp_synchronized": False}
        actions = []
        def status(route):
            if route.request.method == "POST":
                body = route.request.post_data_json
                actions.append(body)
                if body["action"] == "set-ntp":
                    clock["ntp_enabled"] = body["enabled"]
                else:
                    clock["epoch_seconds"] = body["epoch_seconds"]
            route.fulfill(json=clock)
        self.page.route("**/api/system/clock", status)
        self.page.goto(self.origin + "/admin/#system")
        expect(self.page.locator("#clock-status")).to_have_text("NTP enabled · not synchronized")
        expect(self.page.locator("#clock-ntp")).to_be_checked()
        expect(self.page.locator("#clock-rtc")).to_have_text("Not detected")
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#clock-sync-client").click()
        expect(self.page.locator("#clock-action-status")).to_have_text("Clock settings updated.")
        self.assertEqual(actions[0]["action"], "set-time")
        self.assertIs(type(actions[0]["epoch_seconds"]), int)
        self.assertTrue(actions[0]["confirmed"])
        expect(self.page.locator("#clock-ntp")).to_be_checked()
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#clock-ntp").uncheck()
        expect(self.page.locator("#clock-status")).to_have_text("NTP disabled")
        self.assertEqual(actions[-1], {"action": "set-ntp", "enabled": False, "confirmed": True})

    def test_storage_warning_boundaries(self):
        self.page.goto(self.origin + "/admin/#dashboard")
        result = self.page.evaluate("[0, .05, .0501, .06, .15, .1501, .20, null].map(storageFreeSeverity)")
        self.assertEqual(result, ["critical", "critical", "warning", "warning", "warning", "", "", ""])

    def test_system_sections_and_service_confirmation(self):
        health = {"temperature_c": 49.5, "cpu": {"load_percent": 23},
                  "memory": {"used_percent": 42, "total_bytes": 2000000000, "available_bytes": 1160000000},
                  "uptime": "2h", "services": [
                      {"id": "portal", "label": "Portal", "exists": True, "active_state": "active", "enabled_state": "enabled"},
                      {"id": "kiwix", "label": "Kiwix", "exists": True, "active_state": "failed", "enabled_state": "enabled"}]}
        self.page.route("**/api/system/health", lambda route: route.fulfill(json=health))
        self.page.goto(self.origin + "/admin/#system")
        expect(self.page.locator("#system-health-status")).to_have_text("Device responding")
        expect(self.page.locator("#system-temp-status")).to_contain_text("49.5")
        expect(self.page.locator("#system-services-status")).to_have_text("1 failed · 1 active")
        expect(self.page.get_by_role("heading", name="Maintenance & Power")).to_be_visible()
        self.page.once("dialog", lambda dialog: dialog.dismiss())
        self.page.locator('[data-service-id="kiwix"]').click()
        self.assertEqual(self.posts, [])
        for width in (390, 1280):
            self.page.set_viewport_size({"width": width, "height": 844})
            self.assertTrue(self.page.locator('[data-panel-group="system"]').evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
        self.page.route("**/api/system/health", lambda route: route.fulfill(status=503, json={"error": "Unavailable"}))
        self.page.evaluate("loadSystemPanelData()")
        expect(self.page.locator("#system-health-status")).to_have_text("Device status unavailable")
        expect(self.page.locator("#system-services-status")).to_have_text("Status unavailable")

    def test_wifi_unsaved_settings_and_client_refresh(self):
        ap = {"enabled": False, "running": False, "ssid": "Cabin Wi-Fi",
              "address": "10.7.0.1", "passphrase": "test passphrase", "services": {}}
        actions = []
        def hotspot(route):
            if route.request.method == "POST":
                body = route.request.post_data_json
                actions.append(body)
                if body["action"] == "start":
                    ap.update(enabled=True, running=True)
            route.fulfill(json=ap)
        self.page.route("**/api/system/access-point", hotspot)
        clients = {"running": True, "clients": [
            {"hostname": "Tablet <test>", "connected": True, "ip": "10.7.0.50", "mac": "00:11:22:33:44:55"},
            {"hostname": "Old phone", "connected": False}]}
        self.page.route("**/api/system/access-point/clients", lambda route: route.fulfill(json=clients))
        self.page.goto(self.origin + "/admin/#wifi")
        expect(self.page.locator("#ap-status")).to_have_text("Disabled")
        self.page.locator("#ap-ssid").fill("Unsaved network")
        expect(self.page.locator("#ap-edit-status")).to_have_text("Unsaved changes")
        self.page.evaluate("loadSystemPanelData()")
        expect(self.page.locator("#ap-ssid")).to_have_value("Unsaved network")
        self.page.once("dialog", lambda dialog: dialog.accept())
        self.page.locator("#toggle-ap-button").click()
        expect(self.page.locator("#ap-status")).to_have_text("Running")
        self.assertEqual(actions, [{"action": "start"}])
        expect(self.page.locator("#ap-ssid")).to_have_value("Unsaved network")
        self.page.locator("#reset-ap-button").click()
        expect(self.page.locator("#ap-ssid")).to_have_value("Cabin Wi-Fi")
        expect(self.page.locator("#ap-edit-status")).to_have_text("Saved configuration")
        # The success notice intentionally remains visible for 6.5 seconds.
        # Wait for it to clear before interacting with controls behind it.
        expect(self.page.locator("#preppercache-job-status aside")).to_be_hidden(timeout=10000)
        self.page.locator("#toggle-ap-clients-button").click()
        expect(self.page.locator("#ap-clients-status")).to_have_text("1 connected · 1 lease only")
        expect(self.page.get_by_role("heading", name="Tablet <test>")).to_be_visible()
        clients["clients"] = []
        self.page.locator("#refresh-ap-clients-button").click()
        expect(self.page.locator("#ap-clients-status")).to_have_text("0 connected · 0 lease only")
        expect(self.page.locator("#ap-clients-panel")).to_have_text("No connected devices or DHCP leases found.")
        for width in (390, 1280):
            self.page.set_viewport_size({"width": width, "height": 844})
            self.assertTrue(self.page.locator('[data-panel-group="wifi"]').evaluate("el => el.scrollWidth <= el.clientWidth + 1"))

    def test_map_theme_feedback_and_completed_job(self):
        maps = {"flavor": "light", "active_valid": True, "available_files": [], "inventory": []}
        self.page.route("**/api/maps", lambda route: route.fulfill(json=maps))
        self.page.route("**/api/maps/settings", lambda route: route.fulfill(json={**maps, "flavor": "dark"}))
        now = datetime.now(timezone.utc)
        job = {"status": "succeeded", "operation": "regions", "completed_files": ["oregon.pmtiles"],
               "started_at": (now - timedelta(minutes=5)).isoformat(), "finished_at": (now - timedelta(minutes=4)).isoformat()}
        unavailable = False
        def sync(route):
            route.fulfill(status=503 if unavailable else 200, json=job)
        self.page.route("**/api/maps/sync", sync)
        self.page.goto(self.origin + "/admin/#maps")
        expect(self.page.locator("#maps-progress-label")).to_have_text("Complete")
        expect(self.page.locator("#maps-progress-value")).to_have_text("100%")
        self.page.wait_for_function("mapInventoryReady && mapJobKnown")
        metrics = self.page.locator("#maps-metrics").bounding_box()
        card = self.page.locator("#map-job-card").bounding_box()
        self.assertLessEqual(metrics["y"] + metrics["height"], card["y"])
        self.page.locator("#map-flavor").select_option("dark")
        self.page.locator("#save-map-button").click()
        expect(self.page.locator("#map-theme-status")).to_have_text("Map settings saved.")
        expect(self.page.locator("#maps-local-list")).to_be_visible()
        self.page.locator("#dismiss-map-job").click()
        expect(self.page.locator("#map-job-card")).to_be_hidden()
        self.page.wait_for_function("!mapJobPollPending")
        self.page.evaluate("loadMapSyncState()")
        expect(self.page.locator("#map-job-card")).to_be_hidden()
        self.page.goto(self.origin + "/admin/#files")
        self.page.goto(self.origin + "/admin/#maps")
        self.page.wait_for_function("mapJobKnown")
        expect(self.page.locator("#map-job-card")).to_be_hidden()
        self.page.reload()
        self.page.wait_for_function("mapJobKnown")
        expect(self.page.locator("#map-job-card")).to_be_hidden()
        unavailable = True
        self.page.wait_for_function("!mapJobPollPending")
        self.page.evaluate("loadMapSyncState()")
        expect(self.page.locator("#map-job-connection-note")).to_contain_text("Waiting to reconnect")
        expect(self.page.locator("#map-job-card")).to_be_hidden()
        unavailable = False
        job.update(started_at=(now - timedelta(days=2, minutes=1)).isoformat(),
                   finished_at=(now - timedelta(days=2)).isoformat())
        self.page.wait_for_function("!mapJobPollPending")
        self.page.evaluate("loadMapSyncState()")
        self.page.wait_for_function("mapJobKnown")
        expect(self.page.locator("#map-job-card")).to_be_hidden()
        job.update(started_at=(now - timedelta(minutes=2)).isoformat(), finished_at=now.isoformat())
        self.page.wait_for_function("!mapJobPollPending")
        self.page.evaluate("loadMapSyncState()")
        expect(self.page.locator("#map-job-card")).to_be_visible()
        job.update(status="failed", error="Download failed.")
        self.page.wait_for_function("!mapJobPollPending")
        self.page.evaluate("loadMapSyncState()")
        expect(self.page.locator("#map-job-card")).to_be_visible()
        expect(self.page.locator("#maps-summary-status")).to_have_text("Download failed.")
        expect(self.page.locator("#dismiss-map-job")).to_be_hidden()

    def test_maps_inventory_filters_and_add_workspace(self):
        maps = {
            "flavor": "light", "active_file": "state-wa.pmtiles", "active_valid": True,
            "inventory": [
                {"name": "state-wa.pmtiles", "size_bytes": 1024**3, "valid": True, "external": False},
                {"name": "country-ca.pmtiles", "size_bytes": 2*1024**3, "valid": True, "external": True},
                {"name": "broken.pmtiles", "size_bytes": 512, "valid": False, "external": True, "error": "Invalid header"},
            ],
            "state_regions": {"state-wa.pmtiles": {"title": "Washington"}},
            "install_dir": "/maps",
            "install_destinations": [{"path": "/maps", "label": "Internal Storage", "free_bytes": 4*1024**3, "size_bytes": 16*1024**3}]
        }
        self.page.route("**/api/maps", lambda route: route.fulfill(json=maps))
        self.page.route("**/api/maps/regions", lambda route: route.fulfill(json={"regions": []}))
        self.page.route("**/api/maps/countries", lambda route: route.fulfill(json={"countries": [], "bundles": []}))
        self.page.goto(self.origin + "/admin/#maps")
        expect(self.page.locator("#maps-local-list")).to_contain_text("Washington")
        expect(self.page.locator("#map-job-card")).to_be_hidden()
        expect(self.page.locator("#maps-default")).to_have_value("state-wa.pmtiles")
        self.page.locator("#maps-local-search").fill("washington")
        self.page.locator("#select-all-local-maps-button").click()
        self.page.locator("#maps-local-search").fill("")
        self.page.locator("#maps-local-drive").select_option("external")
        expect(self.page.locator("#maps-local-list")).not_to_contain_text("Washington")
        expect(self.page.locator("#maps-local-total")).to_contain_text("1 selected")
        self.page.locator("#maps-local-status").select_option("invalid")
        expect(self.page.locator("#maps-local-list")).to_contain_text("Invalid header")
        self.page.locator("#select-all-local-maps-button").click()
        expect(self.page.locator("#maps-local-total")).to_contain_text("2 selected")
        self.page.locator("#clear-local-maps-button").click()
        expect(self.page.locator("#maps-local-selection")).to_be_hidden()
        self.page.locator("#toggle-add-maps-button").click()
        expect(self.page.locator("#maps-home")).to_be_hidden()
        expect(self.page.locator("#maps-add-target #maps-install-target")).to_be_visible()
        self.page.locator('[data-map-source="countries"]').click()
        expect(self.page.locator("#maps-source-countries")).to_be_visible()
        expect(self.page.locator("#maps-source-regions")).to_be_hidden()
        self.page.go_back()
        expect(self.page.locator("#maps-home-target #maps-install-target")).to_be_visible()
        self.page.go_forward()
        expect(self.page.locator("#maps-source-countries")).to_be_visible()
        for width in (390, 1280):
            self.page.set_viewport_size({"width": width, "height": 844})
            self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        self.assertEqual(self.posts, [])

    def test_map_download_reviews_and_custom_bounds(self):
        maps = {"active_valid": False, "inventory": [], "install_dir": "/maps",
                "install_destinations": [{"path": "/maps", "label": "Internal Storage", "free_bytes": 1024**3, "size_bytes": 16*1024**3}]}
        self.page.route("**/api/maps", lambda route: route.fulfill(json=maps))
        self.page.route("**/api/maps/regions", lambda route: route.fulfill(json={"regions": [
            {"id": "pnw", "name": "Pacific Northwest", "states": [
                {"name": "Washington", "filename": "state-wa.pmtiles", "installed": False, "estimated_bytes": 2*1024**3}
            ]}
        ]}))
        self.page.route("**/api/maps/countries", lambda route: route.fulfill(json={
            "countries": [{"id": "CA", "name": "Canada", "installed": False, "missing_bytes": 512*1024**2}], "bundles": []
        }))
        self.page.goto(self.origin + "/admin/#maps-add")
        region = self.page.locator("#maps-catalog-list input[type=checkbox]")
        expect(region).to_be_enabled()
        region.check()
        self.page.locator("#sync-maps-button").click()
        expect(self.page.locator("#download-review-space")).to_contain_text("exceeds available space")
        expect(self.page.locator("#download-review-confirm")).to_be_disabled()
        self.page.locator("#download-review").get_by_role("button", name="Back").click()
        self.page.locator('[data-map-source="countries"]').click()
        self.page.locator("#country-map-filter").fill("CA")
        self.page.locator("#country-map-list input[type=checkbox]").check()
        self.page.locator("#install-country-maps").click()
        expect(self.page.locator("#download-review-space")).to_contain_text("Internal Storage")
        expect(self.page.locator("#download-review-confirm")).to_be_enabled()
        self.page.locator("#download-review").get_by_role("button", name="Back").click()
        self.page.locator('[data-map-source="custom"]').click()
        for field, value in {"name": "my-area", "west": "-122", "east": "-123", "south": "45", "north": "46"}.items():
            self.page.locator(f"#custom-map-{field}").fill(value)
        self.page.locator("#review-custom-map").click()
        expect(self.page.locator("#custom-map-note")).to_contain_text("west less than east")
        self.page.locator("#custom-map-east").fill("-121")
        self.page.locator("#review-custom-map").click()
        expect(self.page.locator("#download-review")).to_be_visible()
        expect(self.page.locator("#download-review-space")).to_contain_text("Size unavailable")
        expect(self.page.locator("#download-review-confirm")).to_have_text("Start Build")
        self.page.locator("#download-review").get_by_role("button", name="Back").click()
        self.assertEqual(self.posts, [])
        requests = []
        running = {"status": "running", "operation": "build", "current_file": "custom-my-area.pmtiles",
                   "current_index": 1, "total_files": 1, "progress_percent": 0}

        def build(route):
            requests.append(route.request.post_data_json)
            route.fulfill(json=running)

        self.page.route("**/api/maps/build", build)
        self.page.route("**/api/maps/sync", lambda route: route.fulfill(json=running if requests else {"status": "idle"}))
        self.page.locator("#review-custom-map").click()
        self.page.locator("#download-review-confirm").click()
        expect(self.page.locator("#map-job-card")).to_be_visible()
        expect(self.page.locator("#maps-progress-label")).to_have_text("Building custom map")
        expect(self.page.locator("#cancel-map-build")).to_be_visible()
        expect(self.page.locator("#maps-install-target")).to_be_disabled()
        self.assertEqual(requests, [{"name": "my-area", "bounds": [-122, 45, -121, 46], "max_zoom": 13}])

    def test_mobile_connections_and_offline_help(self):
        self.page.goto(self.origin)
        expect(self.page.locator("[data-connections]")).to_have_count(0)
        self.page.goto(self.origin + "/admin/")
        self.page.locator(".mobile-connect h2").wait_for()
        panel = self.page.locator("[data-connections]")
        expect(panel.locator("figcaption")).to_have_text("http://192.168.4.28/")
        qr = panel.locator("img")
        expect(qr).to_be_visible()
        expect(qr).to_have_attribute("src", re.compile("^data:image/svg"))
        first = qr.get_attribute("src")
        panel.get_by_role("radio", name=re.compile("Hotspot")).check()
        expect(panel.locator("figcaption")).to_have_text("http://10.7.0.1/")
        self.assertNotEqual(first, qr.get_attribute("src"))
        expect(panel.locator(".connect-help")).to_contain_text("Cabin Wi-Fi")
        panel.get_by_role("radio", name=re.compile("Hostname")).check()
        expect(panel.locator("figcaption")).to_have_text("http://cabin.local/")
        self.assertTrue(panel.evaluate("el => el.scrollWidth <= el.clientWidth"))
        panel.get_by_role("link").click()
        expect(self.page.get_by_role("heading", name="Still can’t connect?")).to_be_visible()
        self.page.goto(self.origin + "/admin/")
        expect(panel.locator("figcaption")).to_have_text("http://192.168.4.28/")
        self.assertTrue(panel.evaluate("el => el.scrollWidth <= el.clientWidth"))

    def test_disabled_hotspot_has_no_qr_option(self):
        self.page.route("**/api/connections", lambda route: route.fulfill(json={
            "hostname": "cache.local", "lan": [],
            "hotspot": {"enabled": False, "address": None, "configured": "10.10.10.10"},
        }))
        self.page.goto(self.origin + "/admin/")
        panel = self.page.locator("[data-connections]")
        expect(panel.locator("figcaption")).to_have_text("http://cache.local/")
        expect(panel.get_by_role("radio")).to_have_count(1)
        expect(panel).to_contain_text("Off (configured address 10.10.10.10)")

    def test_first_run_download_progress(self):
        self.completed_setup = False
        self.jobs = {
            "status": "running", "action": "full", "downloads_active": True,
            "download_current": 43, "download_total": 44, "download_units": 43.5,
            "active_downloads": [{"filename": "wiki.zim", "downloaded_bytes": 1048576,
                                  "total_bytes": 2097152, "bytes_per_second": 1024, "token": "a" * 32}],
        }
        self.page.goto(self.origin)
        panel = self.page.locator("#apply-zim-progress")
        expect(panel).to_be_visible()
        expect(panel).to_contain_text("1.0 KB/s")
        expect(panel).to_contain_text("about 18m left")
        expect(panel.get_by_role("button", name="Skip wiki.zim")).to_be_visible()
        self.assertTrue(panel.locator(".zim-download-row").evaluate("row => row.firstElementChild.matches('button')"))
        expect(panel.get_by_role("progressbar")).to_have_attribute("value", "43.5")
        expect(self.page.locator("#setup-review-title")).to_have_text("Installing PrepperCache")
        expect(self.page.locator("#setup-review-choices")).to_be_hidden()
        expect(self.page.locator("#apply-log-details")).to_be_visible()
        expect(self.page.locator("#apply-log-text")).to_be_hidden()
        self.page.locator("#apply-log-details summary").click()
        expect(self.page.locator("#apply-log-details .pc-log-body")).to_be_visible()
        expect(self.page.locator("#apply-log-text")).to_be_hidden()
        self.page.locator("#apply-log-details").get_by_role("button", name="Technical Log").click()
        expect(self.page.locator("#apply-log-text")).to_be_visible()
        expect(panel.locator(".zim-download-name")).to_have_text("wiki.zim")
        self.assertTrue(panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1"))
        self.assertGreater(self.page.locator(".wizard-shell").evaluate("el => parseFloat(getComputedStyle(el).borderTopLeftRadius)"), 0)

    def test_activity_logs_show_status_and_preserve_technical_output(self):
        self.jobs = {
            "status": "succeeded", "action": "full", "progress_percent": 100,
            "download_failed": 1, "failed_download_names": ["broken.zim"],
            "log_tail": ["== Downloading selected Kiwix content ==", "Downloading guide.zim",
                         "Ready: guide.zim", "Failed: broken.zim (network error)",
                         "unrecognized debug output", "== Rebuilding Kiwix library ==",
                         "Kiwix library rebuilt at /tmp/library.xml"],
        }
        self.page.goto(self.origin + "/admin/#content-log")
        log = self.page.locator("#apply-log-panel")
        expect(log).to_be_visible()
        expect(log.locator(".pc-log-status")).to_contain_text("Needs attention")
        expect(log.locator(".pc-log-event-title")).to_contain_text(["guide.zim", "broken.zim", "Library index rebuilt"])
        expect(log.locator(".pc-log-body .pc-log-note")).to_contain_text("additional technical line")
        expect(log.locator("#apply-log")).to_be_hidden()
        log.get_by_role("button", name="Technical Log").click()
        expect(log.locator("#apply-log")).to_have_text("\n".join(self.jobs["log_tail"]))
        expect(log.get_by_role("button", name="Copy Log")).to_be_enabled()
        log.get_by_role("button", name="Activity", exact=True).click()
        expect(log.locator("#apply-log")).to_be_hidden()
        expect(log.locator(".pc-log-body")).to_be_visible()

    def test_maps_activity_log_switches_views(self):
        state = {"status": "failed", "operation": "regions", "total_files": 2,
                 "completed_files": ["state-oregon.pmtiles"],
                 "failed_files": [{"file": "state-washington.pmtiles", "name": "Washington",
                                   "error": "Source unavailable."}],
                 "error": "One map failed.",
                 "log_tail": ["Extracting state-oregon.pmtiles at zoom 0–12 within the state boundary",
                              "Washington: Source unavailable."]}
        self.page.route("**/api/maps/sync", lambda route: route.fulfill(json=state))
        self.page.goto(self.origin + "/admin/#maps")
        self.page.locator("#maps-maintenance summary").click()
        self.page.locator("#toggle-maps-log-button").click()
        log = self.page.locator("#maps-log-panel")
        expect(log.locator(".pc-log-status")).to_contain_text("Failed")
        expect(log.locator(".pc-log-event-title")).to_contain_text(["state-oregon.pmtiles", "Washington"])
        log.get_by_role("button", name="Technical Log").click()
        expect(log.locator("#maps-sync-log")).to_have_text("\n".join(state["log_tail"]))
        expect(log.get_by_role("button", name="Technical Log")).to_have_attribute("aria-pressed", "true")

    def test_floating_status_separates_multiple_downloads(self):
        self.jobs = {
            "status": "running", "action": "full", "progress_percent": 62,
            "step": "Starting apply workflow", "downloads_active": True,
            "download_current": 2, "download_total": 8,
            "active_downloads": [
                {"filename": "a_very_long_reference_book_name_that_must_wrap_en_2026-04.zim",
                 "downloaded_bytes": 1048576, "total_bytes": 3145728, "bytes_per_second": 1048576},
                {"filename": "second_guide.zim", "downloaded_bytes": 1024, "total_bytes": 2048, "bytes_per_second": 1024},
            ]
        }
        self.page.goto(self.origin)
        popup = self.page.locator("#preppercache-job-status aside")
        expect(popup.locator(".job-stage")).to_have_text("Starting installation of selected content…")
        expect(popup.locator(".job-percent")).to_have_text("62%")
        expect(popup.locator(".download-files li")).to_have_count(2)
        expect(popup.locator(".download-files .zim-download-name").nth(1)).to_have_text("second_guide.zim")
        expect(popup.locator(".download-files .zim-download-metrics").first).to_contain_text("1.0 MB of 3.0 MB")
        for width in (320, 390, 1280):
            self.page.set_viewport_size({"width": width, "height": 844})
            self.assertTrue(popup.locator("#status-items").evaluate("el => el.scrollWidth <= el.clientWidth + 1"))

    def test_download_progress_survives_navigation_and_clears(self):
        self.jobs = {
            "status": "running", "action": "full", "progress_percent": 62,
            "step": "Downloading selected Kiwix content", "downloads_active": True,
            "download_current": 2, "download_total": 8,
            "active_downloads": [{"filename": "wiki.zim", "downloaded_bytes": 1048576,
                                  "total_bytes": 3145728, "bytes_per_second": 1048576, "token": "a" * 32}],
        }
        self.page.goto(self.origin + "/admin/#content")
        expect(self.page.locator("#content-library-details")).to_be_hidden()
        expect(self.page.locator("#content-progress-shell")).to_be_visible()
        popup = self.page.locator("#preppercache-job-status aside")
        expect(popup).to_contain_text("62%")
        toggle = popup.locator("#status-toggle")
        toggle.click()
        expect(toggle).to_have_attribute("aria-expanded", "false")
        expect(popup.locator("#status-items")).to_be_hidden()
        expect(popup.locator("#status-summary")).to_have_text("PrepperCache installation")
        expect(popup.locator("#status-compact")).to_have_text("62% complete")
        popup.get_by_role("button", name="Expand status").click()
        expect(toggle).to_have_attribute("aria-expanded", "true")
        expect(popup.locator("#status-items")).to_be_visible()
        for panel in (popup, self.page.locator("#current-file-status")):
            expect(panel).to_contain_text("1.0 MB of 3.0 MB")
            expect(panel).to_contain_text("1.0 MB/s")
            expect(panel).to_contain_text("about 2s left")
        self.assertTrue(self.page.locator("#current-file-status .zim-download-row").evaluate("row => row.firstElementChild.matches('button')"))
        self.page.on("dialog", lambda dialog: dialog.accept())
        self.page.route("**/api/content/skip-download", lambda route: route.fulfill(status=202, json={}))
        with self.page.expect_request("**/api/content/skip-download") as skip:
            self.page.get_by_role("button", name="Skip wiki.zim").click()
        self.assertEqual(skip.value.post_data_json, {"token": "a" * 32})
        self.page.goto(self.origin)
        expect(popup).to_contain_text("62%")
        self.jobs = {"status": "succeeded", "action": "full"}
        expect(popup).to_be_hidden()
        self.page.goto(self.origin + "/admin/#content")
        expect(self.page.locator("#content-storage-summary")).to_contain_text("4 ZIMs")

    def mock_map_assets(self, files):
        self.page.route("**/maps/state.json", lambda route: route.fulfill(json={
            "available_files": files,
            "state_regions": {"state-oregon.pmtiles": {"id": "pacific", "name": "Pacific", "title": "Oregon"}},
        }))
        self.page.route("**/maps/config.json", lambda route: route.fulfill(json={}))
        assets = {
            "maplibre-gl.js": """
                const maplibregl = {
                    addProtocol() {}, NavigationControl: class {},
                    Map: class {
                        constructor(options) {
                            const canvas = document.querySelector("#map");
                            const sources = Object.values(options.style.sources);
                            canvas.dataset.testSources = sources.length;
                            canvas.dataset.testCameraZoom = options.maxZoom;
                            canvas.dataset.testTileZoom = sources[0].maxzoom;
                        }
                        addControl() {} remove() {} on() {}
                        getCenter() { return {lat: 0, wrap: () => ({lng: 0})}; }
                        getZoom() { return 4; }
                    }
                };
            """,
            "pmtiles.js": """
                const pmtiles = { TileType: {Mvt: 1}, Protocol: class { add() {} }, PMTiles: class {
                    async getHeader() {
                        if (!window.testMapsInstalled) throw new Error("Archive unavailable");
                        return {tileType: 1, maxZoom: 14};
                    }
                } };
            """,
            "basemaps.js": "const basemaps = { layers() { return []; }, namedFlavor() {} };",
        }
        self.page.add_init_script(f"window.testMapsInstalled = {str(bool(files)).lower()}")
        self.page.route(re.compile(r"/maps/vendor/.*\.js$"), lambda route: route.fulfill(
            content_type="text/javascript", body=assets[route.request.url.rsplit("/", 1)[-1]]
        ))

    def test_viewer_switches_maps_and_remembers_the_choice(self):
        self.mock_map_assets(["basemap.pmtiles", "state-oregon.pmtiles"])
        self.page.goto(self.origin + "/maps/")
        picker = self.page.get_by_label("Choose a map")
        expect(self.page.locator("#map")).to_have_attribute("data-test-sources", "2")
        expect(self.page.locator("#map")).to_have_attribute("data-test-camera-zoom", "20")
        expect(self.page.locator("#map")).to_have_attribute("data-test-tile-zoom", "14")
        expect(picker.locator("optgroup")).to_have_count(2)
        picker.select_option("map:state-oregon.pmtiles")
        expect(self.page.locator("#map")).to_have_attribute("data-test-sources", "1")
        self.page.reload()
        expect(picker).to_have_value("map:state-oregon.pmtiles")
        expect(self.page.locator("#map")).to_have_attribute("data-test-sources", "1")
        expect(self.page.locator(".coordinates")).not_to_have_attribute("open", "")
        self.page.get_by_text("Go to coordinates", exact=True).click()
        expect(self.page.get_by_label("Latitude")).to_be_visible()

    def test_viewer_without_maps_offers_settings(self):
        self.mock_map_assets([])
        self.page.goto(self.origin + "/maps/")
        expect(self.page.locator("#map-select")).to_be_disabled()
        expect(self.page.get_by_text("No offline maps are installed.", exact=False)).to_be_visible()
        expect(self.page.locator("#preppercache-job-status").get_by_role("link", name="Map Settings")).to_have_attribute("href", "/admin/#maps")
        expect(self.page.locator("#preppercache-job-status").get_by_role("link", name="Map Settings").locator(".settings-link-icon")).to_have_text("⌖")


if __name__ == "__main__":
    unittest.main(verbosity=2)
