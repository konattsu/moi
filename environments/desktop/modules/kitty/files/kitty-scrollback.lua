-- Dedicated reader: do not load the user's editor configuration or plugins.
vim.opt.modeline = false
vim.opt.exrc = false
vim.opt.swapfile = false
vim.opt.undofile = false
vim.opt.backup = false
vim.opt.writebackup = false
vim.opt.clipboard = "unnamedplus"
vim.opt.termguicolors = true
vim.opt.number = false
vim.opt.relativenumber = false
vim.opt.wrap = true
vim.opt.linebreak = true
vim.opt.ignorecase = true
vim.opt.smartcase = true
vim.opt.incsearch = true
vim.opt.hlsearch = true
vim.opt.laststatus = 0
vim.opt.showtabline = 0
vim.opt.signcolumn = "no"
vim.opt.ruler = false
vim.opt.showmode = true
-- Use kitty's foreground/background, including its current desktop theme.
vim.cmd("highlight Normal guifg=NONE guibg=NONE")
vim.cmd("highlight EndOfBuffer guifg=bg guibg=NONE")

vim.api.nvim_create_autocmd("StdinReadPost", {
    once = true,
    callback = function()
        vim.bo.buftype = "nofile"
        vim.bo.bufhidden = "wipe"
        vim.bo.modifiable = false
        vim.bo.modified = false
        vim.cmd("normal! G")
    end,
})

local function close() vim.cmd("quit!") end
vim.keymap.set("n", "<Esc>", close, { silent = true })
vim.keymap.set("n", "q", close, { silent = true })
