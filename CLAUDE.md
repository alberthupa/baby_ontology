# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

This is a Python project called "graphs" that appears to be focused on data analysis and visualization of business metrics/KPIs. The project includes SQL queries for various business metrics like revenue, customer acquisition, conversion rates, etc.

## Development Setup

This project uses `uv` as the package manager and build tool.

### Common Commands

- **Install dependencies**: `uv add <package-name>`
- **Run the application**: `uv run python main.py`
- **Run with uv**: `uv run main.py` (if configured)
- **Install development dependencies**: `uv add --dev <package-name>`

### Python Version

The project targets Python 3.10+ (specified in `.python-version` and `pyproject.toml`).

## Code Architecture

### Core Structure

- `main.py`: Entry point with basic "Hello from graphs!" functionality
- `input.csv`: Contains KPI definitions and corresponding SQL queries for business metrics
- `pyproject.toml`: Project configuration with minimal dependencies currently

### Data Structure

The `input.csv` file contains structured business KPI data with three columns:
- `KPI_Name`: Metric identifier
- `Definition`: Human-readable description
- `SQL_Query`: Corresponding SQL implementation

The KPIs cover common e-commerce/business metrics including:
- Revenue and profitability metrics
- Customer behavior and lifecycle metrics
- Operational metrics (return rates, conversion rates)

This suggests the project is likely intended for business intelligence, analytics dashboard creation, or KPI visualization.