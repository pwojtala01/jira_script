# Jira Insights Analyzer


> ⚠️ This project uses Python features that requires **Python 3.10+**

## API Token

To generate API token follow these steps:

1. Click on your profile picture in top right corner on the Jira page and go to "Manage account settings",
2. Next, go to Security,
3. In API tokens tab click "Create and manage API tokens", 
4. At the top of the page click "Create API token",
5. Copy and save generated token.

To add your API token to app follow these steps:

1. Create .env file in main project directory,
2. Fill out your .env file according to the template below:
```
EMAIL={jira_email}
API_TOKEN={jira_api_token}
JIRA_URL={jira_company_url}
DATABASE_URL={db_type://username:password@hostname:port/database_name}
```

#### or use .env.example file filling out missing credentials.

## Checkers

1. Install dev-requirements, by using:
```bash
$ pip3 install -r requirements-dev.txt
``` 

2. Install pre-commit, by using:
```bash
$ pre-commit install
```

## Installation (Linux)

Create a virtual environment using the following command:
```bash
$ python3 -m venv venv
```

Activate virtual environment using command:
```bash
$ source venv/bin/activate
```

Install requirements:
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

Start and enable Redis:
```bash
$ sudo systemctl enable redis-server
$ uvicorn src.main:app --reload
```

Start React:
```bash
$ npm start
```

#### After starting React, website will launch in your browser.

## OR

## Install and run with docker

Build and run docker:
```bash
$ docker-compose up --build
```
or if your docker is already built, run using:
```bash
$ docker-compose up
```
#### Then go to localhost:3000.

## Testing (In PyCharm)

1. Install test-requirements, by using:
```bash
$ pip3 install -r requirements-test.txt
``` 

2. Click "Current File" (next to the run button)
3. Click "Edit Configurations..."
4. Click "+" (Add New Configuration)
5. From "Python tests" list choose "pytest"
6. Set "Working directory" to root project directory
7. Click "OK"
8. Run tests by clicking run button

#### Due to modules import conflict tests cannot be run from terminal
