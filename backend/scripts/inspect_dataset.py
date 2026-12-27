import json
import os
from os import getcwd
from os import path
from pathlib import Path

path = os.getcwd()
dataset_path = Path("data/raw/")
print("Dataset path:", dataset_path, '\n', path)

for file in dataset_path.glob("*.json"):
    print(f"\nFile: {file.name}")

    with open(file, encoding="utf-8") as f:
        data = json.load(f)

    print("Type:", type(data))

    if isinstance(data, list):
        print("Records:", len(data))
        if data:
            print("First record:", data[0])

    elif isinstance(data, dict):
        print("Keys:", data.keys())