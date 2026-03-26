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

## Install requirements

```powershell
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Run the bridge

```bat
can2ethVenv.bat
```
