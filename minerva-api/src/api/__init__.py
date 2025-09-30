import os
import warnings
import uvicorn


def run():
    # Suppress known multiprocessing semaphore leak warnings from uvicorn's watchfiles reloader
    # This is a harmless side effect of file watching in development with Python 3.13+
    warnings.filterwarnings("ignore", category=UserWarning, module="multiprocessing.resource_tracker")
    os.environ.setdefault("PYTHONWARNINGS", "ignore::UserWarning:multiprocessing.resource_tracker")

    uvicorn.run("src.api.main:app", reload=True)