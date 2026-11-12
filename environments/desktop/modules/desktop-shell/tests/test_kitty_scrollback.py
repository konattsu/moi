"""Exercise the dedicated reader with real Neovim stdin and a fake clipboard."""

from pathlib import Path
import shutil
import subprocess
import unittest


@unittest.skipUnless(shutil.which("nvim"), "Neovim is required")
class KittyScrollbackTests(unittest.TestCase):
    def test_stdin_navigation_search_and_copy(self):
        config = Path(__file__).resolve().parents[1] / "files/config/kitty-scrollback.lua"
        checks = r'''
assert(vim.bo.readonly and not vim.bo.modifiable)
assert(vim.bo.buftype == "nofile" and not vim.bo.modified)
assert(not vim.o.modeline and not vim.o.swapfile and not vim.o.undofile)
assert(vim.api.nvim_win_get_cursor(0)[1] == 3)
local copied
vim.g.clipboard = {
    name = "test clipboard",
    copy = {
        ["+"] = function(lines) copied = lines end,
        ["*"] = function(lines) copied = lines end,
    },
    paste = {
        ["+"] = function() return { {}, "v" } end,
        ["*"] = function() return { {}, "v" } end,
    },
}
-- Startup may already have probed clipboard availability in the headless process.
vim.g.loaded_clipboard_provider = nil
vim.cmd("runtime autoload/provider/clipboard.vim")
vim.api.nvim_feedkeys("ggVjy", "nx", false)
assert(copied and copied[1] == "first line" and copied[2] == "日本語の履歴", vim.inspect(copied))
vim.cmd("normal! gg")
assert(vim.fn.search("日本語", "W") == 2)
assert(vim.fn.maparg("<Esc>", "n", false, true).callback)
local lines = vim.api.nvim_buf_get_lines(0, 0, -1, false)
pcall(vim.cmd, "normal! dd")
assert(vim.deep_equal(lines, vim.api.nvim_buf_get_lines(0, 0, -1, false)))
'''
        # Clipboard updates are enabled after Neovim's startup command phase.
        checks = "vim.schedule(function() local ok, err = pcall(function() " + checks + " end); " + (
            'if not ok then vim.api.nvim_err_writeln(tostring(err)); '
            'vim.cmd("cquit 1") else vim.cmd("qa!") end end)'
        )
        result = subprocess.run(
            [
                "nvim", "--headless", "--noplugin", "-n", "-i", "NONE", "-R",
                "-u", str(config), "-", "-c", "lua " + checks,
            ],
            input="first line\n日本語の履歴\nlast line\n", text=True,
            capture_output=True, timeout=15,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
