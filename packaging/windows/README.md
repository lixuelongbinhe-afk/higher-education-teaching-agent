# Windows packaging

The release target is 64-bit Windows 10/11. Build on a Windows machine with
64-bit Python 3.12 and Inno Setup 6 installed. PyInstaller is not a native
cross-compiler, so a macOS checkout cannot produce a runnable Windows EXE.

From the repository root, run in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\packaging\windows\build.ps1 -Clean
```

The script creates:

- `release\HigherEducationTeachingAgent-<version>-portable\`: portable folder;
- `release\HigherEducationTeachingAgent-Setup-<version>.exe`: Inno Setup installer.

The script installs build dependencies into `.packaging-venv`, runs the full
pytest suite, builds the one-folder package, and runs the frozen
`--check-resources` migration check. Use `-SkipTests` only for a local rebuild
after a test run. Use `-SkipInstaller` when Inno Setup is not installed.

The installer does not remove user data on uninstall. Runtime data is stored
under `%APPDATA%\HigherEducationTeachingAgent\`; packaged resources remain
read-only under the installation directory.
