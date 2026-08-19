# Project Context: AI-Powered Restaurant Recommendation System

## Overview

This project is an **AI-powered restaurant recommendation web application** inspired by **Zomato**. The system intelligently suggests restaurants based on user preferences by combining **structured data** with a **Large Language Model (LLM)**. Users interact through a browser UI; ranking and explanations are produced by a Python backend.

---

## Objective

Design and implement an application that:

- Takes user preferences (such as location, budget, cuisine, and ratings)
- Uses a real-world dataset of restaurants
- Leverages an LLM to generate personalized, human-like recommendations
- Displays clear and useful results to the user

---

## System Workflow

### 1. Data Ingestion

- Load and preprocess the Zomato dataset from Hugging Face:
  - **Dataset URL:** https://huggingface.co/datasets/ManikaSaini/zomato-restaurant-recommendation
- Extract relevant fields such as:
  - Restaurant name
  - Location
  - Cuisine
  - Cost
  - Rating
  - Other applicable metadata

### 2. User Input

Collect user preferences:

| Preference | Examples |
|------------|----------|
| Location | Delhi, Bangalore |
| Budget | Low, medium, high |
| Cuisine | Italian, Chinese |
| Minimum rating | Numeric threshold |
| Additional preferences | Family-friendly, quick service, etc. |

### 3. Integration Layer

- Filter and prepare relevant restaurant data based on user input
- Pass structured results into an LLM prompt
- Design a prompt that helps the LLM reason and rank options

### 4. Recommendation Engine

Use the LLM to:

- Rank restaurants
- Provide explanations (why each recommendation fits)
- Optionally summarize choices

### 5. Output Display

Present top recommendations in a user-friendly format:

- Restaurant Name
- Cuisine
- Rating
- Estimated Cost
- AI-generated explanation

---

## Key Technical Components

| Component | Responsibility |
|-----------|----------------|
| Dataset | Zomato restaurant data (Hugging Face) |
| Filtering layer | Narrow candidates by user preferences |
| LLM | Ranking, reasoning, and natural-language explanations |
| Web UI | React app: preference form and ranked recommendation cards |
| REST API | FastAPI contract between the web UI and the recommendation pipeline |

---

## Success Criteria

- Recommendations are grounded in real restaurant data from the Zomato dataset
- User preferences (location, budget, cuisine, rating, extras) drive filtering and ranking
- LLM output is personalized, explainable, and human-readable
- Final output includes name, cuisine, rating, cost, and an AI-generated rationale
- Users reach those results through a browser-based web application (not a CLI-only demo)

---

## Source

Derived from `docs/problemStatement.txt`.
