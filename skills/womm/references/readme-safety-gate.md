# README Safety Gate

`womm readme-test` parses fenced code blocks tagged `sh`, `bash`, `shell`, `zsh`, `console`, `powershell`, `pwsh`, `cmd`, or `bat`.

Before running any line inside the isolated sandbox copy, the safety gate classifies it:

1. **Skipped automatically (`SKIP`)**:
   - Elevated privileges (`sudo`)
   - Destructive file deletes (`rm -rf`, `del /s`, `del /q`)
   - Remote pipe-to-shell (`curl ... | sh`)
   - Remote pushes or package publishes (`git push`, `docker push`, `npm publish`, `twine upload`)
   - Repository clone commands (`git clone`) and bare directory switches (`cd ...`)
   - Placeholder tokens (`<your-key>`, `YOUR_API_KEY`, `/path/to/...`)
   - Network install commands when `--offline` is active

2. **Executed inside sandbox (`PASS` / `FAIL`)**:
   - Local script invocations, `--help`, `--version`, unit tests, and build/smoke checks.
   - Leading `python` or `python3` tokens are bound to the active interpreter so Windows and POSIX hosts behave identically.
