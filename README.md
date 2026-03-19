# Prosperity Trading Bot

This repository contains our code for the IMC Prosperity trading challenge.

## Project structure

- `BOTS/` → folder where we store the different bot versions
- `data_inspection.py` → script used to inspect and analyze the historical CSV files
- `README.md` → basic instructions

## Important

You must manually upload the 4 CSV files into the **main root folder** of the project.

The required files are:

- `prices_round_0_day_-1.csv`
- `prices_round_0_day_-2.csv`
- `trades_round_0_day_-1.csv`
- `trades_round_0_day_-2.csv`

These CSV files should stay in the root folder, not inside `BOTS/`.

## Bot files

All bot versions should be stored inside the `BOTS/` folder.

Example:

- `BOTS/Bot_V1.py`

## How to use

### 1. Add the CSV files
Manually place the 4 CSV files in the main root of the project.

### 2. Inspect the data
Run:

```bash
python data_inspection.py
