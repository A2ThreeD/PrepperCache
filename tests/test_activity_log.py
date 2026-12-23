"""Exercise the activity formatter without launching a browser."""
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ActivityLogTests(unittest.TestCase):
    def test_content_activity_preserves_meaning_of_recent_events(self):
        self.run_node(r"""
const result = format({
  status: "running", step: "Downloading selected Kiwix content",
  download_current: 2, download_total: 5, downloads_active: true, progress_percent: 45,
  active_downloads: [{filename: "live.zim", downloaded_bytes: 1024, total_bytes: 2048, bytes_per_second: 1024}],
  log_tail: ["== Installing optional components ==", "unrecognized technical output",
    "== Downloading selected Kiwix content ==", "Downloading ready.zim", "Ready: ready.zim",
    "Failed: fail.zim (network error)", "Downloading live.zim"]
});
assert.equal(result.tone, "running");
assert.equal(result.label, "Downloading");
assert.equal(result.downloading, true);
assert.equal(result.progress, 45);
assert.equal(result.technical, 1);
assert.equal(result.groups[0].tone, "complete");
const current = result.groups[1];
assert.equal(current.title, "Downloading selected content");
assert.equal(current.downloading, true);
assert.equal(current.events[2].downloading, true);
assert.equal(current.detail, "2 of 5 files processed");
assert.deepEqual(current.events.map(x => [x.title, x.tone]),
  [["ready.zim", "complete"], ["fail.zim", "failed"], ["live.zim", "running"]]);
assert.match(current.events[2].detail, /1.0 KB of 2.0 KB/);
""")

    def test_partial_tail_and_warning_outcomes(self):
        self.run_node(r"""
const partial = format({status:"running", step:"Downloading selected Kiwix content",
  downloads_active:true, log_tail:["Downloading live.zim"],
  active_downloads:[{filename:"live.zim"}]});
assert.equal(partial.groups.length, 1);
assert.equal(partial.groups[0].events.length, 1);
assert.equal(partial.groups[0].events[0].tone, "running");
const done = format({status:"succeeded", failed_download_names:["failed.zim"],
  skipped_download_names:["skipped.zim"], log_tail:["unknown raw line"]});
assert.equal(done.tone,"warning");
assert.equal(done.groups.at(-1).title,"Files that need attention");
assert.deepEqual(done.groups.at(-1).events.map(x=>x.tone),["failed","warning"]);
const idle = format({status:"idle"});
assert.equal(idle.groups[0].tone,"waiting");
const failed = format({status:"failed", step:"Reloading Nginx", error:"Service unavailable",log_tail:[]});
assert.equal(failed.groups[0].tone,"failed");
assert.equal(failed.groups[0].events[0].detail,"Service unavailable");
""")

    def test_map_activity_uses_confirmed_results_and_current_progress(self):
        self.run_node(r"""
const result = format({status:"running", current_index:3,total_files:4,current_percent:50,
  current_file:"active.pmtiles",current_label:"Oregon",
  completed_files:["done.pmtiles"],
  failed_files:[{file:"bad.pmtiles",name:"Bad map",error:"Network error"}],
  log_tail:["Extracting done.pmtiles at zoom 0–12 within the state boundary",
    "Extracting bad.pmtiles at zoom 0–12 within the state boundary","unrecognized raw line"]},"maps");
assert.equal(result.progress, 63);
assert.equal(result.downloading, false);
assert.equal(result.groups[0].detail,"2 of 4 maps processed");
assert.deepEqual(result.groups[0].events.map(x=>[x.title,x.tone]),
  [["done.pmtiles","complete"],["Bad map","failed"],["Oregon","running"]]);
assert.equal(result.technical,1);
""")

    def run_node(self, body):
        script = """
global.window = {};
global.document = {readyState: "loading", addEventListener() {}};
require("./web/job-status.js");
const assert = require("node:assert/strict");
const format = window.formatPrepperCacheActivity;
""" + body
        result = subprocess.run(["node", "-e", script], cwd=ROOT, text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
