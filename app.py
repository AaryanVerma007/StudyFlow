"""Local development entry point."""
import os

from pathlib import Path
from dotenv import dotenv_values

from studyflow import create_app

# Read AI options at request time so switching providers needs only a page reload.
for key,value in dotenv_values(Path(__file__).with_name(".env")).items():
    if key in {"MONGO_DB","MONGO_URI","DEMO_DATA","PORT"} and value is not None:
        os.environ.setdefault(key,value)
app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5050")), debug=False)
