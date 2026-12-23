# PrepperCache development instructions

## Terminal helper scripts

All generated `.command` files and other user-run automation helpers must print Git output directly to the terminal without launching a pager or requiring the user to press Q. Set the following near the start of each Bash helper:

```bash
export GIT_PAGER=cat PAGER=cat
```

Use explicit non-interactive command flags where appropriate. Preserve intentional confirmation prompts, SSH authentication, and sudo prompts when needed for safety or authorization. Do not require the user to dismiss a pager during routine checks, commits, or pushes.
