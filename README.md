# Asunción Emergency Monitor

A geospatial decision-support system for monitoring urban emergencies and prioritizing municipal interventions in Asunción, Paraguay.

## Overview

The application integrates citizen-reported power outages and fallen tree incidents to identify critical areas and support evidence-based emergency response.

## Features

- Interactive geographical maps.
- Power outage concentration analysis.
- Multicriteria severity ranking.
- Fallen tree classification and prioritization.
- Spatial integration of fallen trees and electricity outage reports.
- Configurable geographical search radius.
- Automatic detection of updated datasets.
- Interactive filters and CSV exports.

## Methodology

Power outage reports are grouped geographically using the Haversine distance.

Fallen tree incidents are prioritized according to their reported type of impact, nearby electricity outages, outage duration and citizen reports.

Spatial proximity is calculated efficiently using Scikit-learn's BallTree algorithm.

## Technology Stack

- Python
- Streamlit
- Pandas
- NumPy
- Scikit-learn
- Folium
- OpenStreetMap
- Cloudflare Tunnel

## Installation

Create a Python virtual environment and install the dependencies:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Run the application:

```bash
streamlit run app.py
```

## Data Sources

The dashboard processes updated CSV files containing citizen reports of power outages and fallen trees.

Original datasets are not distributed through this repository.

## Disclaimer

The prioritization model is intended to support operational decision-making. Geographical proximity does not establish a causal relationship between fallen trees and electricity outages.

Interventions involving electrical infrastructure require coordination with the responsible authorities.

## Author

Marcos Miranda

Data Scientist | Statistics | Geospatial Analytics
