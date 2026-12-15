# Install

vibequant is not on PyPI yet. Until the first release, install it from a clone:

```bash
git clone https://github.com/havinguy/vibequant.git
cd vibequant
python3 -m venv .venv
.venv/bin/python -m pip install -e .          # core: pandas and numpy only
.venv/bin/python -m pip install -e ".[pdf]"   # adds pdfplumber, needed only by the HOSE list parser
```

Python 3.11 or newer; `pandas>=2.3,<3`; `numpy>=2.2`. The pandas 3 line is not supported yet.

Check the install:

```bash
.venv/bin/vibequant --version
.venv/bin/python -c "import vibequant; print(vibequant.__version__)"
```
