import storage
from config import MEMORY_FILE

FILE = MEMORY_FILE


def load_memory():
    return storage.load(FILE, {})

def save_memory(data):
    storage.save(FILE, data)

def remember(key, value):
    data = load_memory()
    data[key.lower()] = value
    save_memory(data)


def recall(key):
    data = load_memory()
    return data.get(key.lower())


def recall_all():
    return load_memory()


def forget(key):
    data = load_memory()

    if key.lower() in data:
        del data[key.lower()]
        save_memory(data)
        return True

    return False
