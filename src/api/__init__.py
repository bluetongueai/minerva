import uvicorn


def run():
    uvicorn.run("src.api.main:app", reload=True)