return {
  "saghen/blink.cmp",
  opts = {
    keymap = {
      ["<C-N>"] = false,
      ["<C-P>"] = false,
    },
    sources = {
      providers = {
        buffer = {
          opts = {
            get_bufnrs = function()
              local current_buf = vim.api.nvim_get_current_buf()
              return vim.iter(vim.api.nvim_list_wins())
                :map(vim.api.nvim_win_get_buf)
                :filter(function(buf) return buf ~= current_buf and vim.bo[buf].buftype ~= "nofile" end)
                :totable()
            end,
          },
        },
      },
    },
  },
}
