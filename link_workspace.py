from app import app
from pymongo import MongoClient
from studyflow.accounts import legacy_code

if __name__ == "__main__":
    with MongoClient(app.config["MONGO_URI"], serverSelectionTimeoutMS=4000) as client:
        print(legacy_code(client[app.config["MONGO_DB"]]))
