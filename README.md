# CAN over IP E2E

## Create virtual environment (Windows)

From the project folder:

```powershell
py -m venv .venv
```

## Activate virtual environment

PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Command Prompt / `.bat`:

```bat
.\.venv\Scripts\activate.bat
```

## PowerShell script execution policy (Windows)

If activation is blocked in PowerShell, allow local scripts for your user:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

Restore a stricter policy later:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy Restricted
```

One-time run without changing your saved policy:

```powershell
powershell -ExecutionPolicy Bypass -File .\can2ethVenv.bat
```

## Install Python from Microsoft Store

1. Open **Microsoft Store**.
2. Search for **Python 3.x** (published by **Python Software Foundation**).
3. Click **Install**.
4. Open a new terminal and verify:

```powershell
py --version
python --version
```

## Install requirements

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Run the bridge

```bat
can2ethVenv.bat
```
