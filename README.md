# Jira Insights Analyzer


> ⚠️ This project uses Python features that require **Python 3.10+**

## API Token

To generate an API token, follow these steps:

1. Click on your profile picture in the top right corner of the Jira page, and go to "**Manage account settings**".
2. Go to the "**Security**" tab.
3. In the API tokens tab, click "**Create and manage API tokens**". 
4. At the top of the page, click "**Create API token**".
5. Copy and save the generated token.

To add your API token to the app, follow these steps:

1. Create a `.env` file in the main project directory.
2. Fill out your `.env` file according to the template below:
```
EMAIL={jira_email}
API_TOKEN={jira_api_token}
JIRA_URL={jira_company_url}
DATABASE_URL={db_type://username:password@hostname:port/database_name}
```

#### Alternatively,  use the `.env.example` file and fill in the missing credentials.

## Checkers

1. Install development requirements using:
```bash
$ pip3 install -r requirements-dev.txt
``` 

2. Install pre-commit using:
```bash
$ pre-commit install
```

## Installation (Linux)

Create a virtual environment:
```bash
$ python3 -m venv venv
```

Activate the virtual environment:
```bash
$ source venv/bin/activate
```

Install the requirements:
```bash
$ pip3 install -r requirements.txt
```

## Run manually (Linux)

Run Celery:
```bash
$ celery -A src.core.celery_app.celery_app worker --loglevel=info -Q jira_queue
```

Start Redis:
```bash
$ sudo systemctl start redis-server
```

Enable Redis and start uvicorn:
```bash
$ sudo systemctl enable redis-server
$ uvicorn src.main:app --reload
```

Start React:
```bash
$ npm start
```

#### After starting React, the website will launch in your browser.

## OR

## Install and Run with Docker

Build and run Docker:
```bash
$ docker-compose up --build
```
If your Docker image is already built, run:
```bash
$ docker-compose up
```
#### Then go to http://localhost:3000.

## Testing (In PyCharm)

1. Install test requirements:
```bash
$ pip3 install -r requirements-test.txt
``` 

2. Click "**Current File**" (next to the run button).
3. Click "**Edit Configurations...**".
4. Click "**+**" (Add New Configuration).
5. From "**Python tests**" list, choose "**pytest**".
6. Set "**Working directory**" to the root project directory.
7. Click "**OK**".
8. Run tests by clicking the run button.

#### Due to module import conflicts, tests cannot be run from the terminal.
